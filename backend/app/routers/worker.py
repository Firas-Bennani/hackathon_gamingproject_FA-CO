"""Workers, availability, unwell flow, shade zones, heat, history (spec §8.3)."""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg, not_found
from ..logging_setup import redact_phone
from ..models import FundLedger, Mission, Payment, UnwellReport, Weighing, Worker
from ..schemas import AvailabilityIn, UnwellIn
from ..services import audit, shade
from ..services.geo import area_coords, normalise_area
from ..services.heat import current_status
from ..services.mission_ops import mission_public
from ..services.sms import send_sms
from ..ws import Effects

router = APIRouter(tags=["workers"])


def worker_public(w: Worker) -> dict[str, Any]:
    return {"worker_id": w.id, "name": w.name, "display_name": w.display_name, "language": w.language,
            "role": w.role, "level": w.level, "coop_id": w.coop_id, "qr_card_id": w.qr_card_id,
            "has_smartphone": w.has_smartphone, "available_today": w.available_today, "area": w.last_known_area,
            "consent_voice": w.consent_voice, "consent_gps": w.consent_gps,
            "phone": redact_phone(w.phone), "emergency_contact_set": bool(w.emergency_contact_phone)}


def _worker(db: Session, worker_id: str) -> Worker:
    w = db.get(Worker, worker_id)
    if not w:
        raise not_found("worker")
    return w


@router.get("/workers", summary="List workers (dashboard / demo)")
def list_workers(db: Session = Depends(get_db)):
    return [worker_public(w) for w in db.scalars(select(Worker).order_by(Worker.id))]


@router.get("/workers/{worker_id}", summary="Worker profile (Rafiq get_worker_profile)")
def get_worker(worker_id: str, db: Session = Depends(get_db)):
    return worker_public(_worker(db, worker_id))


def available_missions(db: Session, w: Worker, conf: dict) -> dict[str, Any]:
    """Missions this worker can accept now. Respects heat: none in 'extreme'; in 'dangerous' none during paused hours."""
    area = w.last_known_area or conf["default_area"]
    heat = current_status(db, area, conf)
    if heat["level"] == "extreme":
        return {"heat_level": "extreme", "rule_text_key": heat["rules"]["rule_text_key"], "missions": []}
    # Own area only (or explicitly offered to this worker): open missions in OTHER areas are suggested by
    # GET /workers/{id}/missions/nearby instead (Part F), with distance / travel time / heat checks.
    own_area = normalise_area(area, conf)
    q = select(Mission).where(Mission.status == "offered", (Mission.worker_id == w.id) | (
        Mission.worker_id.is_(None) & (Mission.area == own_area)))
    role_type = "delivery" if w.role == "rider" else "collection"
    ms = [m for m in db.scalars(q.order_by(Mission.scheduled_start, Mission.id)) if m.type == role_type]
    if heat["level"] == "dangerous":
        from ..services.clock import overlaps, parse_hhmm
        from datetime import datetime
        p0, p1 = (parse_hhmm(x) for x in conf["heat"]["paused_hours_when_dangerous"])
        ms = [m for m in ms if not (m.scheduled_start and overlaps(
            m.scheduled_start, m.scheduled_end, datetime.combine(m.scheduled_start.date(), p0),
            datetime.combine(m.scheduled_start.date(), p1)))]
    from ..services.mission_ops import refresh_offer_quote
    for m in ms:  # the price shown is the price accepted (warm bonus already included when warm)
        refresh_offer_quote(db, m, heat["level"], conf)
    db.commit()
    return {"heat_level": heat["level"], "rule_text_key": heat["rules"]["rule_text_key"],
            "missions": [mission_public(db, m, conf) for m in ms]}


