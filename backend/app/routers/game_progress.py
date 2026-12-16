"""Game additions (decision #71): individual + collective progress, rewards catalogue + redeem, new week.

Deterministic, no LLM. Points are spent from the citizen's CREDITED balance only; every redemption and every new week is
written to audit_log (the week number is the count of 'new_week' entries + 1, so no schema change).
"""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg, not_found
from ..models import AuditLog, Citizen, Neighbourhood, PointsLedger
from ..services import audit
from ..services.points import citizen_level
from ..ws import Effects
from .game import boss_pct

router = APIRouter(tags=["game"])


class RedeemIn(BaseModel):
    reward_id: str


class NewWeekIn(BaseModel):
    reset_street: bool = False  # True = street progress back to 0 too (default: the revived street stays revived)


def week_start(db: Session, nb_id: str) -> tuple[int, datetime | None]:
    """(week_no, start of the current week or None = since the beginning)."""
    rows = db.scalars(select(AuditLog.created_at).where(AuditLog.action == "new_week", AuditLog.entity_id == nb_id)
                      .order_by(AuditLog.created_at.desc())).all()
    return len(rows) + 1, (rows[0] if rows else None)


def _points_sum(db: Session, citizen_ids: Any, credited: bool, since: datetime | None) -> int:
    q = select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
        PointsLedger.citizen_id.in_(citizen_ids), PointsLedger.credited.is_(credited), PointsLedger.points > 0)
    if credited and since is not None:
        q = q.where(PointsLedger.credited_at >= since)
    return int(db.scalar(q) or 0)


def boss_public(nb: Neighbourhood) -> dict[str, Any]:
    return {"target_kg": nb.boss_target_kg, "current_kg": nb.boss_current_kg, "defeated": nb.boss_defeated,
            "progress_pct": boss_pct(nb)}


def collective(db: Session, nb: Neighbourhood, conf: dict[str, Any]) -> dict[str, Any]:
    week_no, since = week_start(db, nb.id)
    members = select(Citizen.id).where(Citizen.neighbourhood_id == nb.id)
    if since is None:  # week 1: seeded balances have no ledger rows -> balances + what was spent on rewards
        spent = sum(int((a.payload or {}).get("cost_points", 0)) for a in db.scalars(select(AuditLog).where(
            AuditLog.action == "reward_redeemed", AuditLog.actor.in_(members))))
        pts = int(db.scalar(select(func.coalesce(func.sum(Citizen.points), 0)).where(
            Citizen.neighbourhood_id == nb.id)) or 0) + spent
    else:
        pts = _points_sum(db, members, True, since)
    step = conf["neighbourhood"].get("collective_points_per_level", 500)
    level = 1 + pts // step
    return {"neighbourhood_id": nb.id, "name": nb.name, "week_no": week_no,
            "week_started_at": since.isoformat() + "Z" if since else None,
            "collective_points": pts, "collective_points_pending": _points_sum(db, members, False, None),
            "collective_level": level, "next_level_at": level * step,
            "citizens": db.scalar(select(func.count()).select_from(members.subquery())) or 0,
            "street_progress_pct": nb.progress_pct, "boss": boss_public(nb)}


