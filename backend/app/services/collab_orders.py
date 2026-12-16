"""Collaborator platform (decision #67): profiles, supply, orders (needs / declared waste), DEMO online deposit,
80% hold for the worker, end of mission with photos, cash payment, Rafiq payment check, release / dispute, reports.

Money rules (all computed here, never in JS or in Rafiq):
- publish + pay: the collaborator pays ReMedina ONLINE the full ESTIMATED value of every mission (DEMO checkout).
  20% is ReMedina's (protection 5% + equipment 3% + platform 12%), 80% is HELD as the worker's guarantee.
- end of mission: final price (price promise: never below the estimate). The collaborator pays the worker their
  80% of the FINAL price IN CASH ONLY.
- the worker confirms to Rafiq: yes -> the held 80% is RELEASED back to the collaborator;
  no -> mission payment_dispute, the hold pays the worker through the cooperative micro-point (recorded as due),
  urgent supervisor alert, the collaborator sees it in Payments.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from functools import lru_cache
from typing import Any

import yaml
from sqlalchemy import false, select
from sqlalchemy.orm import Session

from ..models import (Bag, CollabEscrow, CollabOrder, FundLedger, Mission, Neighbourhood, Partner, Payment,
                      Weighing, Worker, utcnow)
from . import audit, calls
from .clock import local_now
from .collab_ai import DATA_DIR, dataset, worker_type_for
from .collab_reco import company
from .dispatch import _missions_today, estimate_kg, order_workers, pick_window
from .geo import area_coords, haversine_m, nearest_area
from .heat import current_status
from .mission_ops import DONE_STATUSES, FlowError, current_quote, mission_public, save_quote
from .money import money_words, msum
from .pricing import compute_quote, jsonable_quote

DEMO_NOTE = "demo payment, no real money"
ACTIVE_STATUSES = ("offered", "accepted", "in_progress", "paused")


# ---------------------------------------------------------------- profiles
@lru_cache(maxsize=1)
def profiles() -> list[dict[str, Any]]:
    return yaml.safe_load((DATA_DIR / "profiles.yaml").read_text(encoding="utf-8"))["profiles"]


def profile(pid: str) -> dict[str, Any] | None:
    return next((p for p in profiles() if p["id"] == pid), None)


def seed_profiles(db: Session) -> int:
    """Each profile is a Partner (type 'collaborator': the morning dispatch never routes to it by itself)."""
    for p in profiles():
        if not db.get(Partner, p["id"]):
            db.add(Partner(id=p["id"], name=p["name"], type="collaborator",
                           materials_accepted=sorted(set(p["materials_needed"]) | set(p["materials_declared"])),
                           lat=p["lat"], lon=p["lon"], city=p["city"], todo=False))
    db.flush()
    return len(profiles())


def get_collab(db: Session, pid: str) -> tuple[Partner, dict[str, Any]]:
    p = db.get(Partner, pid)
    prof = profile(pid)
    if p is None or prof is None:
        raise FlowError(404, "collaborator_not_found")
    return p, prof


def profile_public(prof: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    return {**prof, "is_default": prof["id"] == cfg.get("collab", {}).get("default_profile"), "demo": True}


def ensure_company_partner(db: Session, company_id: str) -> Partner:
    """'Use as destination / source': a DEMO company becomes a Partner row (type demo_company, never auto-dispatched)."""
    c = company(company_id)
    if c is None:
        raise FlowError(404, "company_not_found")
    p = db.get(Partner, company_id)
    if p is None:
        p = Partner(id=c["id"], name=c["name"], type="demo_company",
                    materials_accepted=sorted(set(c.get("buys") or {}) | set(c.get("sells") or {})),
                    lat=c["lat"], lon=c["lon"], city=c["city"], todo=False)
        db.add(p)
        db.flush()
        audit.log(db, "collab", "demo_company_added", "partner", p.id, {"name": p.name})
    return p


# ---------------------------------------------------------------- supply
def _bag_kg(b: Bag, cfg: dict[str, Any]) -> dict[str, float]:
    return estimate_kg({m: n for m, n in (b.items or {}).items() if m in cfg["materials"]}, cfg)


def area_supply(db: Session, cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """kg by material per neighbourhood from citizens' bags not yet collected (waiting / held = available,
    assigned = already in a mission)."""
    db.flush()  # the session does not autoflush
    out: dict[str, dict[str, Any]] = {}
    for b in db.scalars(select(Bag).where(Bag.status.in_(("waiting", "held", "assigned")))):
        nb = db.get(Neighbourhood, b.neighbourhood_id)
        row = out.setdefault(b.neighbourhood_id, {"neighbourhood_id": b.neighbourhood_id,
                                                  "name": nb.name if nb else b.neighbourhood_id,
                                                  "area": nb.area if nb else cfg["default_area"],
                                                  "available_kg": defaultdict(float), "in_missions_kg": defaultdict(float),
                                                  "bags": 0})
        key = "in_missions_kg" if b.status == "assigned" else "available_kg"
        for m, kg in _bag_kg(b, cfg).items():
            row[key][m] += kg
        row["bags"] += 1
    return out


def supply_view(db: Session, collab: Partner, prof: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    rows = []
    totals: dict[str, float] = defaultdict(float)
    for r in area_supply(db, cfg).values():
        c = area_coords(r["area"], cfg)
        km = round(haversine_m(collab.lat, collab.lon, c[0], c[1]) / 1000, 1) if c else None
        avail = {m: round(v, 3) for m, v in r["available_kg"].items()}
        for m, v in r["available_kg"].items():
            totals[m] += v
        for m, v in r["in_missions_kg"].items():
            totals[m] += v
        rows.append({"neighbourhood_id": r["neighbourhood_id"], "name": r["name"], "area": r["area"],
                     "distance_km": km, "bags": r["bags"], "available_kg": avail,
                     "in_missions_kg": {m: round(v, 3) for m, v in r["in_missions_kg"].items()}})
    rows.sort(key=lambda r: (r["distance_km"] if r["distance_km"] is not None else 999, r["name"]))
    incoming = [mission_row(db, m, cfg) for m in collab_missions(db, collab.id) if m.status in ACTIVE_STATUSES]
    return {"collab_id": collab.id, "by_neighbourhood": rows,
            "total_kg_by_material": {m: round(v, 3) for m, v in sorted(totals.items())},
            "incoming_missions": incoming, "materials_needed": prof["materials_needed"],
            "source": "citizens' sorted bags in the backend (DEMO neighbourhoods)"}


# ---------------------------------------------------------------- planning
def _split(kg: float, cfg: dict[str, Any]) -> list[float]:
    c = cfg.get("collab", {})
    max_kg = float(c.get("max_kg_per_mission", 50))
    n = max(1, math.ceil(round(kg, 3) / max_kg))
    if n > int(c.get("max_missions_per_order", 20)):
        raise FlowError(422, "order_too_large", f"max {int(c.get('max_missions_per_order', 20)) * max_kg:g} kg per order "
                                                f"in the demo")
    base = math.floor(kg / n * 1000) / 1000
    parts = [base] * n
    parts[-1] = round(kg - base * (n - 1), 3)
    return parts


def _need_areas(db: Session, material: str, collab: Partner, cfg: dict[str, Any]) -> list[str]:
    """Areas where citizens' bags hold this material, most kg first (then nearest); else the nearest area."""
    kg_by_area: dict[str, float] = defaultdict(float)
    for r in area_supply(db, cfg).values():
        kg_by_area[r["area"]] += r["available_kg"].get(material, 0) + r["in_missions_kg"].get(material, 0)

    def dist(a: str) -> float:
        c = area_coords(a, cfg)
        return haversine_m(collab.lat, collab.lon, c[0], c[1]) if c else 1e9

    ranked = sorted((a for a, v in kg_by_area.items() if v > 0), key=lambda a: (-kg_by_area[a], dist(a)))[:3]
    return ranked or [nearest_area(collab.lat, collab.lon, cfg) or cfg["default_area"]]