@router.get("/workers/{worker_id}/missions/available", summary="Missions the worker can accept now (heat-aware)")
def missions_available(worker_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    return available_missions(db, _worker(db, worker_id), conf)


@router.get("/workers/{worker_id}/missions/nearby",
            summary="Part F: nearest OTHER areas with open missions (radius by role, heat, reachable window; max 2)")
def missions_nearby(worker_id: str, area: str | None = None, lat: float | None = None, lon: float | None = None,
                    db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    from ..services.nearby import find_nearby

    out = find_nearby(db, _worker(db, worker_id), conf, area=area, lat=lat, lon=lon)
    db.commit()  # an offer quote may have been refreshed (warm bonus) so the price shown is the price accepted
    return out


class NotifyIn(BaseModel):
    area: str | None = None
    until: str | None = None  # ISO datetime or local "HH:MM"; default = end of today (local)


@router.post("/workers/{worker_id}/notify-when-available",
             summary="Part F: 'call me when a mission appears in <area>' (dispatch marks it notified)")
def notify_when_available(worker_id: str, bg: BackgroundTasks, body: NotifyIn | None = None,
                          db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    from ..services.nearby import create_request

    body = body or NotifyIn()
    fx = Effects()
    try:
        r = create_request(db, _worker(db, worker_id), body.area, body.until, conf, fx)
    except ValueError:
        raise bad("invalid_until", message="until must be an ISO datetime or HH:MM")
    db.commit()
    fx.schedule(bg)
    return {"ok": True, "request_id": r.id, "area": r.area, "until": r.until.isoformat(),
            "until_local": f"{r.until:%H:%M}"}


@router.get("/workers/{worker_id}/missions", summary="Worker's current missions (accepted / in progress / paused / offered)")
def worker_missions(worker_id: str, include_completed: bool = False, db: Session = Depends(get_db),
                    conf: dict = Depends(cfg)):
    w = _worker(db, worker_id)
    q = select(Mission).where(Mission.worker_id == w.id)
    if not include_completed:
        q = q.where(Mission.status.in_(["offered", "accepted", "in_progress", "paused"]))
    return {"worker_id": w.id, "missions": [mission_public(db, m, conf)
                                            for m in db.scalars(q.order_by(Mission.scheduled_start, Mission.id))]}


@router.post("/workers/{worker_id}/availability", summary="Set availability today + area")
def set_availability(worker_id: str, body: AvailabilityIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    w = _worker(db, worker_id)
    w.available_today = body.available_today
    if body.area:
        w.last_known_area = normalise_area(body.area, conf)
    audit.log(db, w.id, "availability_set", "worker", w.id, {"available_today": w.available_today,
                                                               "area": w.last_known_area})
    db.commit()
    return {"ok": True, "worker_id": w.id, "available_today": w.available_today, "area": w.last_known_area}


def report_unwell(db: Session, w: Worker, body: UnwellIn, conf: dict, fx: Effects) -> dict[str, Any]:
    lat, lon = body.lat, body.lon
    if lat is None or lon is None:
        coords = area_coords(body.area or w.last_known_area or conf["default_area"], conf) or \
            area_coords(conf["default_area"], conf)
        lat, lon = coords
    zones = shade.nearest(db, lat, lon, conf)
    severity = body.severity
    rep = UnwellReport(worker_id=w.id, lat=lat if w.consent_gps or body.lat is None else None,
                       lon=lon if w.consent_gps or body.lat is None else None, severity=severity,
                       worker_words=body.worker_words, shade_zone_id=zones[0]["id"] if zones else None)
    db.add(rep)
    contact_alerted = False
    if w.emergency_contact_phone:
        place = zones[0]["name"] if zones else "?"
        send_sms(w.emergency_contact_phone,
                 f"[ReLoop] {w.display_name} ne se sent pas bien ({severity}). Point d'ombre: {place}."
                 + (" Urgence: appelez le 190 (SAMU)." if severity == "severe" else ""), "unwell_contact")
        contact_alerted = True
    rep.contact_alerted = contact_alerted
    db.flush()
    # Part A3: the worker's active mission is paused, no penalty (mild and severe).
    paused = []
    for m in db.scalars(select(Mission).where(Mission.worker_id == w.id,
                                              Mission.status.in_(["accepted", "in_progress"]))):
        m.paused_from, m.status = m.status, "paused"
        paused.append(m.id)
        audit.log(db, w.id, "mission_paused", "mission", m.id, {"reason": "worker_unwell", "penalty": 0})
    # Part A4: supervisor alert, stored here (admin list) even when n8n is down; n8n wf_agent_wellbeing gets the
    # unwell_reported event below with the alert id.
    from ..services.supervision import create_alert
    alert = create_alert(db, "unwell", w, f"unwell ({severity}): {body.worker_words or ''}".strip(),
                         "urgent" if severity == "severe" else "normal", conf, fx,
                         details={"report_id": rep.id, "severity": severity})
    # Severe: the worker must NOT walk; a shade place is only worth mentioning if it is under one minute away
    # (and only "if someone can help you move"). Distance in metres, so "under 1 minute" is exact.
    speed = conf["shade"]["walking_m_per_min"]
    near = zones[0] if zones and zones[0]["distance_m"] < speed else None
    audit.log(db, w.id, "unwell_reported", "worker", w.id, {"severity": severity, "report_id": rep.id,
                                                              "contact_alerted": contact_alerted,
                                                              "missions_paused": paused, "alert_id": alert.id})
    fx.n8n("unwell_reported", {"report_id": rep.id, "worker_id": w.id, "worker_name": w.display_name,
                               "severity": severity, "worker_words": body.worker_words,
                               "shade": zones[:1], "contact_alerted": contact_alerted,
                               "supervisor_alert_id": alert.id, "missions_paused": paused})
    return {"report_id": rep.id, "severity": severity, "shade": zones, "contact_alerted": contact_alerted,
            "call_190": severity == "severe", "advice_key": "unwell_" + severity,
            # what Rafiq may say about the contact: an alert was SENT; nothing about arrival (Part A2)
            "contact_status": "alert_sent" if contact_alerted else "no_contact_on_file",
            "supervisor_alerted": True, "supervisor_alert_id": alert.id, "missions_paused": paused,
            "do_not_walk": severity == "severe",
            "shade_under_1_min": ({"name": near["name"], "distance_m": near["distance_m"]} if near else None)}


@router.post("/workers/{worker_id}/unwell", summary="Worker feels unwell -> nearest shade + emergency contact (simulated)")
def unwell(worker_id: str, body: UnwellIn, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    fx = Effects()
    out = report_unwell(db, _worker(db, worker_id), body, conf, fx)
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/shade-zones/nearest", summary="Top 3 shade / rest / water points (?lat&lon or ?area)")
def shade_nearest(lat: float | None = None, lon: float | None = None, area: str | None = None,
                  db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    if lat is None or lon is None:
        coords = area_coords(area, conf) if area else None
        if not coords:
            raise bad("lat_lon_or_known_area_required", known_areas=list(conf["areas"].keys()))
        lat, lon = coords
    return {"origin": {"lat": lat, "lon": lon}, "zones": shade.nearest(db, lat, lon, conf)}


@router.get("/heat", summary="Heat level, apparent temperature, rules in force")
def heat(area: str | None = Query(None, examples=["bab-souika"]), db: Session = Depends(get_db),
         conf: dict = Depends(cfg)):
    return current_status(db, normalise_area(area, conf), conf)


@router.get("/workers/{worker_id}/history", summary="Missions, kg, income, fund contributions (?format=csv)")
def history(worker_id: str, format: str = "json", db: Session = Depends(get_db)):
    w = _worker(db, worker_id)
    rows = []
    from ..services.mission_ops import DONE_STATUSES

    for m in db.scalars(select(Mission).where(Mission.worker_id == w.id, Mission.status.in_(DONE_STATUSES))
                        .order_by(Mission.completed_at)):
        kg = sum(x.kg for x in db.scalars(select(Weighing).where(Weighing.mission_id == m.id)))
        pays = db.scalars(select(Payment).where(Payment.mission_id == m.id)).all()
        pay = sum(p.amount for p in pays)
        funds: dict[str, float] = {}
        for f in db.scalars(select(FundLedger).where(FundLedger.mission_id == m.id)):
            funds[f.fund] = round(funds.get(f.fund, 0) + f.amount, 3)
        rows.append({"mission_id": m.id, "date": m.completed_at.date().isoformat() if m.completed_at else "",
                     "type": m.type, "kg": round(kg, 3), "income_tnd": round(pay, 3),
                     "social_fund_tnd": funds.get("social", 0), "equipment_fund_tnd": funds.get("equipment", 0),
                     "due_tnd": round(sum(p.amount for p in pays if p.status == "due"), 3), "status": m.status})
    totals = {k: round(sum(r[k] for r in rows), 3) for k in ("kg", "income_tnd", "social_fund_tnd", "equipment_fund_tnd",
                                                              "due_tnd")}
    if format == "csv":
        buf = io.StringIO()
        wr = csv.DictWriter(buf, fieldnames=["mission_id", "date", "type", "kg", "income_tnd", "social_fund_tnd",
                                              "equipment_fund_tnd", "due_tnd", "status"])
        wr.writeheader()
        wr.writerows(rows)
        return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="history_{w.id}.csv"'})
    return {"worker_id": w.id, "missions": rows, "totals": totals | {"missions": len(rows)}}
