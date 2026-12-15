"""DB-level operations shared by routers, demo steps and Rafiq tools: quotes, bag confirmation, completion."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (Bag, Citizen, FundLedger, Mission, Neighbourhood, Payment, PointsLedger, PriceQuote,
                      Weighing, Worker, utcnow)
from . import audit, boss, fraud
from .heat import current_status
from .points import apply_daily_cap, bag_points
from .pricing import compute_quote, jsonable_quote
from .split import display_tnd


class FlowError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status, self.code, self.message = status, code, message or code


# ---------- quotes ----------

def save_quote(db: Session, m: Mission, kind: str, kg: dict[str, float], quality_ok: bool, heat_level: str,
               cfg: dict[str, Any], actor: str, min_total: float | None = None) -> PriceQuote:
    q = jsonable_quote(compute_quote(kg, m.route_km, m.stops, m.medina_flag, quality_ok, heat_level, cfg,
                                     min_total=min_total))
    pq = PriceQuote(mission_id=m.id, kind=kind, breakdown=q["lines"], total=q["total"],
                    worker_share=q["worker_share"], social=q["social"], equipment=q["equipment"],
                    platform=q["platform"], floor_applied=q["floor_applied"],
                    inputs={"kg": kg, "route_km": m.route_km, "stops": m.stops, "medina_flag": m.medina_flag,
                            "quality_ok": quality_ok, "heat_level": heat_level, "floor": q["floor"],
                            "subtotal": q["subtotal"], "bonus": q["bonus"], "guaranteed_min": min_total})
    db.add(pq)
    db.flush()
    m.price_quote_id = pq.id
    audit.log(db, actor, f"price_quote_{kind}", "mission", m.id,
              {"quote_id": pq.id, "total": pq.total, "worker_share": pq.worker_share,
               "floor_applied": pq.floor_applied, "inputs": pq.inputs})
    return pq


def quote_public(pq: PriceQuote, cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "quote_id": pq.id, "mission_id": pq.mission_id, "kind": pq.kind,
        "lines": pq.breakdown, "total": pq.total, "total_display": display_tnd(pq.total),
        "worker_share": pq.worker_share, "worker_share_display": display_tnd(pq.worker_share),
        "social": pq.social, "equipment": pq.equipment, "platform": pq.platform,
        "split": cfg["split"], "floor_applied": pq.floor_applied,
        "floor": pq.inputs.get("floor"), "inputs": pq.inputs, "currency": "TND",
        "created_at": pq.created_at.isoformat() if pq.created_at else None,
    }


def current_quote(db: Session, m: Mission) -> PriceQuote | None:
    return db.get(PriceQuote, m.price_quote_id) if m.price_quote_id else None


def refresh_offer_quote(db: Session, m: Mission, heat_level: str, cfg: dict[str, Any]) -> PriceQuote | None:
    """Before an OFFER is shown or explained, its estimate must already contain the warm-weather bonus if the heat
    is 'warm' now, so the price the worker hears is the price they accept (decision #47). Only 'offered' missions;
    an accepted mission's price never changes before weighing."""
    pq = current_quote(db, m)
    if m.status != "offered" or not pq or pq.kind != "estimate":
        return pq
    if (pq.inputs.get("heat_level") == "warm") != (heat_level == "warm"):
        pq = save_quote(db, m, "estimate", m.est_kg or {}, False, heat_level, cfg, actor="system")
    return pq


def accepted_estimate_total(db: Session, m: Mission) -> float | None:
    """The estimate the worker accepted = guaranteed minimum of the final price."""
    pq = current_quote(db, m)
    return pq.total if pq and pq.kind == "estimate" else None


def mission_public(db: Session, m: Mission, cfg: dict[str, Any]) -> dict[str, Any]:
    pq = current_quote(db, m)
    return {
        "mission_id": m.id, "type": m.type, "status": m.status, "worker_id": m.worker_id,
        "neighbourhood_id": m.neighbourhood_id, "area": m.area, "homes": len(m.bag_ids or []),
        "bag_ids": m.bag_ids or [], "stops": m.stops, "route_km": m.route_km, "medina_flag": m.medina_flag,
        "from_partner_id": m.from_partner_id, "to_partner_id": m.to_partner_id,
        "scheduled_start": m.scheduled_start.isoformat() if m.scheduled_start else None,
        "scheduled_end": m.scheduled_end.isoformat() if m.scheduled_end else None,
        "window": f"{m.scheduled_start:%H:%M}-{m.scheduled_end:%H:%M}" if m.scheduled_start and m.scheduled_end else None,
        "est_kg": m.est_kg, "total_tnd": pq.total if pq else None,
        "worker_share_tnd": pq.worker_share if pq else None, "price_quote_id": m.price_quote_id,
    }


# ---------- bags / points ----------

def credited_today(db: Session, citizen_id: str) -> int:
    start, end = fraud.day_bounds()
    return db.scalar(select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
        PointsLedger.citizen_id == citizen_id, PointsLedger.credited.is_(True),
        PointsLedger.credited_at >= start, PointsLedger.credited_at < end)) or 0