def plan_order(db: Session, collab: Partner, kind: str, material: str, kg: float, cfg: dict[str, Any],
               from_partner_id: str | None = None, to_partner_id: str | None = None) -> dict[str, Any]:
    """Missions this order becomes + the deposit (same pricing engine as every mission, heat level of now)."""
    if material not in cfg["materials"]:
        raise FlowError(422, "unknown_material", material)
    if not kg or kg <= 0:
        raise FlowError(422, "quantity_required")
    if kind not in ("need", "waste"):
        raise FlowError(422, "bad_kind")
    if kind == "waste":
        from_partner_id, to_partner_id = collab.id, to_partner_id
        if not to_partner_id:
            raise FlowError(422, "destination_required", "choose a buyer in Collaborators (use as destination)")
    else:
        to_partner_id = collab.id
    src = db.get(Partner, from_partner_id) if from_partner_id else None
    dst = db.get(Partner, to_partner_id) if to_partner_id else None
    if (from_partner_id and src is None) or dst is None:
        raise FlowError(404, "partner_not_found")
    pickup = src is not None
    worker_type = worker_type_for(kind, kg, cfg, has_source=pickup)
    chunks = _split(kg, cfg)
    areas = [nearest_area(src.lat, src.lon, cfg) or cfg["default_area"]] if pickup else _need_areas(db, material, collab, cfg)
    now_local = local_now(cfg)
    missions, blocked = [], []
    for i, ckg in enumerate(chunks):
        area = areas[i % len(areas)]
        if pickup:
            route_km = round(haversine_m(src.lat, src.lon, dst.lat, dst.lon) / 1000, 3)
        else:
            c = area_coords(area, cfg)
            route_km = round(haversine_m(c[0], c[1], dst.lat, dst.lon) / 1000, 3) if c else 1.0
        heat = current_status(db, area, cfg)
        window = pick_window(heat["level"], now_local, cfg)
        if window is None:
            blocked.append({"area": area, "heat_level": heat["level"]})
        q = jsonable_quote(compute_quote({material: ckg}, route_km, 2 if pickup else 1, False, False, heat["level"], cfg))
        missions.append({"index": i + 1, "area": area, "kg": ckg, "route_km": route_km, "heat_level": heat["level"],
                         "window": f"{window[0]:%H:%M}-{window[1]:%H:%M}" if window else None,
                         "mission_type": "delivery" if worker_type == "rider" else "collection",
                         "total": q["total"], "worker_share": q["worker_share"], "protection": q["social"],
                         "equipment": q["equipment"], "platform": q["platform"], "lines": q["lines"]})
    tot = {k: msum(m[k] for m in missions) for k in ("total", "worker_share", "protection", "equipment", "platform")}
    tot["remedina_20"] = msum([tot["protection"], tot["equipment"], tot["platform"]])
    return {"kind": kind, "material": material, "kg": round(kg, 3), "worker_type": worker_type,
            "from_partner_id": from_partner_id, "to_partner_id": to_partner_id,
            "from_name": src.name if src else None, "to_name": dst.name if dst else None,
            "missions": missions, "missions_count": len(missions), "areas": areas, "totals": tot,
            "totals_words": {k: money_words(v) for k, v in tot.items()}, "heat_blocked": blocked,
            "split": cfg["split"], "currency": "TND", "payment_note": DEMO_NOTE}


