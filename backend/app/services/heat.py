"""Heat levels, Open-Meteo (behind HEAT_LIVE flag, cached), admin override, pause/move rules (spec §9.4)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import HeatStatus, Mission, Worker, utcnow
from . import audit
from .clock import local_now, overlaps, parse_hhmm
from .geo import area_coords

log = logging.getLogger("reloop.heat")
LEVELS = ["normal", "warm", "dangerous", "extreme"]
ACTIVE = ("offered", "accepted", "in_progress")


def level_for_temp(apparent_temp: float, cfg: dict[str, Any]) -> str:
    h = cfg["heat"]
    if apparent_temp >= h["extreme"]:
        return "extreme"
    if apparent_temp >= h["dangerous"]:
        return "dangerous"
    if apparent_temp >= h["warm"]:
        return "warm"
    return "normal"


def rules_for(level: str, cfg: dict[str, Any]) -> dict[str, Any]:
    paused = cfg["heat"]["paused_hours_when_dangerous"]
    if level == "extreme":
        return {"new_missions": False, "missions_paused": True, "paused_hours": None,
                "rule_text_key": "heat_extreme_all_paused", "decline_no_penalty": True}
    if level == "dangerous":
        return {"new_missions": True, "missions_paused": False, "paused_hours": paused,
                "rule_text_key": "heat_dangerous_no_work_midday", "decline_no_penalty": True}
    if level == "warm":
        return {"new_missions": True, "missions_paused": False, "paused_hours": None,
                "rule_text_key": "heat_warm_drink_water_bonus", "decline_no_penalty": True}
    return {"new_missions": True, "missions_paused": False, "paused_hours": None,
            "rule_text_key": "heat_normal", "decline_no_penalty": True}


def fetch_open_meteo(lat: float, lon: float, at_hour: int | None = None) -> float | None:
    """Current apparent temperature (or the hourly value at `at_hour` local, used with the demo clock).
    Free API, no key. Returns None on any failure (offline fallback)."""
    s = get_settings()
    if at_hour is None:
        from .clock import demo_clock
        c = demo_clock()
        at_hour = c.hour if c else None
    try:
        r = httpx.get(s.open_meteo_url, params={
            "latitude": lat, "longitude": lon, "current": "apparent_temperature",
            "hourly": "apparent_temperature", "forecast_days": 1, "timezone": "auto"}, timeout=3.0)
        r.raise_for_status()
        data = r.json()
        if at_hour is not None:  # demo clock: the forecast for that hour of today
            hourly = data.get("hourly", {})
            for t, v in zip(hourly.get("time") or [], hourly.get("apparent_temperature") or []):
                if v is not None and t[11:13] == f"{at_hour:02d}":
                    return float(v)
        if "current" in data and data["current"].get("apparent_temperature") is not None:
            return float(data["current"]["apparent_temperature"])
        temps = data.get("hourly", {}).get("apparent_temperature") or []
        return float(max(t for t in temps if t is not None)) if temps else None
    except Exception as e:  # noqa: BLE001
        log.warning(f"Open-Meteo unavailable ({type(e).__name__}); using offline fallback")
        return None


def _active_override(db: Session, area: str, now: datetime) -> HeatStatus | None:
    return db.scalars(
        select(HeatStatus).where(HeatStatus.area == area, HeatStatus.source == "admin_override",
                                 HeatStatus.valid_to > now).order_by(HeatStatus.valid_from.desc())
    ).first()


def _latest_reading(db: Session, area: str, since: datetime) -> HeatStatus | None:
    return db.scalars(
        select(HeatStatus).where(HeatStatus.area == area, HeatStatus.source != "admin_override",
                                 HeatStatus.valid_from >= since).order_by(HeatStatus.valid_from.desc())
    ).first()


def current_status(db: Session, area: str, cfg: dict[str, Any], allow_fetch: bool = True) -> dict[str, Any]:
    now = utcnow()
    ov = _active_override(db, area, now)
    if ov:
        rec = ov
    else:
        rec = _latest_reading(db, area, now - timedelta(minutes=cfg["heat"]["cache_minutes"]))
        if rec is None and allow_fetch and get_settings().heat_live:
            coords = area_coords(area, cfg)
            temp = fetch_open_meteo(*coords) if coords else None
            if temp is not None:
                rec = HeatStatus(area=area, level=level_for_temp(temp, cfg), apparent_temp=temp,
                                 source="open-meteo", valid_from=now,
                                 valid_to=now + timedelta(minutes=cfg["heat"]["cache_minutes"]))
                db.add(rec)
                db.commit()
    if rec is None:
        fb = cfg["heat"]["offline_fallback"]
        level, temp, source, valid_to = fb["level"], fb["apparent_temp"], "offline", None
    else:
        level, temp, source, valid_to = rec.level, rec.apparent_temp, rec.source, rec.valid_to
    return {"area": area, "level": level, "apparent_temp": temp, "source": source,
            "valid_to": valid_to.isoformat() if valid_to else None, "rules": rules_for(level, cfg)}


def apply_level(db: Session, area: str, level: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Pause / move / resume missions of an area for a heat level. Never penalises the worker."""
    affected: list[str] = []
    workers: set[str] = set()
    missions = db.scalars(select(Mission).where(Mission.area == area)).all()
    now_local = local_now(cfg)
    for m in missions:
        if level == "extreme":
            if m.status in ACTIVE:
                m.paused_from, m.status = m.status, "paused"
                affected.append(m.id)
        else:
            if m.status == "paused" and m.paused_from:
                m.status, m.paused_from = m.paused_from, None
                affected.append(m.id)
            if level == "dangerous" and m.status in ("offered", "accepted") and m.scheduled_start and m.scheduled_end:
                p0, p1 = (parse_hhmm(x) for x in cfg["heat"]["paused_hours_when_dangerous"])
                day = m.scheduled_start.date()
                b0, b1 = datetime.combine(day, p0), datetime.combine(day, p1)
                if overlaps(m.scheduled_start, m.scheduled_end, b0, b1):
                    dur = m.scheduled_end - m.scheduled_start
                    m.scheduled_start = max(b1, now_local)
                    m.scheduled_end = m.scheduled_start + dur
                    if m.id not in affected:
                        affected.append(m.id)
        if m.id in affected and m.worker_id:
            workers.add(m.worker_id)
    return {"affected_missions": affected, "affected_workers": sorted(workers)}


