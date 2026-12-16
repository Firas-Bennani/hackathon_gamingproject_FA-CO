"""Worker ledger (daily payment, Part D): what was paid today / this month, what is still due, funds saved.

DB timestamps are naive UTC; "today" / "this month" are LOCAL (Tunis) days from clock.local_now(cfg), converted to
UTC bounds with dispatch.utc_offset_hours. Every money value also comes as {dinars, millimes} for Rafiq.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import FundLedger, Mission, Payment, Worker
from .clock import local_now
from .money import money_words, msum

PAID_STATUSES = ("paid", "simulated")  # 'simulated' = legacy rows created before daily payment (treated as paid)


def _offset(cfg: dict[str, Any]) -> timedelta:
    return timedelta(hours=cfg.get("dispatch", {}).get("utc_offset_hours", 1))


def local_today(cfg: dict[str, Any]) -> date:
    return local_now(cfg).date()


def local_day_bounds_utc(day: date | None, cfg: dict[str, Any]) -> tuple[datetime, datetime]:
    """[start, end) in naive UTC of a local calendar day (default: local today)."""
    day = day or local_today(cfg)
    start = datetime.combine(day, datetime.min.time()) - _offset(cfg)
    return start, start + timedelta(days=1)


def local_range_bounds_utc(first: date, last_excl: date, cfg: dict[str, Any]) -> tuple[datetime, datetime]:
    off = _offset(cfg)
    return (datetime.combine(first, datetime.min.time()) - off, datetime.combine(last_excl, datetime.min.time()) - off)


def local_month_bounds_utc(cfg: dict[str, Any]) -> tuple[datetime, datetime]:
    today = local_today(cfg)
    first = today.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    return local_range_bounds_utc(first, nxt, cfg)


def to_local_date(dt: datetime | None, cfg: dict[str, Any]) -> date | None:
    return (dt + _offset(cfg)).date() if dt else None


def _in(dt: datetime | None, bounds: tuple[datetime, datetime]) -> bool:
    return dt is not None and bounds[0] <= dt < bounds[1]


def worker_earnings(db: Session, worker_id: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """{worker_id, date, month, paid_today, paid_this_month, due_unpaid, earned_this_month (paid + due, by the
    date the share became due), protection_saved_this_month, equipment_saved_this_month, protection_saved_total,
    equipment_saved_total, missions_today, missions_this_month, due_missions[], payout_mode, + <money>_words}."""
    from ..config import get_settings
    from .mission_ops import DONE_STATUSES

    w = db.get(Worker, worker_id)
    today = local_day_bounds_utc(None, cfg)
    month = local_month_bounds_utc(cfg)
    pays = db.scalars(select(Payment).where(Payment.worker_id == worker_id)).all()
    paid = [p for p in pays if p.status in PAID_STATUSES]
    due = [p for p in pays if p.status == "due"]
    funds = db.scalars(select(FundLedger).where(FundLedger.worker_id == worker_id)).all()
    done = db.scalars(select(Mission).where(Mission.worker_id == worker_id, Mission.status.in_(DONE_STATUSES))).all()
    due_by_mission: dict[str, list[float]] = {}
    for p in due:
        due_by_mission.setdefault(p.mission_id, []).append(p.amount)
    out: dict[str, Any] = {
        "worker_id": worker_id,
        "display_name": w.display_name if w else None,
        "date": local_today(cfg).isoformat(),
        "month": local_today(cfg).strftime("%Y-%m"),
        "paid_today": msum(p.amount for p in paid if _in(p.paid_at or p.created_at, today)),
        "paid_this_month": msum(p.amount for p in paid if _in(p.paid_at or p.created_at, month)),
        "due_unpaid": msum(p.amount for p in due),
        # 'disputed' = cash the collaborator claimed but the worker did not get: replaced by a new due row (#67)
        "earned_this_month": msum(p.amount for p in pays if p.status != "disputed" and _in(p.created_at, month)),
        "protection_saved_this_month": msum(f.amount for f in funds if f.fund == "social" and _in(f.created_at, month)),
        "equipment_saved_this_month": msum(f.amount for f in funds if f.fund == "equipment"
                                           and _in(f.created_at, month)),
        "protection_saved_total": msum(f.amount for f in funds if f.fund == "social"),
        "equipment_saved_total": msum(f.amount for f in funds if f.fund == "equipment"),
        "missions_today": sum(1 for m in done if _in(m.completed_at, today)),
        "missions_this_month": sum(1 for m in done if _in(m.completed_at, month)),
        "due_missions": [{"mission_id": mid, "amount": msum(a), "amount_words": money_words(msum(a))}
                         for mid, a in sorted(due_by_mission.items())],
        "payout_mode": get_settings().payout_mode,
    }
    for k in ("paid_today", "paid_this_month", "due_unpaid", "earned_this_month", "protection_saved_this_month",
              "equipment_saved_this_month", "protection_saved_total", "equipment_saved_total"):
        out[f"{k}_words"] = money_words(out[k])
    return out