@router.get("/citizens/{citizen_id}/progress", summary="Individual + collective (neighbourhood) points, level, boss")
def citizen_progress(citizen_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise not_found("citizen")
    nb = db.get(Neighbourhood, c.neighbourhood_id)
    _, since = week_start(db, nb.id)
    individual = {"citizen_id": c.id, "display_name": c.display_name, "points": c.points,
                  "points_pending": _points_sum(db, [c.id], False, None),
                  "points_week": _points_sum(db, [c.id], True, since),
                  "level": citizen_level(c.points), "streak_days": c.streak_days}
    return {"individual": individual, "collective": collective(db, nb, conf)}


@router.get("/neighbourhoods/{nb_id}/progress", summary="Collective points / level, week number, boss progress")
def neighbourhood_progress(nb_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    nb = db.get(Neighbourhood, nb_id)
    if not nb:
        raise not_found("neighbourhood")
    return collective(db, nb, conf)


def _claimed_this_week(db: Session, citizen_id: str, reward_id: str, since: datetime | None) -> bool:
    q = select(AuditLog.id).where(AuditLog.action == "reward_redeemed", AuditLog.actor == citizen_id,
                                  AuditLog.entity_id == reward_id)
    if since is not None:
        q = q.where(AuditLog.created_at >= since)
    return db.scalar(q.limit(1)) is not None


@router.get("/rewards", summary="Rewards catalogue (DEMO); with citizen_id: can_redeem + reason for each")
def rewards(citizen_id: str | None = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Citizen, citizen_id) if citizen_id else None
    if citizen_id and not c:
        raise not_found("citizen")
    out = []
    for r in conf.get("rewards", []):
        item = dict(r)
        if c:
            item["can_redeem"], item["reason"] = _check(db, c, r)
        out.append(item)
    return {"rewards": out, "citizen_points": c.points if c else None, "demo": True}


def _check(db: Session, c: Citizen, r: dict[str, Any]) -> tuple[bool, str | None]:
    nb = db.get(Neighbourhood, c.neighbourhood_id)
    _, since = week_start(db, nb.id)
    if r["kind"] == "collective":
        if not nb.boss_defeated:
            return False, "boss_not_defeated"
        if _claimed_this_week(db, c.id, r["id"], since):
            return False, "already_claimed_this_week"
        return True, None
    if c.points < r["cost_points"]:
        return False, "not_enough_points"
    return True, None


@router.post("/citizens/{citizen_id}/redeem", summary="Exchange credited points for a reward (DEMO voucher)")
def redeem(citizen_id: str, body: RedeemIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise not_found("citizen")
    r = next((x for x in conf.get("rewards", []) if x["id"] == body.reward_id), None)
    if not r:
        raise not_found("reward")
    ok, reason = _check(db, c, r)
    if not ok:
        raise bad(reason, 409, needed=r["cost_points"], have=c.points)
    week_no, _ = week_start(db, c.neighbourhood_id)
    c.points -= r["cost_points"]
    voucher = f"DEMO-{secrets.token_hex(3).upper()}"
    audit.log(db, c.id, "reward_redeemed", "reward", r["id"],
              {"cost_points": r["cost_points"], "kind": r["kind"], "week_no": week_no, "voucher": voucher})
    db.commit()
    return {"citizen_id": c.id, "reward": r, "points_spent": r["cost_points"], "citizen_points": c.points,
            "level": citizen_level(c.points), "voucher_code": voucher, "week_no": week_no, "demo": True}


@router.post("/neighbourhoods/{nb_id}/new-week", summary="Start a new week: weekly boss back to 0 kg (demo button)")
def new_week(nb_id: str, bg: BackgroundTasks, body: NewWeekIn | None = None, db: Session = Depends(get_db)):
    nb = db.get(Neighbourhood, nb_id)
    if not nb:
        raise not_found("neighbourhood")
    body = body or NewWeekIn()
    prev = {"boss_current_kg": nb.boss_current_kg, "boss_defeated": nb.boss_defeated, "progress_pct": nb.progress_pct}
    nb.boss_current_kg, nb.boss_defeated = 0.0, False
    if body.reset_street:
        nb.progress_pct = 0.0
    week_no, _ = week_start(db, nb.id)
    audit.log(db, "game", "new_week", "neighbourhood", nb.id, {"previous": prev, "week_no": week_no + 1,
                                                                "reset_street": body.reset_street})
    db.commit()
    fx = Effects()
    event = {"type": "new_week", "neighbourhood_id": nb.id, "week_no": week_no + 1, "boss": boss_public(nb),
             "progress_pct": nb.progress_pct}
    fx.ws(nb.id, event)
    fx.schedule(bg)
    return event | {"previous": prev}