def record_and_apply(db: Session, area: str, new_level: str, apparent_temp: float | None, source: str,
                     cfg: dict[str, Any], effects, actor: str, valid_minutes: int | None = None,
                     clear_overrides: bool = False) -> dict[str, Any]:
    before = current_status(db, area, cfg, allow_fetch=False)["level"]
    now = utcnow()
    if clear_overrides:  # demo 'morning': end any active admin override for the area
        for ov in db.scalars(select(HeatStatus).where(HeatStatus.area == area, HeatStatus.source == "admin_override",
                                                      HeatStatus.valid_to > now)):
            ov.valid_to = now
        db.flush()
    valid_to = now + timedelta(minutes=valid_minutes or cfg["heat"]["cache_minutes"])
    db.add(HeatStatus(area=area, level=new_level, apparent_temp=apparent_temp, source=source,
                      valid_from=now, valid_to=valid_to))
    db.flush()
    after = current_status(db, area, cfg, allow_fetch=False)["level"]  # an override may still win
    changed = after != before
    result = {"affected_missions": [], "affected_workers": []}
    if changed:
        result = apply_level(db, area, after, cfg)
        effects.ws(None, {"type": "heat_alert", "level": after, "area": area})
        _queue_worker_alerts(db, result["affected_workers"], after, effects)
    if source == "admin_override":
        audit.log(db, actor, "heat_override", "heat_status", area,
                  {"level": new_level, "before": before, "valid_to": valid_to.isoformat(), **result})
        effects.n8n("heat_overridden", {"area": area, "level": new_level, "before": before, **result})
    return {"area": area, "level": after, "previous_level": before, "changed": changed,
            "apparent_temp": apparent_temp, "rules": rules_for(after, cfg), **result}


def _queue_worker_alerts(db: Session, worker_ids: list[str], level: str, effects) -> None:
    """Spec §9.4: queue Rafiq calls/SMS. Calls are started by n8n (heat_guardian); here: SMS log only."""
    from .sms import send_sms

    for wid in worker_ids:
        w = db.get(Worker, wid)
        if w:
            send_sms(w.phone, f"[heat_alert:{level}] ReLoop: missions adjusted for heat. No penalty.", "heat_alert")
