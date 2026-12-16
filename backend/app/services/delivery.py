"""Delivery verification at the partner (Part D) + the data Rafiq reads in the confirmation call.

verify_delivery: worker card / mission QR check -> photo stored -> items counted on the photo (vision, optional) ->
final price exactly like POST /complete (mission_ops.settle, price promise kept) -> coherence decision:
  delivered_verified  (coherent with the estimate)
  needs_review        (admin list; the worker is still owed their share, never punished, can contest)
"""
from __future__ import annotations

import io
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import DeliveryVerification, Mission, Partner, Weighing, Worker, utcnow
from ..security import QRError, verify_token
from . import audit, calls, fraud
from .earnings import worker_earnings
from .mission_ops import FlowError, current_quote, latest_verification, mission_public, settle
from .money import money_words, msum
from .payouts import payment_state
from .split import d, money


def check_worker_qr(m: Mission, worker: Worker | None, worker_qr: str | None) -> str | None:
    """None if no QR given; 'card' / 'worker_token' / 'mission_token' when it matches; FlowError 409 otherwise."""
    if not worker_qr or not worker_qr.strip():
        return None
    v = worker_qr.strip()
    if worker and worker.qr_card_id and v == worker.qr_card_id:
        return "card"
    try:
        payload = verify_token(v, get_settings().qr_secret)
    except QRError as e:
        raise FlowError(409, "worker_qr_mismatch", f"QR not valid for this mission ({e.code})")
    if payload.get("t") == "worker" and payload.get("id") == m.worker_id:
        return "worker_token"
    if payload.get("t") == "mission" and payload.get("id") == m.id:
        return "mission_token"
    raise FlowError(409, "worker_qr_mismatch", "this QR belongs to another worker / mission")


def _store_photo(mission_id: str, photo: bytes) -> tuple[str, Any]:
    """Save under DELIVERIES_DIR/<mission_id>_<ts>.jpg. Returns (path, PIL image or None if unreadable)."""
    folder = Path(get_settings().deliveries_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{mission_id}_{utcnow():%Y%m%dT%H%M%S%f}.jpg"
    img = None
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(photo))
        img.load()
        img.convert("RGB").save(path, "JPEG", quality=85)
    except Exception:  # noqa: BLE001 - unreadable image: keep the raw bytes for the human reviewer
        img = None
        path.write_bytes(photo)
    return str(path), img


