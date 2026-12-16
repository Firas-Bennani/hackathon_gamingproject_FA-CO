"""Missions lifecycle (spec §8.3)."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg
from ..models import Contest, Weighing, Worker
from ..schemas import ContestIn, StartIn, WeighIn, WorkerRef
from ..services import audit, fraud
from ..services import mission_ops as ops
from ..ws import Effects

router = APIRouter(prefix="/missions", tags=["missions"])


def _m(db, mission_id):
    try:
        return ops.get_mission(db, mission_id)
    except ops.FlowError as e:
        raise bad(e.code, e.status)


def _run(fn):
    try:
        return fn()
    except ops.FlowError as e:
        raise bad(e.code, e.status, message=e.message)


@router.get("/{mission_id}", summary="Mission details")
def get_mission(mission_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    return ops.mission_public(db, _m(db, mission_id), conf)


@router.post("/{mission_id}/accept", summary="Accept a mission")
def accept(mission_id: str, bg: BackgroundTasks, body: WorkerRef | None = None, db: Session = Depends(get_db),
           conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    fx = Effects()
    _run(lambda: ops.accept(db, m, body.worker_id if body else None, conf, fx))  # WS mission_assigned
    db.commit()
    fx.schedule(bg)
    return {"ok": True, "mission": ops.mission_public(db, m, conf)}


@router.post("/{mission_id}/decline", summary="Decline a mission (never penalised; re-offered to the next worker)")
def decline(mission_id: str, body: WorkerRef | None = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    _run(lambda: ops.decline(db, m, body.worker_id if body else None, conf))
    db.commit()
    return {"ok": True, "penalty": 0, "mission_id": m.id}


@router.post("/{mission_id}/start", summary="Start (GPS stored only with consent)")
def start(mission_id: str, body: StartIn | None = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    if m.status != "accepted":
        raise bad(f"cannot_start_{m.status}", 409)
    w = db.get(Worker, m.worker_id)
    gps_stored = False
    if body and body.lat is not None and body.lon is not None and w and w.consent_gps:
        m.start_lat, m.start_lon, gps_stored = body.lat, body.lon, True
    m.status = "in_progress"
    audit.log(db, m.worker_id, "mission_started", "mission", m.id, {"gps_stored": gps_stored})
    db.commit()
    return {"ok": True, "gps_stored": gps_stored, "mission": ops.mission_public(db, m, conf)}


@router.post("/{mission_id}/weigh", summary="Record kg for one material (worker or partner)")
def weigh(mission_id: str, body: WeighIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    if m.status not in ("accepted", "in_progress"):
        raise bad(f"cannot_weigh_{m.status}", 409)
    try:
        fraud.check_deposit_kg(body.kg, conf)
    except ValueError as e:
        raise bad("kg_rejected", 422, message=str(e))
    w = Weighing(mission_id=m.id, material=body.material, kg=body.kg, weighed_by=body.weighed_by)
    db.add(w)
    db.commit()
    return {"weighing_id": w.id, "mission_id": m.id, "material": w.material, "kg": w.kg, "weighed_by": w.weighed_by}


@router.post("/{mission_id}/complete", summary="Final price from weighings, split, payment, funds, points, events")
def complete(mission_id: str, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    fx = Effects()
    out = _run(lambda: ops.complete(db, m, conf, fx, actor=m.worker_id))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/{mission_id}/price", summary="Price quote with full breakdown (latest: estimate or final)")
def price(mission_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    pq = ops.current_quote(db, m)
    if not pq:
        raise bad("no_quote", 404)
    return ops.quote_public(pq, conf)


@router.post("/{mission_id}/contest", summary="Contest a price -> human review (n8n wf_agent_contest)")
def contest(mission_id: str, body: ContestIn, bg: BackgroundTasks, db: Session = Depends(get_db),
            conf: dict = Depends(cfg)):
    m = _m(db, mission_id)
    c = Contest(mission_id=m.id, worker_id=body.worker_id or m.worker_id, reason_text=body.reason_text)
    db.add(c)
    db.flush()
    pq = ops.current_quote(db, m)
    audit.log(db, c.worker_id or "unknown", "contest_opened", "contest", c.id, {"mission_id": m.id})
    db.commit()
    fx = Effects()
    fx.n8n("contest_opened", {"contest_id": c.id, "mission_id": m.id, "worker_id": c.worker_id,
                              "reason_text": c.reason_text, "quote": ops.quote_public(pq, conf) if pq else None})
    fx.schedule(bg)
    return {"contest_id": c.id, "status": c.status, "message_key": "contest_human_will_check"}
