"""Supervisor alerts and human callbacks (Parts A4 / B4, decision #50).

Stored in the backend (admin list GET /admin/alerts) AND sent to n8n (wf_agent_wellbeing / callback workflow) AND
a simulated SMS to the DEMO supervisor phone: the supervisor is alerted even when n8n is down (direct fallback).
Rafiq only ever says "we alerted ..." / "someone will call you back": nothing here promises an arrival time.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import SupervisorAlert, Worker, utcnow
from . import audit
from .sms import send_sms

URGENCIES = ("low", "normal", "urgent")


def supervisor_phone(cfg: dict[str, Any]) -> str | None:
    return (cfg.get("supervision") or {}).get("supervisor_phone")


def create_alert(db: Session, kind: str, worker: Worker | None, topic: str, urgency: str, cfg: dict[str, Any],
                 fx, details: dict[str, Any] | None = None, event: str | None = None) -> SupervisorAlert:
    urgency = urgency if urgency in URGENCIES else "normal"
    a = SupervisorAlert(kind=kind, worker_id=worker.id if worker else None, topic=(topic or "")[:2000],
                        urgency=urgency, details=details or {})
    db.add(a)
    db.flush()
    who = worker.display_name if worker else "?"
    sms = send_sms(supervisor_phone(cfg), f"[ReMedina superviseur] {kind} ({urgency}) - {who}: {a.topic[:140]}",
                   f"supervisor_{kind}")
    a.n8n_status = "queued" if event else None
    audit.log(db, worker.id if worker else "rafiq", f"supervisor_alert_{kind}", "supervisor_alert", a.id,
              {"urgency": urgency, "topic": a.topic, "sms_to": sms["to"]})
    if event:
        fx.n8n(event, {"alert_id": a.id, "kind": kind, "worker_id": a.worker_id, "worker_name": who,
                       "topic": a.topic, "urgency": urgency, **(details or {})})
    return a


def alert_public(a: SupervisorAlert) -> dict[str, Any]:
    return {"alert_id": a.id, "kind": a.kind, "worker_id": a.worker_id, "topic": a.topic, "urgency": a.urgency,
            "status": a.status, "details": a.details, "created_at": a.created_at.isoformat() if a.created_at else None,
            "done_at": a.done_at.isoformat() if a.done_at else None}


def open_alerts(db: Session, worker_id: str | None = None, kind: str | None = None) -> list[SupervisorAlert]:
    q = select(SupervisorAlert).where(SupervisorAlert.status == "open").order_by(SupervisorAlert.created_at.desc())
    if worker_id:
        q = q.where(SupervisorAlert.worker_id == worker_id)
    if kind:
        q = q.where(SupervisorAlert.kind == kind)
    return list(db.scalars(q))


def mark_done(db: Session, a: SupervisorAlert) -> SupervisorAlert:
    a.status, a.done_at = "done", utcnow()
    audit.log(db, "admin", "supervisor_alert_done", "supervisor_alert", a.id, {})
    return a
