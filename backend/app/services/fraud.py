"""Fraud caps and flags (spec §9.6). Caps reject; patterns only FLAG for human review (never auto-punish)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Bag, FraudFlag, Scan, utcnow


def day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or utcnow()
    start = datetime(now.year, now.month, now.day)
    return start, start + timedelta(days=1)


def scan_status(db: Session, citizen_id: str, image_phash: str | None, cfg: dict[str, Any]) -> str:
    """'duplicate' if same phash already scanned today by this citizen, 'capped' over daily object cap."""
    f = cfg["fraud"]
    start, end = day_bounds()
    if image_phash:
        same = db.scalar(select(func.count()).select_from(Scan).where(
            Scan.citizen_id == citizen_id, Scan.image_phash == image_phash,
            Scan.created_at >= start, Scan.created_at < end, Scan.status == "ok"))
        if same >= f["max_same_hash_per_user_per_day"]:
            return "duplicate"
    n_today = db.scalar(select(func.count()).select_from(Scan).where(
        Scan.citizen_id == citizen_id, Scan.created_at >= start, Scan.created_at < end, Scan.status == "ok"))
    if n_today >= f["max_objects_per_user_per_day"]:
        return "capped"
    return "ok"


def check_deposit_kg(kg: float, cfg: dict[str, Any]) -> None:
    if kg <= 0:
        raise ValueError("kg must be > 0")
    if kg > cfg["fraud"]["max_kg_per_deposit"]:
        raise ValueError(f"kg above max_kg_per_deposit ({cfg['fraud']['max_kg_per_deposit']})")


def flag(db: Session, kind: str, entity: str, entity_id: str | None, details: dict, effects=None) -> FraudFlag:
    fl = FraudFlag(kind=kind, entity=entity, entity_id=entity_id, details=details)
    db.add(fl)
    db.flush()
    if effects is not None:
        effects.n8n("fraud_flagged", {"flag_id": fl.id, "kind": kind, "entity": entity, "entity_id": entity_id,
                                      "details": details})
    return fl


def check_collector_pattern(db: Session, worker_id: str, citizen_id: str, cfg: dict[str, Any], effects=None) -> None:
    start, end = day_bounds()
    n = db.scalar(select(func.count()).select_from(Bag).where(
        Bag.collected_by == worker_id, Bag.citizen_id == citizen_id,
        Bag.collected_at >= start, Bag.collected_at < end))
    limit = cfg["fraud"]["flag_bags_same_citizen_per_collector_per_day"]
    if n > limit:
        flag(db, "collector_same_citizen", "worker", worker_id,
             {"citizen_id": citizen_id, "bags_today": n, "limit": limit}, effects)


def check_weights(db: Session, mission_id: str, est_kg: dict[str, float], real_kg: dict[str, float],
                  cfg: dict[str, Any], effects=None) -> None:
    factor = cfg["fraud"]["flag_weight_vs_estimate_factor"]
    for m, kg in real_kg.items():
        est = est_kg.get(m, 0.0)
        if kg > max(est, 0.5) * factor:
            flag(db, "weight_above_estimate", "mission", mission_id,
                 {"material": m, "real_kg": kg, "est_kg": est, "factor": factor}, effects)