# ---------------------------------------------------------------- orders
def create_order(db: Session, collab: Partner, body: dict[str, Any], cfg: dict[str, Any]) -> CollabOrder:
    material, kind = body.get("material"), body.get("kind")
    quantity, unit = float(body.get("quantity") or 0), body.get("unit") or "kg"
    if unit not in ("kg", "item"):
        raise FlowError(422, "bad_unit", "kg | item")
    kg = quantity if unit == "kg" else quantity * float(cfg["materials"].get(material, {}).get("kg_per_item", 0) or 0)
    plan = plan_order(db, collab, kind, material, round(kg, 3), cfg, body.get("from_partner_id"),
                      body.get("to_partner_id"))
    dl = body.get("deadline")
    o = CollabOrder(collab_id=collab.id, kind=kind, source_text=body.get("text"), material=material, quantity=quantity,
                    unit=unit, kg=round(kg, 3), deadline=date.fromisoformat(dl) if dl else None,
                    worker_type=plan["worker_type"], from_partner_id=plan["from_partner_id"],
                    to_partner_id=plan["to_partner_id"], status="awaiting_payment", plan=plan,
                    deposit_total=plan["totals"]["total"], parsed=body.get("parsed") or {})
    db.add(o)
    db.flush()
    audit.log(db, collab.id, "collab_order_created", "collab_order", o.id,
              {"kind": kind, "material": material, "kg": o.kg, "deposit": o.deposit_total, "missions": plan["missions_count"]})
    return o


