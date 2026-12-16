"""Part D endpoints: delivery verification at the partner, daily payment (partner / micro-point), weekly partner
invoice, worker earnings, admin lists (missions, deliveries, overdue payouts, outbound calls)."""
from __future__ import annotations

import json
from datetime import date as Date
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg, not_found
from ..models import DeliveryVerification, Mission, Partner, Worker
from ..services import calls
from ..services import mission_ops as ops
from ..services import payouts as pay
from ..services.delivery import verify_delivery
from ..services.earnings import worker_earnings
from ..ws import Effects

router = APIRouter(tags=["delivery-payment"])


class PayoutIn(BaseModel):
    method: Literal["cash", "wallet"] = Field("cash", examples=["cash"])
    paid_by: Literal["partner", "micropoint"] = Field("partner", examples=["partner"])
    amount: float = Field(..., ge=0, examples=[13.617], description="must equal the worker share due (from the backend)")
    payer_id: Optional[str] = Field(None, examples=["partner-recycler-todo"])


class MicropointPayoutIn(BaseModel):
    worker_id: str = Field(..., examples=["w-moussa"])
    date: Optional[Date] = Field(None, description="local day (default today)")


def _run(fn):
    try:
        return fn()
    except pay.PayoutError as e:
        raise bad(e.code, e.status, message=e.message, **e.extra)
    except ops.FlowError as e:
        raise bad(e.code, e.status, message=e.message)


@router.post("/missions/{mission_id}/delivery",
             summary="Partner verifies a delivery: photo + kg per material (+ worker QR) -> final price, share DUE")
async def delivery(mission_id: str, bg: BackgroundTasks, partner_id: str = Form(...),
                   weights: str = Form(..., description='JSON {"pet": 7.08, "can": 1.86}'),
                   worker_qr: Optional[str] = Form(None, description="worker card id (CARD-0001) or a QR token"),
                   photo: Optional[UploadFile] = File(None), db: Session = Depends(get_db),
                   conf: dict = Depends(cfg)):
    try:
        w = json.loads(weights)
    except (TypeError, ValueError):
        raise bad("weights_not_json", 422, message='weights = JSON {"pet": 7.1}')
    raw = await photo.read() if photo is not None else None
    fx = Effects()
    m = _run(lambda: ops.get_mission(db, mission_id))
    out = _run(lambda: verify_delivery(db, m, partner_id, w, raw or None, worker_qr, conf, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/missions/{mission_id}/delivery", summary="Latest delivery verification + payment state")
def delivery_get(mission_id: str, db: Session = Depends(get_db)):
    m = _run(lambda: ops.get_mission(db, mission_id))
    v = ops.latest_verification(db, m.id)
    return {"mission_id": m.id, "status": m.status, "verification": _ver(v) if v else None,
            "payment": pay.payment_state(db, m.id)}


@router.post("/missions/{mission_id}/payout",
             summary="Record that the partner / micro-point paid the worker share (exact amount; ReMedina holds nothing)")
def payout(mission_id: str, body: PayoutIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    m = _run(lambda: ops.get_mission(db, mission_id))
    fx = Effects()
    out = _run(lambda: pay.record_payout(db, m, body.method, body.paid_by, body.amount, body.payer_id, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/micropoints/{partner_id}/daily-payouts", summary="Micro-point: that day's verified missions to pay")
def micropoint_daily(partner_id: str, date: Optional[Date] = None, db: Session = Depends(get_db),
                     conf: dict = Depends(cfg)):
    p = _run(lambda: pay.get_micropoint(db, partner_id))
    return pay.micropoint_daily(db, p, date, conf)


@router.post("/micropoints/{partner_id}/payout", summary="Micro-point pays all of a worker's due missions of the day")
def micropoint_payout(partner_id: str, body: MicropointPayoutIn, bg: BackgroundTasks, db: Session = Depends(get_db),
                      conf: dict = Depends(cfg)):
    p = _run(lambda: pay.get_micropoint(db, partner_id))
    fx = Effects()
    out = _run(lambda: pay.micropoint_pay_worker(db, p, body.worker_id, body.date, conf, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/collab/{partner_id}/invoice", summary="Weekly invoice: protection 5% + equipment 3% + platform 12%")
def invoice(partner_id: str, week: Optional[str] = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p = db.get(Partner, partner_id)
    if not p:
        raise not_found("partner")
    return _run(lambda: pay.partner_invoice(db, p, week, conf))


@router.get("/workers/{worker_id}/earnings", summary="Worker ledger: paid today / this month, due, funds saved")
def earnings(worker_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    if not db.get(Worker, worker_id):
        raise not_found("worker")
    return worker_earnings(db, worker_id, conf)


# ---------- admin ----------

def _ver(v: DeliveryVerification) -> dict:
    return {"verification_id": v.id, "mission_id": v.mission_id, "partner_id": v.partner_id, "status": v.status,
            "coherent": v.coherent, "vision_status": v.vision_status, "reasons": v.reasons or [],
            "weights": v.weights, "photo_counts": v.photo_counts, "photo_stored": bool(v.photo_path),
            "created_at": v.created_at.isoformat() if v.created_at else None}


@router.get("/admin/missions", summary="All missions with status, worker, area, window, total (?status=)")
def admin_missions(status: Optional[str] = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    q = select(Mission).order_by(Mission.scheduled_start.desc(), Mission.id)
    if status:
        q = q.where(Mission.status == status)
    names = {w.id: w.display_name for w in db.scalars(select(Worker))}
    out = []
    for m in db.scalars(q):
        mp = ops.mission_public(db, m, conf)
        out.append({k: mp[k] for k in ("mission_id", "type", "status", "worker_id", "area", "neighbourhood_id",
                                       "window", "homes", "total_tnd", "worker_share_tnd", "to_partner_id",
                                       "scheduled_start", "verification")}
                   | {"worker_display": names.get(m.worker_id)})
    return out


@router.get("/admin/deliveries", summary="Delivery verifications (?status=needs_review)")
def admin_deliveries(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = select(DeliveryVerification).order_by(DeliveryVerification.created_at.desc())
    if status:
        q = q.where(DeliveryVerification.status == status)
    return [_ver(v) | {"payment": pay.payment_state(db, v.mission_id)} for v in db.scalars(q)]


@router.get("/admin/payouts/overdue", summary="Verified missions whose worker share is still due after 24 h")
def admin_overdue(db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    return pay.overdue_payouts(db, conf)


@router.get("/admin/outbound-calls", summary="Confirmation calls queued (via n8n or direct Pipecat fallback)")
def admin_outbound_calls():
    return list(calls.OUTBOUND)
