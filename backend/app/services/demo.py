"""Scripted demo steps (spec §13) so the live demo never depends on luck."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Bag, Mission, Neighbourhood, Worker
from ..schemas import UnwellIn
from ..security import issue_token, verify_token
from . import boss
from .clock import demo_clock_str, parse_demo_clock, set_demo_clock
from .dispatch import run_dispatch
from .heat import record_and_apply
from .mission_ops import FlowError, confirm_bag, mission_public

STEPS = ["morning", "scan_live", "collect", "heat_extreme", "unwell", "boss_win", "reset"]
STEPS += ["no_mission_here"]  # Part F: nearby missions
STEPS += ["deliver", "confirmation_call"]  # Part D: delivery verification + daily payment + Rafiq confirmation
DEMO = {"area": "bab-souika", "neighbourhood": "bab-souika", "collector": "w-am-salah", "rider": "w-karim",
        "citizen_bag": "bag-yasmine"}


class UnknownStep(Exception):
    pass


def reset(db: Session) -> dict[str, Any]:
    from ..seed.seed import reset_runtime_state, seed_all

    out = seed_all(db)
    reset_runtime_state()
    return out


def run_step(name: str, db: Session, cfg: dict[str, Any], fx) -> dict[str, Any]:
    if name not in STEPS:
        raise UnknownStep(name)
    return {"step": name, **globals()[f"_step_{name}"](db, cfg, fx)}


def _step_reset(db, cfg, fx):
    return reset(db)


def _step_scan_live(db, cfg, fx):
    return {"message": "Nothing scripted: scan a real bottle in the game (POST /scans)."}


def _step_morning(db, cfg, fx):
    # Jury demo at any hour: behave as if it were the morning (DEMO_CLOCK from .env wins if set).
    set_demo_clock(parse_demo_clock(get_settings().demo_clock) or cfg["demo"]["morning_clock"])
    fb = cfg["heat"]["offline_fallback"]
    heat = record_and_apply(db, DEMO["area"], "normal", fb["apparent_temp"], "demo", cfg, fx, actor="demo",
                            clear_overrides=True)
    w = db.get(Worker, DEMO["collector"])
    w.available_today = True
    db.flush()
    dispatch = run_dispatch(db, cfg, DEMO["neighbourhood"], fx=fx)
    run_dispatch(db, cfg, fx=fx)  # Part F: the nearby areas' missions too (open to anyone nearby; not in the response)
    m = db.scalars(select(Mission).where(Mission.worker_id == w.id, Mission.status == "offered",
                                         Mission.neighbourhood_id == DEMO["neighbourhood"])
                   .order_by(Mission.created_at.desc())).first()
    if m is None:
        raise FlowError(409, "no_mission_for_am_salah", "reset first: POST /admin/demo/reset, then morning again")
    if m.stops != cfg["demo"]["homes"]:
        raise FlowError(409, "demo_mission_incomplete",
                        f"mission has {m.stops} homes, expected {cfg['demo']['homes']}: POST /admin/demo/reset first")
    call = {"worker_id": w.id, "reason": "morning_offer", "pipecat_calls_url": get_settings().pipecat_calls_url or None}
    return {"demo_clock": demo_clock_str(), "heat_level": heat["level"], "dispatch": dispatch,
            "mission": mission_public(db, m, cfg), "rafiq_call": call}


def _step_collect(db, cfg, fx):
    bag = db.get(Bag, DEMO["citizen_bag"])
    w = db.get(Worker, DEMO["collector"])
    if bag is None:
        raise FlowError(409, "demo_bag_missing", "reset first")
    secret = get_settings().qr_secret
    token = issue_token("bag", bag.id, cfg["qr"]["ttl_seconds"], secret)
    payload = verify_token(token["token"], secret)  # same check as POST /qr/validate
    nb = db.get(Neighbourhood, bag.neighbourhood_id)
    before = nb.progress_pct
    out = confirm_bag(db, bag, w, True, cfg, fx, actor="demo")
    return {"qr_validated": payload["id"] == bag.id, "progress_before": before, **out}


def _step_heat_extreme(db, cfg, fx):
    return record_and_apply(db, DEMO["area"], "extreme", None, "admin_override", cfg, fx, actor="demo",
                            valid_minutes=cfg["heat"]["override_minutes"])


def _step_unwell(db, cfg, fx):
    from ..routers.worker import report_unwell

    w = db.get(Worker, DEMO["rider"])
    return report_unwell(db, w, UnwellIn(area=DEMO["area"], severity="mild",
                                         worker_words="ma nhessech rou7i labes"), cfg, fx)


def _step_no_mission_here(db, cfg, fx):
    """Part F: Bab Souika has no work right now -> Rafiq suggests the nearest areas that do (backend data only).
    Morning clock + normal heat like 'morning'; Bab Souika's offered missions are cancelled and its waiting bags held
    (status 'held'); the nearby areas' missions are dispatched. Deterministic; POST /admin/demo/reset restores all."""
    from ..seed.seed import NEARBY_AREAS
    from . import audit
    from .nearby import find_nearby

    set_demo_clock(parse_demo_clock(get_settings().demo_clock) or cfg["demo"]["morning_clock"])
    fb = cfg["heat"]["offline_fallback"]
    heat = record_and_apply(db, DEMO["area"], "normal", fb["apparent_temp"], "demo", cfg, fx, actor="demo",
                            clear_overrides=True)
    for area in NEARBY_AREAS:
        record_and_apply(db, area, "normal", fb["apparent_temp"], "demo", cfg, fx, actor="demo", clear_overrides=True)
    w = db.get(Worker, DEMO["collector"])
    w.available_today, w.last_known_area = True, DEMO["area"]
    nb_ids = [n.id for n in db.scalars(select(Neighbourhood).where(Neighbourhood.area == DEMO["area"]))]
    cancelled = []
    for m in db.scalars(select(Mission).where(Mission.area == DEMO["area"], Mission.status == "offered",
                                              Mission.type == "collection")):
        m.status = "cancelled"
        cancelled.append(m.id)
        for b in db.scalars(select(Bag).where(Bag.mission_id == m.id, Bag.status == "assigned")):
            b.status = "held"
    held = 0
    for b in db.scalars(select(Bag).where(Bag.neighbourhood_id.in_(nb_ids), Bag.status == "waiting")):
        b.status = "held"
        held += 1
    audit.log(db, "demo", "demo_area_emptied", "neighbourhood", DEMO["neighbourhood"],
              {"cancelled_missions": cancelled, "held_bags": held})
    db.flush()
    run_dispatch(db, cfg, fx=fx)  # make sure the nearby areas' missions exist
    here = db.scalars(select(Mission).where(Mission.area == DEMO["area"], Mission.status == "offered",
                                            Mission.type == "collection",
                                            (Mission.worker_id.is_(None)) | (Mission.worker_id == w.id))).all()
    return {"demo_clock": demo_clock_str(), "heat_level": heat["level"], "bab_souika_missions": len(here),
            "nearby": find_nearby(db, w, cfg)}


