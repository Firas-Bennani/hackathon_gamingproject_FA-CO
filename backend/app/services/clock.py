"""Time helpers. DB stores naive UTC for created_at; mission schedules are naive *local* (Tunis) time."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any

_override: datetime | None = None  # tests/demo can freeze local time


def set_local_now(dt: datetime | None) -> None:
    global _override
    _override = dt


def local_now(cfg: dict[str, Any]) -> datetime:
    if _override is not None:
        return _override
    off = cfg.get("dispatch", {}).get("utc_offset_hours", 1)
    return (datetime.now(timezone.utc) + timedelta(hours=off)).replace(tzinfo=None)


def parse_hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end