def confirm_bag(db: Session, bag: Bag, worker: Worker, quality_ok: bool, cfg: dict[str, Any], effects,
                actor: str | None = None) -> dict[str, Any]:
    """Worker validated the bag QR and confirms it: points pending -> credited, street revives, events."""
    if bag.status == "collected":
        raise FlowError(409, "already_collected")
    if bag.status == "rejected":
        raise FlowError(409, "bag_rejected")
    citizen = db.get(Citizen, bag.citizen_id)
    pts = bag_points(bag.correct_count, bag.handover_type, quality_ok, cfg)
    granted = apply_daily_cap(pts, credited_today(db, citizen.id), cfg)
    now = utcnow()
    # replace pending line(s) with the final credited one
    for pl in db.scalars(select(PointsLedger).where(PointsLedger.bag_id == bag.id, PointsLedger.credited.is_(False))):
        db.delete(pl)
    db.add(PointsLedger(citizen_id=citizen.id, bag_id=bag.id, points=granted, reason="bag_collected",
                        credited=True, credited_at=now))
    citizen.points += granted
    # streak bonuses earned while sorting are credited with the next confirmed bag (still under the daily cap)
    for pl in db.scalars(select(PointsLedger).where(PointsLedger.citizen_id == citizen.id,
                                                    PointsLedger.bag_id.is_(None), PointsLedger.credited.is_(False))):
        extra = apply_daily_cap(pl.points, credited_today(db, citizen.id) + granted, cfg)
        pl.points, pl.credited, pl.credited_at = extra, True, now
        citizen.points += extra
        granted += extra
    bag.status, bag.quality_ok, bag.collected_by, bag.collected_at = "collected", quality_ok, worker.id, now
    db.flush()
    fraud.check_collector_pattern(db, worker.id, citizen.id, cfg, effects)
    nb = db.get(Neighbourhood, bag.neighbourhood_id)
    effects.ws(nb.id, {"type": "bag_collected", "bag_id": bag.id, "worker_display": worker.display_name,
                       "points": granted})
    boss.add_progress(db, nb, 1, bag.est_kg, cfg, effects)
    effects.ws(nb.id, {"type": "worker_hero", "worker_display": worker.display_name,
                       "message_key": "helped_revive_street"})
    audit.log(db, actor or worker.id, "bag_confirmed", "bag", bag.id,
              {"points": granted, "requested_points": pts, "quality_ok": quality_ok, "worker_id": worker.id})
    return {"bag_id": bag.id, "status": bag.status, "points_credited": granted, "capped": granted < pts,
            "citizen_points": citizen.points, "progress_pct": nb.progress_pct,
            "boss": {"current_kg": nb.boss_current_kg, "target_kg": nb.boss_target_kg}}


# ---------- missions ----------

def get_mission(db: Session, mission_id: str) -> Mission:
    m = db.get(Mission, mission_id)
    if not m:
        raise FlowError(404, "mission_not_found")
    return m


