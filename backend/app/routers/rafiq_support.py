"""What Rafiq's deliberate path needs (Part B, decision #50): the worker's full context, human callbacks, call memory,
and the supervisor list (alerts + callbacks). Everything is read from the DB: Rafiq never invents these facts.

GET  /workers/{id}/context          -> profile, today's missions, heat, last 5 missions, earnings, last 3 call
                                       summaries, open contests, open callbacks, rules  (Rafiq tool get_worker_context)
POST /workers/{id}/callbacks        -> a person from the cooperative calls the worker back (request_human_callback)
GET  /workers/{id}/call-summaries   -> last call summaries (memory across calls)
GET  /admin/alerts                  -> supervisor list: wellbeing alerts + callbacks (?status=open|done&kind=)
POST /admin/alerts/{id}/done        -> mark handled
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import cfg, not_found
from ..models import CallLog, Contest, Mission, Payment, SupervisorAlert, Worker
from ..services import supervision
from ..services.clock import local_now
from ..services.heat import current_status
from ..services.mission_ops import mission_public
from ..ws import Effects

router = APIRouter(tags=["rafiq-support"])

DONE = ("completed", "delivered_verified", "needs_review")
# The rules Rafiq may state (keys + plain English; the prompt says them in Darija). Source for facts_used "rules.*".
RULES = {
    "fair_price": "Prices come only from the backend price breakdown; the accepted estimate is a guaranteed minimum.",
    "right_to_refuse": "The worker can refuse any mission or stop at any time, with no penalty.",
    "no_penalty": "Declining, resting, stopping or being unwell never lowers the worker's level or future offers.",
    "protection": "5% of every mission goes to the worker's social protection fund and 3% to the equipment fund.",
    "daily_payment": "The worker's 80% share is paid the same day: in cash by the partner after delivery, or by the "
                     "micro-point at the end of the day. ReMedina never holds the worker's money.",
    "adults_only": "Only adults (18+) can register and work; children cannot come on missions.",
    "safety_first": "Unwell: stop, rest, water; severe: call 190, do not walk, the contact and a supervisor are alerted.",
}


class CallbackIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    topic: str = Field(..., min_length=1, max_length=2000, examples=["asks how to register with the CNSS"])
    urgency: Literal["low", "normal", "urgent"] = Field("normal", examples=["normal"])
    reason: Optional[str] = Field(None, examples=["Rafiq was not sure of the rule"])


def _worker(db: Session, wid: str) -> Worker:
    w = db.get(Worker, wid)
    if not w:
        raise not_found("worker")
    return w


def call_summaries(db: Session, worker_id: str, n: int = 3) -> list[dict[str, Any]]:
    q = (select(CallLog).where(CallLog.worker_id == worker_id, CallLog.summary.is_not(None))
         .order_by(CallLog.created_at.desc()).limit(n))
    return [{"at": c.created_at.isoformat(timespec="minutes"), "reason": c.reason, "outcome": c.outcome,
             "summary_en": c.summary, "summary_darija": c.summary_darija} for c in db.scalars(q)]


def _earnings(db: Session, w: Worker, conf: dict) -> dict[str, Any]:
    try:  # Part D service (daily payment ledger)
        from ..services.earnings import worker_earnings
        return worker_earnings(db, w.id, conf)
    except ImportError:  # pragma: no cover - older backend: paid payments only
        now = local_now(conf)
        pays = list(db.scalars(select(Payment).where(Payment.worker_id == w.id)))
        month = [p for p in pays if p.created_at and p.created_at.month == now.month and p.created_at.year == now.year]
        return {"paid_this_month": round(sum(p.amount for p in month), 3)}


def worker_context(db: Session, w: Worker, conf: dict) -> dict[str, Any]:
    now = local_now(conf)
    day0 = datetime.combine(now.date(), datetime.min.time())
    area = w.last_known_area or conf["default_area"]
    heat = current_status(db, area, conf)
    today = [mission_public(db, m, conf) for m in db.scalars(
        select(Mission).where(Mission.worker_id == w.id, Mission.scheduled_start >= day0,
                              Mission.scheduled_start < day0 + timedelta(days=1)).order_by(Mission.scheduled_start))]
    last = [mission_public(db, m, conf) for m in db.scalars(
        select(Mission).where(Mission.worker_id == w.id, Mission.status.in_(DONE))
        .order_by(Mission.completed_at.desc()).limit(5))]
    keep = ("mission_id", "status", "area", "homes", "window", "total_tnd", "worker_share_tnd", "type")
    contests = [{"contest_id": c.id, "mission_id": c.mission_id, "reason_text": c.reason_text, "status": c.status}
                for c in db.scalars(select(Contest).where(Contest.worker_id == w.id, Contest.status == "open"))]
    callbacks = [{"alert_id": a.id, "topic": a.topic, "urgency": a.urgency,
                  "created_at": a.created_at.isoformat(timespec="minutes")}
                 for a in supervision.open_alerts(db, w.id, "callback")]
    return {
        "worker_id": w.id,
        "now_local": now.strftime("%Y-%m-%d %H:%M"),
        "profile": {"name": w.display_name, "age_band": "adult" if w.is_adult else "minor", "level": w.level,
                    "language": w.language, "role": w.role, "area": area, "available_today": w.available_today,
                    "emergency_contact_present": bool(w.emergency_contact_phone), "has_smartphone": w.has_smartphone},
        "heat": {"area": area, "level": heat["level"], "apparent_temp": heat["apparent_temp"],
                 "rule_text_key": heat["rules"]["rule_text_key"], "paused_hours": heat["rules"]["paused_hours"]},
        "today_missions": [{k: m.get(k) for k in keep} for m in today],
        "last_missions": [{k: m.get(k) for k in keep} for m in last],
        "earnings": _earnings(db, w, conf),
        "call_summaries": call_summaries(db, w.id, 3),
        "open_contests": contests,
        "open_callbacks": callbacks,
        "rules": RULES,
    }


@router.get("/workers/{worker_id}/context", summary="Rafiq deliberate path: full worker context (no invented facts)")
def get_context(worker_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    out = worker_context(db, _worker(db, worker_id), conf)
    db.commit()  # current_status may cache a heat reading
    return out


def request_callback(db: Session, w: Worker, topic: str, urgency: str, conf: dict, fx: Effects,
                     reason: str | None = None) -> SupervisorAlert:
    return supervision.create_alert(db, "callback", w, topic, urgency, conf, fx, details={"reason": reason},
                                    event="human_callback_requested")


@router.post("/workers/{worker_id}/callbacks", summary="A person from the cooperative will call the worker back")
def post_callback(worker_id: str, body: CallbackIn, bg: BackgroundTasks, db: Session = Depends(get_db),
                  conf: dict = Depends(cfg)):
    fx = Effects()
    a = request_callback(db, _worker(db, worker_id), body.topic, body.urgency, conf, fx, body.reason)
    db.commit()
    fx.schedule(bg)
    return {"ok": True, "callback_id": a.id, "urgency": a.urgency, "status": a.status}


@router.get("/workers/{worker_id}/call-summaries", summary="Last call summaries (Darija + English), newest first")
def get_call_summaries(worker_id: str, n: int = 3, db: Session = Depends(get_db)):
    _worker(db, worker_id)
    return {"worker_id": worker_id, "summaries": call_summaries(db, worker_id, max(1, min(n, 20)))}


@router.get("/admin/alerts", summary="Supervisor list: wellbeing alerts + human callbacks")
def list_alerts(status: str | None = "open", kind: str | None = None, db: Session = Depends(get_db)):
    q = select(SupervisorAlert).order_by(SupervisorAlert.created_at.desc())
    if status:
        q = q.where(SupervisorAlert.status == status)
    if kind:
        q = q.where(SupervisorAlert.kind == kind)
    return [supervision.alert_public(a) for a in db.scalars(q.limit(200))]


@router.post("/admin/alerts/{alert_id}/done", summary="Supervisor marks an alert / callback as handled")
def alert_done(alert_id: str, db: Session = Depends(get_db)):
    a = db.get(SupervisorAlert, alert_id)
    if not a:
        raise not_found("alert")
    supervision.mark_done(db, a)
    db.commit()
    return supervision.alert_public(a)