def _assign(db: Session, m: Mission, role: str, used: set[str], cfg: dict[str, Any]) -> None:
    """Fair order (available today -> level -> fewest missions today), at most ONE offer per worker per order;
    the other missions stay open to anyone in the area (and are suggested nearby, Part F)."""
    now_local = local_now(cfg)
    q = select(Worker).where(Worker.role == role, Worker.is_adult.is_(True), Worker.available_today.is_(True))
    cands = [{"id": w.id, "available_today": w.available_today, "level": w.level,
              "missions_today": _missions_today(db, w.id, now_local), "w": w}
             for w in db.scalars(q) if w.id not in used and (role == "rider" or (w.last_known_area or m.area) == m.area)]
    if cands:
        w = order_workers(cands)[0]["w"]
        m.worker_id = w.id
        used.add(w.id)


def pay_order(db: Session, o: CollabOrder, cfg: dict[str, Any], fx, card_last4: str | None = None) -> dict[str, Any]:
    """DEMO online checkout accepted -> missions offered to workers + one hold per mission."""
    from .nearby import notify_for_missions

    if o.status != "awaiting_payment":
        raise FlowError(409, f"order_{o.status}")
    plan = o.plan
    if plan.get("heat_blocked"):
        raise FlowError(409, "heat_extreme_missions_paused", "no mission window today because of the heat")
    now_local = local_now(cfg)
    used: set[str] = set()
    created: list[Mission] = []
    deposits = []
    for spec in plan["missions"]:
        heat = current_status(db, spec["area"], cfg)
        window = pick_window(heat["level"], now_local, cfg)
        if window is None:
            raise FlowError(409, "heat_extreme_missions_paused")
        nb = db.scalars(select(Neighbourhood).where(Neighbourhood.area == spec["area"])).first()
        m = Mission(type=spec["mission_type"], status="offered", area=spec["area"],
                    neighbourhood_id=nb.id if (nb and not o.from_partner_id) else None,
                    from_partner_id=o.from_partner_id, to_partner_id=o.to_partner_id, bag_ids=[],
                    scheduled_start=window[0], scheduled_end=window[1], est_kg={o.material: spec["kg"]},
                    route_km=spec["route_km"], stops=2 if o.from_partner_id else 1, medina_flag=False,
                    collab_order_id=o.id)
        db.add(m)
        db.flush()
        _assign(db, m, "rider" if spec["mission_type"] == "delivery" else "collector", used, cfg)
        pq = save_quote(db, m, "estimate", {o.material: spec["kg"]}, quality_ok=False, heat_level=heat["level"],
                        cfg=cfg, actor=o.collab_id)
        e = CollabEscrow(order_id=o.id, mission_id=m.id, collab_id=o.collab_id, deposit=pq.total, protection=pq.social,
                         equipment=pq.equipment, platform=pq.platform, held=pq.worker_share, status="held")
        db.add(e)
        created.append(m)
        deposits.append(pq.total)
    o.status, o.paid_at = "published", utcnow()
    o.mission_ids = [m.id for m in created]
    o.deposit_total = msum(deposits)
    db.flush()
    audit.log(db, o.collab_id, "collab_deposit_paid", "collab_order", o.id,
              {"deposit": o.deposit_total, "held_80": msum(e.held for e in escrows_of_order(db, o.id)),
               "missions": o.mission_ids, "card_last4": card_last4, "note": DEMO_NOTE})
    notified = notify_for_missions(db, created, cfg, fx)
    fx.n8n("collab_order_published", {"order_id": o.id, "collab_id": o.collab_id, "kind": o.kind,
                                      "material": o.material, "kg": o.kg, "missions": o.mission_ids})
    return {"order": order_public(db, o, cfg), "missions": [mission_public(db, m, cfg) for m in created],
            "notify_requests_notified": notified}


def escrows_of_order(db: Session, order_id: str) -> list[CollabEscrow]:
    db.flush()  # the session does not autoflush
    return list(db.scalars(select(CollabEscrow).where(CollabEscrow.order_id == order_id)))


def escrow_of(db: Session, mission_id: str) -> CollabEscrow | None:
    db.flush()  # the session does not autoflush
    return db.scalars(select(CollabEscrow).where(CollabEscrow.mission_id == mission_id)).first()


def get_order(db: Session, order_id: str) -> CollabOrder:
    o = db.get(CollabOrder, order_id)
    if o is None:
        raise FlowError(404, "order_not_found")
    return o


