"""Scripted demo steps (spec §13) so the live demo never depends on luck."""
from __future__ import annotations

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
    dispatch = run_dispatch(db, cfg, DEMO["neighbourhood"])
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


def _step_boss_win(db, cfg, fx):
    nb = db.get(Neighbourhood, DEMO["neighbourhood"])
    boss.add_boss_kg(nb, max(0.0, nb.boss_target_kg - nb.boss_current_kg), cfg, fx)
    return {"current_kg": nb.boss_current_kg, "target_kg": nb.boss_target_kg, "defeated": nb.boss_defeated}
