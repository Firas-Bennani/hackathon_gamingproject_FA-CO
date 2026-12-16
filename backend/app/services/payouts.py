"""Daily payment (Part D). ReMedina never holds worker money:
- at verification the worker share is DUE (Payment.status 'due');
- the partner (cash/wallet at delivery) or the micro-point (end of day, from its cash float) pays it and the
  backend only RECORDS it (Payment.status 'paid', paid_by, payer_id, paid_at);
- protection 5% + equipment 3% + platform 12% are invoiced weekly to the partner (sums of stored quotes).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Mission, Partner, Payment, Worker, utcnow
from . import audit
from .earnings import PAID_STATUSES, local_day_bounds_utc, local_range_bounds_utc, local_today, to_local_date
from .mission_ops import DONE_STATUSES, FlowError, current_quote
from .money import money_words, msum
from .split import money


class PayoutError(FlowError):
    def __init__(self, status: int, code: str, message: str = "", **extra: Any):
        super().__init__(status, code, message)
        self.extra = extra


def payment_state(db: Session, mission_id: str) -> dict[str, Any]:
    pays = db.scalars(select(Payment).where(Payment.mission_id == mission_id).order_by(Payment.created_at)).all()
    paid = [p for p in pays if p.status in PAID_STATUSES]
    due = [p for p in pays if p.status == "due"]
    last = max(paid, key=lambda p: p.paid_at or p.created_at) if paid else None
    return {"due": msum(p.amount for p in due), "paid_amount": msum(p.amount for p in paid),
            "paid": bool(paid) and not due, "method": last.method if last else None,
            "paid_by": last.paid_by if last else None,
            "paid_at": (last.paid_at or last.created_at).isoformat() if last else None, "has_payments": bool(pays)}


def record_payout(db: Session, m: Mission, method: str, paid_by: str, amount: float, payer_id: str | None,
                  effects=None, actor: str | None = None) -> dict[str, Any]:
    """Record that the partner / micro-point paid the worker share of a delivered mission. Exact amount only."""
    if method not in ("cash", "wallet"):
        raise PayoutError(422, "bad_method")
    if paid_by not in ("partner", "micropoint"):
        raise PayoutError(422, "bad_paid_by")
    if m.status not in DONE_STATUSES:
        raise PayoutError(409, "not_delivered", f"mission is {m.status}: verify the delivery first")
    pays = db.scalars(select(Payment).where(Payment.mission_id == m.id)).all()
    due = [p for p in pays if p.status == "due"]
    if not due:
        if any(p.status in PAID_STATUSES for p in pays):
            raise PayoutError(409, "already_paid")
        raise PayoutError(409, "nothing_due")
    expected = msum(p.amount for p in due)
    if money(amount) != money(expected):
        raise PayoutError(409, "amount_mismatch", f"the amount due is {expected:.3f} TND", expected=expected,
                          expected_words=money_words(expected))
    now = utcnow()
    for p in due:
        p.status, p.method, p.paid_by, p.payer_id, p.paid_at = "paid", method, paid_by, payer_id, now
    payload = {"mission_id": m.id, "worker_id": m.worker_id, "amount": expected, "method": method,
               "paid_by": paid_by, "payer_id": payer_id, "payment_ids": [p.id for p in due]}
    audit.log(db, actor or payer_id or paid_by, "payout_recorded", "mission", m.id, payload)
    if effects is not None:
        effects.n8n("payout_recorded", payload)
    return {"ok": True, **payload, "amount_words": money_words(expected), "paid_at": now.isoformat()}


# ---------- micro-points: end-of-day payouts ----------

def get_micropoint(db: Session, partner_id: str) -> Partner:
    p = db.get(Partner, partner_id)
    if not p or p.type != "micro-point":
        raise PayoutError(404, "micropoint_not_found")
    return p


def _done_missions_to(db: Session, partner_id: str, bounds) -> list[Mission]:
    return [m for m in db.scalars(select(Mission).where(Mission.to_partner_id == partner_id,
                                                        Mission.status.in_(DONE_STATUSES))
                                  .order_by(Mission.completed_at, Mission.id))
            if m.completed_at and bounds[0] <= m.completed_at < bounds[1]]


def micropoint_daily(db: Session, p: Partner, day: date | None, cfg: dict[str, Any]) -> dict[str, Any]:
    day = day or local_today(cfg)
    workers: dict[str, dict[str, Any]] = {}
    for m in _done_missions_to(db, p.id, local_day_bounds_utc(day, cfg)):
        st = payment_state(db, m.id)
        w = workers.setdefault(m.worker_id, {"worker_id": m.worker_id, "missions": []})
        w["missions"].append({"mission_id": m.id, "status": m.status, "due": st["due"], "paid": st["paid_amount"],
                              "due_words": money_words(st["due"])})
    rows = []
    for wid, w in workers.items():
        wk = db.get(Worker, wid) if wid else None
        due, paid = msum(x["due"] for x in w["missions"]), msum(x["paid"] for x in w["missions"])
        rows.append({**w, "display_name": wk.display_name if wk else None, "due": due, "paid": paid,
                     "due_words": money_words(due), "paid_words": money_words(paid)})
    tdue, tpaid = msum(r["due"] for r in rows), msum(r["paid"] for r in rows)
    return {"micropoint_id": p.id, "name": p.name, "operator_worker_id": p.operator_worker_id,
            "date": day.isoformat(), "workers": rows,
            "totals": {"due": tdue, "paid": tpaid, "missions": sum(len(r["missions"]) for r in rows),
                       "due_words": money_words(tdue), "paid_words": money_words(tpaid)}}


def micropoint_pay_worker(db: Session, p: Partner, worker_id: str, day: date | None, cfg: dict[str, Any],
                          effects=None) -> dict[str, Any]:
    day = day or local_today(cfg)
    paid = []
    for m in _done_missions_to(db, p.id, local_day_bounds_utc(day, cfg)):
        if m.worker_id != worker_id:
            continue
        st = payment_state(db, m.id)
        if st["due"] > 0:
            paid.append(record_payout(db, m, "cash", "micropoint", st["due"], p.operator_worker_id or p.id, effects))
    if not paid:
        raise PayoutError(409, "nothing_due")
    total = msum(x["amount"] for x in paid)
    return {"ok": True, "micropoint_id": p.id, "worker_id": worker_id, "date": day.isoformat(),
            "paid_missions": [{"mission_id": x["mission_id"], "amount": x["amount"]} for x in paid],
            "total_paid": total, "total_paid_words": money_words(total)}


# ---------- weekly partner invoice ----------

def parse_week(week: str | None, cfg: dict[str, Any]) -> date:
    """'2026-W51' -> Monday of that ISO week (default: current local week)."""
    if not week:
        y, w, _ = local_today(cfg).isocalendar()
        return date.fromisocalendar(y, w, 1)
    try:
        y, w = week.upper().split("-W")
        return date.fromisocalendar(int(y), int(w), 1)
    except (ValueError, TypeError):
        raise PayoutError(422, "bad_week", "expected YYYY-Www, e.g. 2026-W51")


def partner_invoice(db: Session, p: Partner, week: str | None, cfg: dict[str, Any]) -> dict[str, Any]:
    from ..routers.collab import pseudonym

    monday = parse_week(week, cfg)
    y, w, _ = monday.isocalendar()
    lines = []
    for m in _done_missions_to(db, p.id, local_range_bounds_utc(monday, monday + timedelta(days=7), cfg)):
        pq = current_quote(db, m)
        if not pq:
            continue
        lines.append({"mission_id": m.id, "date": to_local_date(m.completed_at, cfg).isoformat(), "status": m.status,
                      "collector": pseudonym(m.worker_id), "total": pq.total, "worker_share": pq.worker_share,
                      "protection": pq.social, "equipment": pq.equipment, "platform": pq.platform,
                      "worker_paid": payment_state(db, m.id)["paid"]})
    totals = {k: msum(ln[k] for ln in lines) for k in ("total", "worker_share", "protection", "equipment", "platform")}
    totals["invoiced"] = msum([totals["protection"], totals["equipment"], totals["platform"]])
    return {"partner_id": p.id, "partner_name": p.name, "week": f"{y}-W{w:02d}", "from": monday.isoformat(),
            "to": (monday + timedelta(days=6)).isoformat(), "lines": lines, "totals": totals,
            "note": "worker_share is paid directly to the worker (cash/wallet, daily); this invoice covers "
                    "protection 5% + equipment 3% + platform 12% only", "currency": "TND", "data_status": "DEMO"}


def overdue_payouts(db: Session, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    hours = cfg.get("delivery", {}).get("payout_overdue_hours", 24)
    limit = utcnow() - timedelta(hours=hours)
    out = []
    for m in db.scalars(select(Mission).where(Mission.status.in_(DONE_STATUSES)).order_by(Mission.completed_at)):
        if not m.completed_at or m.completed_at >= limit:
            continue
        st = payment_state(db, m.id)
        if st["due"] > 0:
            out.append({"mission_id": m.id, "worker_id": m.worker_id, "to_partner_id": m.to_partner_id,
                        "status": m.status, "verified_at": m.completed_at.isoformat(), "due": st["due"],
                        "hours_since_verification": round((utcnow() - m.completed_at).total_seconds() / 3600, 1)})
    return out
