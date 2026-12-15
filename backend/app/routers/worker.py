"""Workers, availability, unwell flow, shade zones, heat, history (spec §8.3)."""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import PlainTextResponse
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
    q = select(Mission).where(Mission.status == "offered", (Mission.worker_id == w.id) | (Mission.worker_id.is_(None)))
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
    audit.log(db, w.id, "unwell_reported", "worker", w.id, {"severity": severity, "report_id": rep.id,
                                                              "contact_alerted": contact_alerted})
    fx.n8n("unwell_reported", {"report_id": rep.id, "worker_id": w.id, "worker_name": w.display_name,
                               "severity": severity, "worker_words": body.worker_words,
                               "shade": zones[:1], "contact_alerted": contact_alerted})
    return {"report_id": rep.id, "severity": severity, "shade": zones, "contact_alerted": contact_alerted,
            "call_190": severity == "severe", "advice_key": "unwell_" + severity}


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
    for m in db.scalars(select(Mission).where(Mission.worker_id == w.id, Mission.status == "completed")
                        .order_by(Mission.completed_at)):
        kg = sum(x.kg for x in db.scalars(select(Weighing).where(Weighing.mission_id == m.id)))
        pay = sum(p.amount for p in db.scalars(select(Payment).where(Payment.mission_id == m.id)))
        funds = {f.fund: f.amount for f in db.scalars(select(FundLedger).where(FundLedger.mission_id == m.id))}
        rows.append({"mission_id": m.id, "date": m.completed_at.date().isoformat() if m.completed_at else "",
                     "type": m.type, "kg": round(kg, 3), "income_tnd": round(pay, 3),
                     "social_fund_tnd": funds.get("social", 0), "equipment_fund_tnd": funds.get("equipment", 0)})
    totals = {k: round(sum(r[k] for r in rows), 3) for k in ("kg", "income_tnd", "social_fund_tnd", "equipment_fund_tnd")}
    if format == "csv":
        buf = io.StringIO()
        wr = csv.DictWriter(buf, fieldnames=["mission_id", "date", "type", "kg", "income_tnd", "social_fund_tnd",
                                              "equipment_fund_tnd"])
        wr.writeheader()
        wr.writerows(rows)
        return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="history_{w.id}.csv"'})
    return {"worker_id": w.id, "missions": rows, "totals": totals | {"missions": len(rows)}}