def order_public(db: Session, o: CollabOrder, cfg: dict[str, Any]) -> dict[str, Any]:
    ms = [db.get(Mission, mid) for mid in (o.mission_ids or [])]
    label = dataset()["materials"].get(o.material, {}).get("label")
    return {"order_id": o.id, "collab_id": o.collab_id, "kind": o.kind, "text": o.source_text, "material": o.material,
            "material_label": label, "quantity": o.quantity, "unit": o.unit, "kg": o.kg,
            "deadline": o.deadline.isoformat() if o.deadline else None, "worker_type": o.worker_type,
            "from_partner_id": o.from_partner_id, "to_partner_id": o.to_partner_id, "status": o.status,
            "plan": o.plan, "deposit_total": o.deposit_total, "deposit_words": money_words(o.deposit_total),
            "missions": [{"mission_id": m.id, "status": m.status, "worker_id": m.worker_id, "area": m.area,
                          "kg": (m.est_kg or {}).get(o.material)} for m in ms if m],
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "paid_at": o.paid_at.isoformat() if o.paid_at else None, "payment_note": DEMO_NOTE}


# ---------------------------------------------------------------- missions of a collaborator
def collab_missions(db: Session, collab_id: str) -> list[Mission]:
    db.flush()  # the session does not autoflush
    order_ids = {o.id for o in db.scalars(select(CollabOrder).where(CollabOrder.collab_id == collab_id))}
    q = select(Mission).where((Mission.to_partner_id == collab_id) | (Mission.from_partner_id == collab_id)
                              | (Mission.collab_order_id.in_(order_ids) if order_ids else false()))
    return list(db.scalars(q.order_by(Mission.created_at.desc(), Mission.id)))


def mission_row(db: Session, m: Mission, cfg: dict[str, Any]) -> dict[str, Any]:
    pq = current_quote(db, m)
    w = db.get(Worker, m.worker_id) if m.worker_id else None
    o = db.get(CollabOrder, m.collab_order_id) if m.collab_order_id else None
    real = {x.material: x.kg for x in db.scalars(select(Weighing).where(Weighing.mission_id == m.id))}
    e = escrow_of(db, m.id)
    mats = sorted(set(m.est_kg or {}) | set(real))
    return {"mission_id": m.id, "type": m.type, "status": m.status, "kind": o.kind if o else "collection",
            "order_id": m.collab_order_id, "materials": mats, "est_kg": m.est_kg or {}, "real_kg": real,
            "worker_id": m.worker_id, "worker_display": w.display_name if w else None,
            "worker_type": "rider" if m.type == "delivery" else "collector", "area": m.area,
            "window": f"{m.scheduled_start:%H:%M}-{m.scheduled_end:%H:%M}" if m.scheduled_start and m.scheduled_end else None,
            "date": (m.completed_at or m.scheduled_start or m.created_at).date().isoformat(),
            "total_tnd": pq.total if pq else None, "worker_share_tnd": pq.worker_share if pq else None,
            "price_kind": pq.kind if pq else None, "escrow_status": e.status if e else None,
            "from_partner_id": m.from_partner_id, "to_partner_id": m.to_partner_id}