def _step_boss_win(db, cfg, fx):
    nb = db.get(Neighbourhood, DEMO["neighbourhood"])
    boss.add_boss_kg(nb, max(0.0, nb.boss_target_kg - nb.boss_current_kg), cfg, fx)
    return {"current_kg": nb.boss_current_kg, "target_kg": nb.boss_target_kg, "defeated": nb.boss_defeated}


# ---------- Part D: delivery verification + daily payment + Rafiq confirmation call ----------

SAMPLE_DELIVERY_PHOTO = Path(__file__).resolve().parents[1] / "seed" / "sample_delivery.jpg"


def _am_salah_mission(db, statuses) -> Mission | None:
    return db.scalars(select(Mission).where(Mission.worker_id == DEMO["collector"], Mission.status.in_(statuses),
                                            Mission.neighbourhood_id == DEMO["neighbourhood"])
                      .order_by(Mission.created_at.desc())).first()


def _step_deliver(db, cfg, fx):
    """Am Salah's Bab Souika mission is verified at its partner (sample photo, weights = estimate x 1.0), then the
    partner pays the exact worker share in cash (recorded, ReLoop holds nothing)."""
    from .delivery import delivery_summary, verify_delivery
    from .mission_ops import accept
    from .payouts import record_payout

    m = _am_salah_mission(db, ("accepted", "in_progress", "offered"))
    if m is None:
        raise FlowError(409, "no_mission_for_am_salah", "run the 'morning' step first (after a reset)")
    if m.status == "offered":
        accept(db, m, DEMO["collector"], cfg, fx)
    w = db.get(Worker, DEMO["collector"])
    photo = SAMPLE_DELIVERY_PHOTO.read_bytes() if SAMPLE_DELIVERY_PHOTO.exists() else None
    weights = {k: round(v * 1.0, 3) for k, v in (m.est_kg or {}).items() if v > 0}
    ver = verify_delivery(db, m, m.to_partner_id, weights, photo, w.qr_card_id, cfg, fx, actor="demo", notify=False)
    payout = record_payout(db, m, "cash", "partner", ver["amount_to_pay"], m.to_partner_id, fx, actor="demo")
    return {"mission_id": m.id, "verification": ver["verification"], "status": m.status, "quote": ver["quote"],
            "amount_to_pay": ver["amount_to_pay"], "payout": payout, "summary": delivery_summary(db, m, cfg)}


def _step_confirmation_call(db, cfg, fx):
    """Queue Rafiq's confirmation call for the delivered mission: n8n 'delivery_verified', else direct Pipecat POST.
    Never fails because of n8n / Pipecat (the attempt is returned and listed in GET /admin/outbound-calls)."""
    from . import calls
    from .delivery import delivery_summary
    from .mission_ops import DONE_STATUSES

    m = _am_salah_mission(db, DONE_STATUSES)
    if m is None:
        raise FlowError(409, "no_delivered_mission", "run the 'deliver' step first")
    summary = delivery_summary(db, m, cfg)
    call = calls.delivery_confirmation(m.id, m.worker_id, summary["worker_share"], m.status)
    return {"mission_id": m.id, "summary": summary, "call": call}