def coherence(est_kg: dict[str, float], weights: dict[str, float], counts: dict[str, int] | None,
              cfg: dict[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    """Pure rule (thresholds in config_demo.yaml `delivery:`). Returns (coherent, reasons, details).
    Photo counts (decision #67): a photo rarely shows every item, so FEWER items than the weight is normal; only a
    photo showing MORE than the scale says flags review (collab.photo_overcount_only, default true). Classes the model
    is bad at (collab.vision_low_confidence: cardboard) are never compared (weight only)."""
    dc = cfg.get("delivery", {})
    cc = cfg.get("collab", {})
    overcount_only = cc.get("photo_overcount_only", True)
    low = set(cc.get("vision_low_confidence", []))
    reasons: list[str] = []
    est_total, real_total = sum(est_kg.values()), sum(weights.values())
    details: dict[str, Any] = {"est_kg_total": round(est_total, 3), "real_kg_total": round(real_total, 3)}
    if est_total > 0:
        ratio = real_total / est_total
        details["kg_ratio"] = round(ratio, 3)
        if ratio < dc.get("min_ratio", 0.5):
            reasons.append("kg_below_estimate")
        elif ratio > dc.get("max_ratio", 2.0):
            reasons.append("kg_above_estimate")
    if counts is not None:
        mats = cfg["materials"]
        per: dict[str, Any] = {}
        for mat in sorted(set(weights) | set(counts)):
            if mat not in mats or mat in low:
                continue
            photo_kg = counts.get(mat, 0) * mats[mat]["kg_per_item"]
            weighed = weights.get(mat, 0.0)
            tol = max(dc.get("photo_tolerance_ratio", 0.5) * weighed, dc.get("photo_tolerance_min_kg", 1.0))
            per[mat] = {"photo_kg": round(photo_kg, 3), "weighed_kg": weighed, "tolerance_kg": round(tol, 3)}
            diff = photo_kg - weighed if overcount_only else abs(photo_kg - weighed)
            if diff > tol:
                reasons.append(f"photo_mismatch_{mat}")
        details["photo_vs_weights"] = per
        details["photo_rule"] = "overcount_only" if overcount_only else "both_ways"
    return not reasons, reasons, details


def verify_delivery(db: Session, m: Mission, partner_id: str, weights: dict[str, Any], photo: bytes | None,
                    worker_qr: str | None, cfg: dict[str, Any], effects, actor: str | None = None,
                    notify: bool = True, vision: dict[str, Any] | None = None) -> dict[str, Any]:
    """notify=False: no automatic confirmation call (the demo queues it in its own step).
    vision: photos already stored and counted by the caller (collaborator end of mission, several photos):
    {"counts": {...} | None, "photo_path": str | None, "status": "ok" | "unavailable"}."""
    if m.status not in ("accepted", "in_progress"):
        raise FlowError(409, f"cannot_deliver_{m.status}")
    partner = db.get(Partner, partner_id) if partner_id else None
    if partner is None:
        raise FlowError(404, "partner_not_found")
    if not isinstance(weights, dict) or not weights:
        raise FlowError(422, "weights_required", 'weights = JSON {"pet": 7.1, "can": 1.9}')
    real: dict[str, float] = {}
    for mat, kg in weights.items():
        if mat not in cfg["materials"]:
            raise FlowError(422, "unknown_material", str(mat))
        try:
            kg = float(kg)
            fraud.check_deposit_kg(kg, cfg)
        except (TypeError, ValueError) as e:
            raise FlowError(422, "kg_rejected", f"{mat}: {e}")
        real[mat] = round(kg, 3)
    worker = db.get(Worker, m.worker_id) if m.worker_id else None
    qr_kind = check_worker_qr(m, worker, worker_qr)

    photo_path, counts = None, None
    if vision is not None:
        photo_path, counts = vision.get("photo_path"), vision.get("counts")
    elif photo:
        photo_path, img = _store_photo(m.id, photo)
        if img is not None:
            from ..routers.vision import count_items

            counts = count_items(img)
    vision_status = "ok" if counts is not None else "unavailable"
    coherent, reasons, details = coherence(m.est_kg or {}, real, counts, cfg)
    status = "delivered_verified" if coherent else "needs_review"

    if m.to_partner_id != partner.id:
        audit.log(db, actor or partner.id, "delivery_partner_changed", "mission", m.id,
                  {"planned": m.to_partner_id, "actual": partner.id})
        m.to_partner_id = partner.id
    now = utcnow()
    prior = db.query(Weighing).filter(Weighing.mission_id == m.id).all()
    if prior:  # the partner's scale is authoritative: earlier worker weighings are replaced (kept in the audit log)
        audit.log(db, actor or partner.id, "weighings_replaced", "mission", m.id,
                  {"previous": [{"material": w.material, "kg": w.kg, "weighed_by": w.weighed_by} for w in prior]})
        for w in prior:
            db.delete(w)
    for mat, kg in real.items():
        db.add(Weighing(mission_id=m.id, material=mat, kg=kg, weighed_by="partner", created_at=now))
    out = settle(db, m, real, status, cfg, effects, actor=actor or partner.id)
    v = DeliveryVerification(mission_id=m.id, partner_id=partner.id, status=status, photo_path=photo_path,
                             weights=real, photo_counts=counts, vision_status=vision_status, coherent=coherent,
                             reasons=reasons)
    db.add(v)
    db.flush()
    audit.log(db, actor or partner.id, "delivery_verified", "mission", m.id,
              {"verification_id": v.id, "status": status, "coherent": coherent, "reasons": reasons,
               "vision_status": vision_status, "photo_counts": counts, "weights": real, "worker_qr": qr_kind,
               "details": details})
    share = out["quote"]["worker_share"]
    if notify and effects is not None:  # n8n 'delivery_verified', else direct Pipecat call (after commit, never raises)
        effects.call(calls.delivery_confirmation, m.id, m.worker_id, share, status)
    return {"mission": mission_public(db, m, cfg),
            "verification": {"verification_id": v.id, "status": status, "coherent": coherent, "reasons": reasons,
                             "vision_status": vision_status, "photo_counts": counts, "weights": real,
                             "partner_id": partner.id, "photo_stored": photo_path is not None,
                             "worker_qr": qr_kind, "details": details},
            "quote": out["quote"], "payment": out["payment"],
            "amount_to_pay": share, "amount_to_pay_words": money_words(share),
            "payout_mode": get_settings().payout_mode, "bags_credited": len(out["bags_credited"])}


# ---------- Rafiq confirmation call ----------

def _item_quantity(kg: float, kg_per_item: float) -> int:
    return int((d(kg) / d(kg_per_item)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if kg_per_item else 0


def delivery_summary(db: Session, m: Mission, cfg: dict[str, Any]) -> dict[str, Any]:
    """Everything Rafiq says after a delivery, already computed (Rafiq never adds, multiplies or rounds).
    sum(lines.subtotal) + sum(extras.amount) == total exactly."""
    pq = current_quote(db, m)
    if pq is None:
        raise FlowError(404, "no_quote")
    mats = cfg["materials"]
    lines: list[dict[str, Any]] = []
    extras: dict[str, list[float]] = {}
    for ln in pq.breakdown:
        if ln["explanation_key"] == "base_material":
            mat, kg = ln["detail"]["material"], float(ln["detail"]["kg"])
            mc = mats.get(mat, {})
            unit = mc.get("unit", "kg")
            if unit == "item" and mc.get("kg_per_item"):
                qty: float = _item_quantity(kg, mc["kg_per_item"])
                unit_price = float(money(d(mc["base_price"]) * d(mc["kg_per_item"])))
            else:
                unit, qty, unit_price = "kg", kg, float(mc.get("base_price", ln["detail"].get("price_per_kg", 0)))
            sub = float(ln["amount"])
            lines.append({"material": mat, "quantity": qty, "unit": unit, "kg": kg, "unit_price": unit_price,
                          "unit_price_words": money_words(unit_price), "subtotal": sub,
                          "subtotal_words": money_words(sub)})
        else:
            extras.setdefault(ln["explanation_key"], []).append(ln["amount"])
    extra_rows = [{"key": k, "amount": msum(v), "amount_words": money_words(msum(v))} for k, v in extras.items()]
    v = latest_verification(db, m.id)
    st = payment_state(db, m.id)
    earn = worker_earnings(db, m.worker_id, cfg) if m.worker_id else {}
    return {
        "mission_id": m.id, "status": m.status, "price_kind": pq.kind,
        "verification_status": v.status if v else None,
        "lines": lines, "extras": extra_rows,
        "total": pq.total, "total_words": money_words(pq.total),
        "worker_share": pq.worker_share, "worker_share_words": money_words(pq.worker_share),
        "due": st["due"], "due_words": money_words(st["due"]),
        "paid": st["paid"], "paid_amount": st["paid_amount"], "paid_words": money_words(st["paid_amount"]),
        "method": st["method"], "paid_by": st["paid_by"],
        "protection_saved": pq.social, "protection_saved_words": money_words(pq.social),
        "equipment_saved": pq.equipment, "equipment_saved_words": money_words(pq.equipment),
        "month_total_earned": earn.get("earned_this_month"),
        "month_total_earned_words": money_words(earn.get("earned_this_month")),
    }