def history(db: Session, collab_id: str, cfg: dict[str, Any], status: str | None = None, material: str | None = None,
            date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    out = []
    for m in collab_missions(db, collab_id):
        r = mission_row(db, m, cfg)
        if status and r["status"] != status:
            continue
        if material and material not in r["materials"]:
            continue
        d = date.fromisoformat(r["date"])
        if (date_from and d < date_from) or (date_to and d > date_to):
            continue
        out.append(r)
    return out


def arriving(db: Session, collab_id: str, cfg: dict[str, Any], worker_qr: str | None = None) -> list[dict[str, Any]]:
    """Missions that can be closed now (accepted / in progress). worker_qr (card id or QR token) narrows to that worker."""
    from ..security import QRError, verify_token
    from ..config import get_settings

    wid = None
    if worker_qr:
        w = db.scalars(select(Worker).where(Worker.qr_card_id == worker_qr.strip())).first()
        if w is None:
            try:
                p = verify_token(worker_qr.strip(), get_settings().qr_secret)
                wid = p.get("id") if p.get("t") == "worker" else None
            except QRError:
                raise FlowError(404, "worker_card_unknown")
        else:
            wid = w.id
    rows = [mission_row(db, m, cfg) for m in collab_missions(db, collab_id)
            if m.status in ("accepted", "in_progress") and (wid is None or m.worker_id == wid)]
    return rows


# ---------------------------------------------------------------- end of mission
def detect_photos(photos: list[bytes], cfg: dict[str, Any]) -> dict[str, Any]:
    """Chaima's YOLO model on every photo: boxes + counts. Low-confidence classes (cardboard) are shown but not
    counted (weight only). status 'unavailable' when the model / onnxruntime is missing (decision is by weight)."""
    from ..routers.vision import detect_image

    low = set(cfg.get("collab", {}).get("vision_low_confidence", []))
    per_photo, counts, low_counts, status = [], defaultdict(int), defaultdict(int), "ok"
    for i, raw in enumerate(photos):
        det = detect_image(raw)
        per_photo.append({"index": i, **det})
        if det["status"] != "ok":
            status = det["status"] if status == "ok" else status
            continue
        for d in det["detections"]:
            (low_counts if d["label"] in low else counts)[d["label"]] += 1
            d["low_confidence_class"] = d["label"] in low
    if not photos:
        status = "no_photo"
    return {"status": status, "photos": per_photo, "counts": dict(counts), "low_confidence_counts": dict(low_counts),
            "low_confidence_classes": sorted(low)}


def end_of_mission(db: Session, collab: Partner, m: Mission, weights: dict[str, Any], photos: list[bytes],
                   worker_qr: str | None, cfg: dict[str, Any], fx) -> dict[str, Any]:
    from .delivery import _store_photo, verify_delivery

    if m.id not in {x.id for x in collab_missions(db, collab.id)}:
        raise FlowError(403, "not_your_mission")
    vision = detect_photos(photos, cfg)
    paths = [_store_photo(m.id, raw)[0] for raw in photos]
    counts = vision["counts"] if vision["status"] == "ok" else None
    partner_id = m.to_partner_id or collab.id  # declared waste: the seller confirms the pickup; destination unchanged
    ver = verify_delivery(db, m, partner_id, weights, None, worker_qr, cfg, fx, actor=collab.id, notify=False,
                          vision={"counts": counts, "photo_path": paths[0] if paths else None,
                                  "status": "ok" if counts is not None else "unavailable"})
    e = escrow_of(db, m.id)
    q = ver["quote"]
    if e is not None:
        e.final_total, e.cash_to_pay, e.status = q["total"], q["worker_share"], "awaiting_cash"
        e.extra_due = max(0.0, msum([q["social"], q["equipment"], q["platform"]]) -
                          msum([e.protection, e.equipment, e.platform]))
    audit.log(db, collab.id, "collab_end_of_mission", "mission", m.id,
              {"photos": len(photos), "vision": vision["status"], "counts": vision["counts"],
               "low_confidence_counts": vision["low_confidence_counts"], "status": m.status,
               "cash_to_pay": q["worker_share"]})
    return {**ver, "vision": vision, "photos_stored": len(paths), "escrow": escrow_public(e) if e else None,
            "cash_only": True, "amount_to_pay": q["worker_share"], "amount_to_pay_words": money_words(q["worker_share"])}


def declare_cash_paid(db: Session, collab: Partner, m: Mission, cfg: dict[str, Any], fx,
                      call_now: bool = False) -> dict[str, Any]:
    """'I paid the worker in cash' -> payout recorded, then Rafiq's payment_check call (n8n, direct fallback)."""
    from .payouts import payment_state, record_payout

    e = escrow_of(db, m.id)
    if e is None or e.collab_id != collab.id:
        raise FlowError(404, "no_collab_hold_for_mission")
    if e.status != "awaiting_cash":
        raise FlowError(409, f"hold_{e.status}")
    st = payment_state(db, m.id)
    payout = record_payout(db, m, "cash", "partner", st["due"], collab.id, fx, actor=collab.id)
    e.status, e.cash_declared_at = "cash_declared", utcnow()
    audit.log(db, collab.id, "collab_cash_declared", "mission", m.id, {"amount": payout["amount"]})
    payload = (m.id, m.worker_id, payout["amount"])
    call = None
    if call_now:
        call = calls.payment_check_call(*payload)
    else:
        fx.call(calls.payment_check_call, *payload)
    return {"ok": True, "payout": payout, "escrow": escrow_public(e), "call": call or {"status": "queued",
                                                                                      "reason": "payment_check"}}


def nearest_micropoint(db: Session, m: Mission, cfg: dict[str, Any]) -> Partner | None:
    c = area_coords(m.area, cfg) or area_coords(cfg["default_area"], cfg)
    mps = list(db.scalars(select(Partner).where(Partner.type == "micro-point")))
    return min(mps, key=lambda p: haversine_m(c[0], c[1], p.lat, p.lon)) if mps and c else None


def payment_check_result(db: Session, m: Mission, received: bool, via: str, cfg: dict[str, Any], fx) -> dict[str, Any]:
    """The worker's answer to Rafiq ('did you receive X dinars in cash?')."""
    from . import supervision

    e = escrow_of(db, m.id)
    if e is None:
        raise FlowError(404, "no_collab_hold_for_mission")
    if e.worker_answer is not None:
        raise FlowError(409, "already_answered")
    if e.status != "cash_declared":
        raise FlowError(409, f"hold_{e.status}", "the collaborator has not declared the cash payment yet")
    now = utcnow()
    e.worker_answer, e.answer_via = ("yes" if received else "no"), via
    w = db.get(Worker, m.worker_id) if m.worker_id else None
    if received:
        e.status, e.released_amount, e.closed_at = "released", e.held, now
        audit.log(db, m.worker_id or "worker", "collab_hold_released", "mission", m.id,
                  {"released": e.held, "to": e.collab_id, "via": via, "note": DEMO_NOTE})
        fx.n8n("payment_check_confirmed", {"mission_id": m.id, "worker_id": m.worker_id, "released": e.held})
        return {"ok": True, "answer": "yes", "escrow": escrow_public(e), "mission_status": m.status,
                "released": e.held, "released_words": money_words(e.held)}
    # NOT paid: the hold pays the worker through the cooperative micro-point; supervisor alert; dispute visible
    db.flush()
    claimed = list(db.scalars(select(Payment).where(Payment.mission_id == m.id, Payment.paid_by == "partner",
                                                    Payment.status == "paid")))
    for p in claimed:
        p.status = "disputed"
    mp = nearest_micropoint(db, m, cfg)
    amount = e.cash_to_pay or e.held
    pay = Payment(mission_id=m.id, worker_id=m.worker_id, amount=amount, method="cash", status="due",
                  paid_by="micropoint", payer_id=mp.id if mp else "remedina-cooperative")
    db.add(pay)
    m.status = "payment_dispute"
    e.status, e.used_for_worker, e.closed_at = "disputed", min(e.held, amount), now
    alert = supervision.create_alert(
        db, "payment_dispute", w, f"Worker says the collaborator {e.collab_id} did not pay {amount:.3f} TND cash "
                                  f"(mission {m.id}). Paid from the held guarantee via {mp.name if mp else 'cooperative'}.",
        "urgent", cfg, fx, details={"mission_id": m.id, "collab_id": e.collab_id, "amount": amount,
                                    "micropoint_id": mp.id if mp else None}, event="payment_dispute")
    e.alert_id = alert.id
    db.flush()
    audit.log(db, m.worker_id or "worker", "collab_payment_dispute", "mission", m.id,
              {"amount": amount, "used_from_hold": e.used_for_worker, "micropoint": mp.id if mp else None,
               "disputed_payments": [p.id for p in claimed], "new_payment": pay.id, "alert": alert.id, "via": via})
    return {"ok": True, "answer": "no", "escrow": escrow_public(e), "mission_status": m.status,
            "worker_paid_by": "micropoint", "micropoint_id": mp.id if mp else None,
            "micropoint_name": mp.name if mp else None, "amount": amount, "amount_words": money_words(amount),
            "alert_id": alert.id}


def escrow_public(e: CollabEscrow) -> dict[str, Any]:
    out = {"escrow_id": e.id, "order_id": e.order_id, "mission_id": e.mission_id, "collab_id": e.collab_id,
           "deposit": e.deposit, "protection": e.protection, "equipment": e.equipment, "platform": e.platform,
           "remedina_20": msum([e.protection, e.equipment, e.platform]), "held": e.held, "status": e.status,
           "final_total": e.final_total, "cash_to_pay": e.cash_to_pay, "worker_answer": e.worker_answer,
           "answer_via": e.answer_via, "released_amount": e.released_amount, "used_for_worker": e.used_for_worker,
           "extra_due": e.extra_due, "alert_id": e.alert_id,
           "cash_declared_at": e.cash_declared_at.isoformat() if e.cash_declared_at else None,
           "closed_at": e.closed_at.isoformat() if e.closed_at else None}
    for k in ("deposit", "held", "cash_to_pay", "released_amount", "used_for_worker"):
        out[f"{k}_words"] = money_words(out[k])
    return out


HELD_NOW = ("held", "awaiting_cash", "cash_declared")


def payments_view(db: Session, collab_id: str) -> dict[str, Any]:
    db.flush()  # the session does not autoflush
    es = list(db.scalars(select(CollabEscrow).where(CollabEscrow.collab_id == collab_id)
                         .order_by(CollabEscrow.created_at.desc())))
    rows = []
    for e in es:
        m = db.get(Mission, e.mission_id)
        w = db.get(Worker, m.worker_id) if m and m.worker_id else None
        rows.append({**escrow_public(e), "mission_status": m.status if m else None,
                     "worker_display": w.display_name if w else None,
                     "material": next(iter((m.est_kg or {}).keys()), None) if m else None})
    tot = {
        "deposits_paid": msum(e.deposit for e in es),
        "remedina_20": msum(msum([e.protection, e.equipment, e.platform]) for e in es),
        "protection": msum(e.protection for e in es), "equipment": msum(e.equipment for e in es),
        "platform": msum(e.platform for e in es),
        "held_total": msum(e.held for e in es),  # 80% of every deposit (held now + released + used in disputes)
        "held_now": msum(e.held for e in es if e.status in HELD_NOW),
        "cash_paid_to_workers": msum(e.cash_to_pay or 0 for e in es if e.status in ("cash_declared", "released")),
        "released": msum(e.released_amount for e in es),
        "used_for_workers_in_disputes": msum(e.used_for_worker for e in es),
        "extra_due": msum(e.extra_due for e in es),
        "disputes": sum(1 for e in es if e.status == "disputed"),
    }
    return {"collab_id": collab_id, "rows": rows, "totals": tot,
            "totals_words": {k: money_words(v) for k, v in tot.items() if k != "disputes"},
            "payment_note": DEMO_NOTE, "cash_rule": "the worker's 80% is paid by you IN CASH ONLY, at delivery"}


# ---------------------------------------------------------------- reports
def esg_report(db: Session, collab_id: str, cfg: dict[str, Any]) -> dict[str, Any]:
    db.flush()  # the session does not autoflush
    factors = cfg.get("esg", {}).get("co2_avoided_per_kg", {})
    done = [m for m in collab_missions(db, collab_id) if m.status in DONE_STATUSES]
    ids = {m.id for m in done}
    kg: dict[str, float] = defaultdict(float)
    for wgh in db.scalars(select(Weighing)):
        if wgh.mission_id in ids:
            kg[wgh.material] += wgh.kg
    by_mat = [{"material": mat, "kg": round(v, 3), "co2_factor": factors.get(mat, 0),
               "co2e_avoided_kg": round(v * factors.get(mat, 0), 3)} for mat, v in sorted(kg.items())]
    pays = [p for p in db.scalars(select(Payment)) if p.mission_id in ids]
    paid = [p for p in pays if p.status in ("paid", "simulated")]
    funds = [f for f in db.scalars(select(FundLedger)) if f.mission_id in ids]
    return {"collab_id": collab_id, "missions_done": len(done), "by_material": by_mat,
            "total_kg": round(sum(kg.values()), 3), "co2e_avoided_kg": round(sum(r["co2e_avoided_kg"] for r in by_mat), 3),
            "co2_formula": "CO2e avoided (kg) = sum over materials of kg recycled x factor (kg CO2e / kg); "
                           "factors DEMO from config_demo.yaml esg.co2_avoided_per_kg",
            "co2_factors": factors, "workers_paid": len({p.worker_id for p in paid}),
            "worker_income_paid": msum(p.amount for p in paid),
            "protection_contributions": msum(f.amount for f in funds if f.fund == "social"),
            "equipment_contributions": msum(f.amount for f in funds if f.fund == "equipment"),
            "disputes": sum(1 for m in done if m.status == "payment_dispute"), "data_status": "DEMO"}


def first_open_order_mission(db: Session, o: CollabOrder, statuses: tuple[str, ...]) -> Mission | None:
    for mid in o.mission_ids or []:
        m = db.get(Mission, mid)
        if m and m.status in statuses:
            return m
    return None

