"""Signed QR codes, 60 s expiry (spec §8.2)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import bad, cfg, not_found
from ..models import Bag, Worker
from ..schemas import QRIssueIn, QRValidateIn
from ..security import QRError, issue_token, verify_token
from ..services import audit
from .game import bag_public

router = APIRouter(prefix="/qr", tags=["qr"])


@router.post("/issue", summary="Issue a signed QR token (exp = now + 60 s)")
def issue(body: QRIssueIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    model = Bag if body.subject_type == "bag" else Worker
    if not db.get(model, body.subject_id):
        raise not_found(body.subject_type)
    t = issue_token(body.subject_type, body.subject_id, conf["qr"]["ttl_seconds"], get_settings().qr_secret)
    return {"subject_type": body.subject_type, "subject_id": body.subject_id, "qr_token": t["token"],
            "exp": t["exp"], "ttl_seconds": t["ttl_seconds"]}


@router.post("/validate", summary="Validate signature + expiry, link bag <-> worker, return bag contents")
def validate(body: QRValidateIn, db: Session = Depends(get_db)):
    worker = db.get(Worker, body.scanner_worker_id)
    if not worker:
        raise not_found("worker")
    try:
        payload = verify_token(body.token, get_settings().qr_secret)
    except QRError as e:
        raise bad(f"qr_{e.code}", 401 if e.code != "expired" else 410)
    if payload["t"] == "worker":
        w = db.get(Worker, payload["id"])
        if not w:
            raise not_found("worker")
        return {"valid": True, "subject_type": "worker", "worker": {"worker_id": w.id, "display_name": w.display_name,
                                                                     "role": w.role, "level": w.level}}
    bag = db.get(Bag, payload["id"])
    if not bag:
        raise not_found("bag")
    if bag.status == "collected":
        raise bad("already_collected", 409)
    audit.log(db, worker.id, "qr_validated", "bag", bag.id, {"exp": payload["exp"]})
    db.commit()
    return {"valid": True, "subject_type": "bag", "scanner_worker_id": worker.id, "bag": bag_public(db, bag),
            "next": f"POST /api/v1/bags/{bag.id}/confirm"}
