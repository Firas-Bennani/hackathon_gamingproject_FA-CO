"""Citizen / game endpoints (spec §8.1) + WebSocket (§8.4)."""
from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import bad, cfg, not_found
from ..models import Bag, Citizen, Neighbourhood, PointsLedger, Scan, Worker
from ..schemas import BagConfirmIn, BagIn, CitizenIn, ScanIn, SortIn
from ..security import issue_token
from ..services import audit, fraud
from ..services.dispatch import estimate_kg
from ..services.mission_ops import FlowError, confirm_bag
from ..services.points import bag_points, citizen_level, next_streak, streak_bonus
from ..ws import Effects, manager

router = APIRouter(tags=["game"])


def citizen_public(c: Citizen) -> dict[str, Any]:
    return {"citizen_id": c.id, "display_name": c.display_name, "age_band": c.age_band,
            "neighbourhood_id": c.neighbourhood_id, "points": c.points, "level": citizen_level(c.points),
            "streak_days": c.streak_days,
            "last_sort_date": c.last_sort_date.isoformat() if c.last_sort_date else None}


@router.post("/citizens", summary="Create a citizen (player)")
def create_citizen(body: CitizenIn, db: Session = Depends(get_db)):
    if not db.get(Neighbourhood, body.neighbourhood_id):
        raise not_found("neighbourhood")
    c = Citizen(display_name=body.display_name, age_band=body.age_band, neighbourhood_id=body.neighbourhood_id)
    db.add(c)
    db.commit()
    return citizen_public(c)


@router.get("/citizens/{citizen_id}", summary="Citizen points, level, streak")
def get_citizen(citizen_id: str, db: Session = Depends(get_db)):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise not_found("citizen")
    pending = sum(p.points for p in db.scalars(select(PointsLedger).where(
        PointsLedger.citizen_id == c.id, PointsLedger.credited.is_(False))))
    return citizen_public(c) | {"points_pending": pending}


@router.post("/scans", summary="Register a scan (on-device YOLO result) -> Pollueur")
def create_scan(body: ScanIn, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Citizen, body.citizen_id)
    if not c:
        raise not_found("citizen")
    status = fraud.scan_status(db, c.id, body.image_phash, conf)
    s = Scan(citizen_id=c.id, material=body.material, confidence=body.confidence,
             image_phash=body.image_phash, status=status)
    db.add(s)
    db.commit()
    pollueur = None
    fx = Effects()
    if status == "ok":
        start, end = fraud.day_bounds()
        same_today = db.scalar(select(Scan.id).where(Scan.citizen_id == c.id, Scan.material == body.material,
                                                     Scan.created_at >= start, Scan.status == "ok").limit(1).offset(3))
        level = 2 if same_today else 1  # tougher Pollueur after a few of the same material today
        pollueur = {"type": conf["pollueurs"][body.material], "level": level}
        fx.ws(c.neighbourhood_id, {"type": "pollueur_spawned", "scan_id": s.id, "pollueur": pollueur["type"],
                                   "level": level})
    fx.schedule(bg)
    return {"scan_id": s.id, "status": status, "material": s.material, "pollueur": pollueur}