def accept(db: Session, m: Mission, worker_id: str | None, cfg: dict[str, Any]) -> Mission:
    if m.status not in ("offered",):
        raise FlowError(409, f"cannot_accept_{m.status}")
    heat = current_status(db, m.area or cfg["default_area"], cfg)
    if heat["level"] == "extreme":
        raise FlowError(409, "heat_extreme_missions_paused")
    if worker_id:
        w = db.get(Worker, worker_id)
        if not w or not w.is_adult:
            raise FlowError(403, "worker_not_allowed")
        m.worker_id = worker_id
    if not m.worker_id:
        raise FlowError(400, "worker_id_required")
    m.status = "accepted"
    # The price is NOT recomputed here: the worker accepts exactly the estimate they heard (the warm bonus was
    # added to the offer by refresh_offer_quote). It becomes the guaranteed minimum of the final price.
    audit.log(db, m.worker_id, "mission_accepted", "mission", m.id,
              {"heat": heat["level"], "accepted_total": accepted_estimate_total(db, m)})
    return m


def decline(db: Session, m: Mission, worker_id: str | None) -> Mission:
    """Declining never penalises: the mission simply goes back to the open pool."""
    if m.status not in ("offered", "accepted", "paused"):
        raise FlowError(409, f"cannot_decline_{m.status}")
    who = worker_id or m.worker_id
    m.worker_id, m.status, m.paused_from = None, "offered", None
    audit.log(db, who or "unknown", "mission_declined", "mission", m.id, {"penalty": 0})
    return m


def complete(db: Session, m: Mission, cfg: dict[str, Any], effects, actor: str | None = None) -> dict[str, Any]:
    if m.status not in ("accepted", "in_progress"):
        raise FlowError(409, f"cannot_complete_{m.status}")
    ws = db.scalars(select(Weighing).where(Weighing.mission_id == m.id)).all()
    if not ws:
        raise FlowError(409, "no_weighings", "weigh each material first (POST /missions/{id}/weigh)")
    real: dict[str, float] = {}
    for w in ws:
        real[w.material] = round(real.get(w.material, 0.0) + w.kg, 3)
    bags = [db.get(Bag, b) for b in (m.bag_ids or [])]
    bags = [b for b in bags if b]
    quality_ok = all(b.quality_ok is not False for b in bags)  # confirmed bags with no quality issue
    est_quote = current_quote(db, m)
    heat_level = (est_quote.inputs.get("heat_level") if est_quote else None) or "normal"
    fraud.check_weights(db, m.id, m.est_kg or {}, real, cfg, effects)
    accepted = est_quote.total if est_quote and est_quote.kind == "estimate" else None
    pq = save_quote(db, m, "final", real, quality_ok, heat_level, cfg, actor=actor or "system", min_total=accepted)
    worker = db.get(Worker, m.worker_id)
    pay = Payment(mission_id=m.id, worker_id=m.worker_id, amount=pq.worker_share, method="cash", status="simulated")
    db.add(pay)
    db.add(FundLedger(worker_id=m.worker_id, fund="social", amount=pq.social, mission_id=m.id))
    db.add(FundLedger(worker_id=m.worker_id, fund="equipment", amount=pq.equipment, mission_id=m.id))
    audit.log(db, actor or "system", "payment_created", "payment", pay.id,
              {"mission_id": m.id, "amount": pq.worker_share, "method": "cash", "status": "simulated"})
    audit.log(db, actor or "system", "fund_entries", "mission", m.id,
              {"social": pq.social, "equipment": pq.equipment, "worker_id": m.worker_id})
    m.status, m.completed_at = "completed", utcnow()
    # credit any bag not yet confirmed by QR
    credited = []
    for b in bags:
        if b.status != "collected":
            credited.append(confirm_bag(db, b, worker, quality_ok, cfg, effects, actor=actor))
    total_kg = round(sum(real.values()), 3)
    if m.neighbourhood_id:  # boss kg was counted with bag estimates; add the real-weight surplus
        nb = db.get(Neighbourhood, m.neighbourhood_id)
        delta = round(total_kg - sum(b.est_kg for b in bags), 3)
        if nb and delta > 0:
            boss.add_boss_kg(nb, delta, cfg, effects)
    effects.n8n("mission_completed", {"mission_id": m.id, "worker_id": m.worker_id, "total": pq.total,
                                      "worker_share": pq.worker_share, "kg": real})
    return {"mission": mission_public(db, m, cfg), "quote": quote_public(pq, cfg),
            "payment": {"payment_id": pay.id, "amount": pay.amount, "method": pay.method, "status": pay.status},
            "bags_credited": credited}


def local_dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None
