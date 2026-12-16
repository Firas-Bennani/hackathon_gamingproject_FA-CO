"""Admin + n8n-facing orchestration endpoints (spec §8.5): dispatch, heat, contests, demo steps, supervision."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg, not_found
from ..models import AuditLog, Contest, FraudFlag, FundLedger, Mission, Payment
from ..schemas import AdminHeatIn, ContestDecisionIn, DispatchIn, HeatEvaluateIn
from ..security import require_service_key
from ..services import audit, n8n_client, sms
from ..services import demo as demo_steps
from ..services import mission_ops as ops
from ..services.dispatch import run_dispatch
from ..services.geo import area_coords, normalise_area
from ..services.heat import fetch_open_meteo, level_for_temp, record_and_apply
from ..ws import Effects, manager

router = APIRouter(tags=["admin"])


@router.post("/dispatch/run", summary="Group waiting bags into missions; returns workers to contact (n8n morning dispatch)",
             dependencies=[Depends(require_service_key)])
def dispatch_run(bg: BackgroundTasks, body: DispatchIn | None = None, db: Session = Depends(get_db),
                 conf: dict = Depends(cfg)):
    body = body or DispatchIn()
    fx = Effects()  # Part F: 'mission_available_for_worker' events for open notify requests
    out = run_dispatch(db, conf, body.neighbourhood_id, [d.model_dump() for d in body.deliveries], fx=fx)
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/admin/notify-requests", summary="Part F: 'call me when a mission appears' requests (open/notified/expired)")
def notify_requests(status: str | None = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    from ..models import NotifyRequest
    from ..services.nearby import expire_requests, request_public

    expire_requests(db, conf)
    db.commit()
    q = select(NotifyRequest).order_by(NotifyRequest.created_at.desc())
    if status:
        q = q.where(NotifyRequest.status == status)
    return [request_public(r) for r in db.scalars(q)]


@router.post("/heat/evaluate", summary="Apply an Open-Meteo reading (n8n heat guardian): level, changed, affected",
             dependencies=[Depends(require_service_key)])
def heat_evaluate(body: HeatEvaluateIn, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    area = normalise_area(body.area, conf)
    temp = body.apparent_temp
    if temp is None and body.hourly_apparent_temp:
        temp = max(body.hourly_apparent_temp)
    source = "n8n"
    if temp is None and body.fetch:
        coords = area_coords(area, conf)
        temp = fetch_open_meteo(*coords) if coords else None
        source = "open-meteo"
    if temp is None:
        raise bad("apparent_temp_required", message="send apparent_temp, or fetch=true with HEAT_LIVE=1")
    fx = Effects()
    out = record_and_apply(db, area, level_for_temp(temp, conf), temp, source, conf, fx, actor="n8n")
    db.commit()
    fx.schedule(bg)
    return out


@router.post("/admin/heat", summary="Demo override of the heat level (also posts heat_overridden to n8n)")
def admin_heat(body: AdminHeatIn, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    fx = Effects()
    out = record_and_apply(db, normalise_area(body.area, conf), body.level, None, "admin_override", conf, fx,
                           actor="admin", valid_minutes=body.minutes or conf["heat"]["override_minutes"])
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/admin/contests", summary="List contests")
def list_contests(status: str | None = None, db: Session = Depends(get_db)):
    q = select(Contest).order_by(Contest.created_at.desc())
    if status:
        q = q.where(Contest.status == status)
    return [{"contest_id": c.id, "mission_id": c.mission_id, "worker_id": c.worker_id, "reason_text": c.reason_text,
             "status": c.status, "reviewer_note": c.reviewer_note, "created_at": c.created_at.isoformat()}
            for c in db.scalars(q)]


@router.post("/admin/contests/{contest_id}", summary="Human decision on a contest (accept/reject with note)")
def decide_contest(contest_id: str, body: ContestDecisionIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    c = db.get(Contest, contest_id)
    if not c:
        raise not_found("contest")
    if c.status != "open":
        raise bad("contest_already_decided", 409)
    c.status, c.reviewer_note = body.decision, body.note
    adjustment = None
    m = db.get(Mission, c.mission_id)
    if body.decision == "accepted" and body.adjusted_kg and m:
        old = ops.current_quote(db, m)
        inputs = old.inputs if old else {}
        done = m.status in ops.DONE_STATUSES  # completed | delivered_verified | needs_review
        pq = ops.save_quote(db, m, "final" if done else "estimate", body.adjusted_kg,
                            bool(inputs.get("quality_ok")), inputs.get("heat_level", "normal"), conf, actor="admin",
                            # a contest the worker wins never lowers an accepted price (decision #47)
                            min_total=old.total if old and m.status != "offered" else None)
        adjustment = {"new_quote_id": pq.id, "new_total": pq.total}
        if done and old:
            delta = round(pq.worker_share - old.worker_share, 3)
            if delta > 0:  # daily payment: the extra share is DUE, paid by the partner / micro-point (Part D)
                pay = Payment(mission_id=m.id, worker_id=m.worker_id, amount=delta, method="cash", status="due")
                db.add(pay)
                db.flush()
                db.add(FundLedger(worker_id=m.worker_id, fund="social", amount=round(pq.social - old.social, 3),
                                  mission_id=m.id))
                db.add(FundLedger(worker_id=m.worker_id, fund="equipment",
                                  amount=round(pq.equipment - old.equipment, 3), mission_id=m.id))
                audit.log(db, "admin", "payment_created", "payment", pay.id, {"mission_id": m.id, "amount": delta,
                                                                              "reason": "contest_accepted"})
                adjustment["extra_payment"] = delta
    audit.log(db, "admin", "contest_decision", "contest", c.id,
              {"decision": c.status, "note": c.reviewer_note, "adjustment": adjustment})
    db.commit()
    return {"contest_id": c.id, "status": c.status, "reviewer_note": c.reviewer_note, "adjustment": adjustment}


@router.post("/admin/missions/{mission_id}/pause", summary="Supervisor pauses a mission (no penalty)")
def pause_mission(mission_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = db.get(Mission, mission_id)
    if not m:
        raise not_found("mission")
    if m.status in ("offered", "accepted", "in_progress"):
        m.paused_from, m.status = m.status, "paused"
    audit.log(db, "admin", "mission_paused", "mission", m.id, {})
    db.commit()
    return ops.mission_public(db, m, conf)


@router.post("/admin/missions/{mission_id}/resume", summary="Supervisor resumes a paused mission")
def resume_mission(mission_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = db.get(Mission, mission_id)
    if not m:
        raise not_found("mission")
    if m.status == "paused":
        m.status, m.paused_from = m.paused_from or "offered", None
    audit.log(db, "admin", "mission_resumed", "mission", m.id, {})
    db.commit()
    return ops.mission_public(db, m, conf)


@router.get("/admin/fraud-flags", summary="Flags for human review (never auto-punished)")
def fraud_flags(db: Session = Depends(get_db)):
    return [{"flag_id": f.id, "kind": f.kind, "entity": f.entity, "entity_id": f.entity_id, "details": f.details,
             "reviewed": f.reviewed, "created_at": f.created_at.isoformat()}
            for f in db.scalars(select(FraudFlag).order_by(FraudFlag.created_at.desc()))]


@router.get("/admin/audit", summary="Audit log (latest first)")
def audit_log(limit: int = 100, db: Session = Depends(get_db)):
    return [{"id": a.id, "actor": a.actor, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "payload": a.payload, "created_at": a.created_at.isoformat()}
            for a in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)))]


@router.get("/admin/sms-outbox", summary="Simulated SMS sent (demo)")
def sms_outbox():
    return list(sms.OUTBOX)


@router.get("/admin/n8n-events", summary="Events the backend posted (or tried to post) to n8n")
def n8n_events():
    return list(n8n_client.SENT)


@router.get("/admin/ws-events", summary="Last WebSocket events broadcast")
def ws_events():
    return manager.history[-50:]


@router.post("/admin/demo/reset", summary="Reset demo data to seed")
def demo_reset(db: Session = Depends(get_db)):
    return demo_steps.reset(db)


@router.post("/admin/demo/step/{name}", summary="Scripted demo step: morning|scan_live|collect|heat_extreme|unwell|boss_win|reset|no_mission_here|deliver|confirmation_call|collab_publish_need|collab_end_of_mission|payment_check_yes|payment_check_no")
def demo_step(name: str, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    fx = Effects()
    try:
        out = demo_steps.run_step(name, db, conf, fx)
    except demo_steps.UnknownStep:
        raise bad("unknown_step", 404, steps=demo_steps.STEPS)
    except ops.FlowError as e:
        raise bad(e.code, e.status, message=e.message)
    db.commit()
    fx.schedule(bg)
    return out