@router.post("/scans/{scan_id}/sort", summary="Result of the 3-second sorting mini-game")
def sort_scan(scan_id: str, body: SortIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    s = db.get(Scan, scan_id)
    if not s:
        raise not_found("scan")
    if s.status != "ok":
        raise bad(f"scan_{s.status}", 409)
    if s.sort_correct is not None:
        raise bad("already_sorted", 409)
    s.sorted_bin, s.sort_time_ms = body.chosen_bin, body.time_ms
    s.sort_correct = body.chosen_bin == s.material
    c = db.get(Citizen, s.citizen_id)
    today = s.created_at.date()
    bonus = 0
    if s.sort_correct:
        old = c.streak_days
        c.streak_days = next_streak(c.last_sort_date, c.streak_days, today)
        c.last_sort_date = today
        bonus = streak_bonus(old, c.streak_days, conf)
        if bonus:
            db.add(PointsLedger(citizen_id=c.id, points=bonus, reason="streak_7_days", credited=False))
    db.commit()
    pts = conf["points"]["per_object_correct_sort"] if s.sort_correct else 0
    return {"scan_id": s.id, "correct": s.sort_correct, "points_pending": pts, "streak_bonus_pending": bonus,
            "streak_days": c.streak_days,
            "tip_key": f"tip_{s.material}_{'ok' if s.sort_correct else 'wrong_bin_' + body.chosen_bin}"}


@router.post("/bags", summary="Hand over sorted items: pickup request or micro-point drop")
def create_bag(body: BagIn, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Citizen, body.citizen_id)
    if not c:
        raise not_found("citizen")
    scans = [db.get(Scan, sid) for sid in body.scan_ids]
    if any(s is None or s.citizen_id != c.id for s in scans):
        raise bad("unknown_or_foreign_scan")
    if any(s.bag_id for s in scans):
        raise bad("scan_already_in_bag", 409)
    usable = [s for s in scans if s.status == "ok"]
    if not usable:
        raise bad("no_valid_scans", 409)
    if body.handover_type == "pickup" and (body.lat is None or body.lon is None):
        raise bad("pickup_needs_lat_lon")
    items = dict(Counter(s.material for s in usable))
    correct = sum(1 for s in usable if s.sort_correct)
    est = round(sum(estimate_kg(items, conf).values()), 3)
    b = Bag(citizen_id=c.id, neighbourhood_id=c.neighbourhood_id, items=items, correct_count=correct,
            handover_type=body.handover_type, pickup_lat=body.lat, pickup_lon=body.lon,
            medina_flag=body.medina_flag, est_kg=est)
    db.add(b)
    db.flush()
    for s in usable:
        s.bag_id = b.id
    expected = bag_points(correct, body.handover_type, False, conf)
    db.add(PointsLedger(citizen_id=c.id, bag_id=b.id, points=expected, reason="bag_pending", credited=False))
    qr = issue_token("bag", b.id, conf["qr"]["ttl_seconds"], get_settings().qr_secret)
    audit.log(db, c.id, "bag_created", "bag", b.id, {"items": items, "handover_type": b.handover_type})
    db.commit()
    fx = Effects()
    fx.n8n("bag_created", {"bag_id": b.id, "neighbourhood_id": b.neighbourhood_id, "items": items,
                           "handover_type": b.handover_type})
    fx.schedule(bg)
    return {"bag_id": b.id, "qr_token": qr["token"], "qr_exp": qr["exp"], "items": items,
            "expected_points": expected, "expected_points_with_quality": bag_points(correct, body.handover_type, True, conf),
            "status": b.status}


@router.get("/bags/{bag_id}", summary="Bag status (waiting / assigned / collected)")
def get_bag(bag_id: str, db: Session = Depends(get_db)):
    b = db.get(Bag, bag_id)
    if not b:
        raise not_found("bag")
    return bag_public(db, b)


def bag_public(db: Session, b: Bag) -> dict[str, Any]:
    w = db.get(Worker, b.collected_by) if b.collected_by else None
    return {"bag_id": b.id, "citizen_id": b.citizen_id, "neighbourhood_id": b.neighbourhood_id, "items": b.items,
            "correct_count": b.correct_count, "handover_type": b.handover_type, "status": b.status,
            "quality_ok": b.quality_ok, "est_kg": b.est_kg, "mission_id": b.mission_id,
            "medina_flag": b.medina_flag, "collected_by_display": w.display_name if w else None}


@router.post("/bags/{bag_id}/confirm", summary="Worker confirms the bag after QR validation -> points credited")
def confirm(bag_id: str, body: BagConfirmIn, bg: BackgroundTasks, db: Session = Depends(get_db),
            conf: dict = Depends(cfg)):
    b = db.get(Bag, bag_id)
    w = db.get(Worker, body.worker_id)
    if not b:
        raise not_found("bag")
    if not w:
        raise not_found("worker")
    fx = Effects()
    try:
        out = confirm_bag(db, b, w, body.quality_ok, conf, fx)
    except FlowError as e:
        raise bad(e.code, e.status)
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/neighbourhoods/{nb_id}", summary="Street progress, weekly boss, worker heroes")
def get_neighbourhood(nb_id: str, db: Session = Depends(get_db)):
    nb = db.get(Neighbourhood, nb_id)
    if not nb:
        raise not_found("neighbourhood")
    hero_ids = {b.collected_by for b in db.scalars(select(Bag).where(
        Bag.neighbourhood_id == nb.id, Bag.collected_by.is_not(None)))}
    heroes = sorted(w.display_name for w in (db.get(Worker, i) for i in hero_ids) if w)
    return {"neighbourhood_id": nb.id, "name": nb.name, "city": nb.city, "progress_pct": nb.progress_pct,
            "boss": {"target_kg": nb.boss_target_kg, "current_kg": nb.boss_current_kg, "defeated": nb.boss_defeated,
                     "progress_pct": boss_pct(nb)},
            "heroes": heroes}


def boss_pct(nb: Neighbourhood) -> float:
    return min(100.0, round(100.0 * nb.boss_current_kg / nb.boss_target_kg, 1)) if nb.boss_target_kg else 0.0


async def _ws_loop(websocket: WebSocket, nb_id: str):
    await manager.connect(nb_id, websocket)
    await websocket.send_json({"type": "hello", "neighbourhood_id": nb_id,
                               "mock_mode": get_settings().mock_mode})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(nb_id, websocket)


@router.websocket("/ws/neighbourhood/{nb_id}")
async def ws_neighbourhood(websocket: WebSocket, nb_id: str):
    await _ws_loop(websocket, nb_id)
