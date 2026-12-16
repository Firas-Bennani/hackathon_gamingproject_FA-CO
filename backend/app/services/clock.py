"""Time helpers. DB stores naive UTC for created_at; mission schedules are naive *local* (Tunis) time.

Local time used by dispatch, heat rules and mission windows (decision #43):
    base  = set_local_now() override (tests) or the real Tunis time
    clock = runtime demo clock (set by the 'morning' demo step) or DEMO_CLOCK from .env ('07:30'); empty = none
    local_now = base date at the demo clock time (frozen), else base
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, time, timedelta, timezone
from typing import Any

log = logging.getLogger("reloop.clock")

_override: datetime | None = None  # tests can freeze the "real" local time
_demo_clock: time | None = None    # runtime demo clock (morning step); None = use DEMO_CLOCK from .env
_HHMM = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$")


def set_local_now(dt: datetime | None) -> None:
    global _override
    _override = dt


def parse_demo_clock(value: str | None) -> time | None:
    """'07:30' -> time(7, 30); '' / None -> None; invalid -> None (logged)."""
    if not value or not str(value).strip():
        return None
    m = _HHMM.match(str(value))
    if not m:
        log.warning(f"DEMO_CLOCK={value!r} is not HH:MM; ignored (real time is used)")
        return None
    return time(int(m.group(1)), int(m.group(2)))


def set_demo_clock(value: str | time | None) -> time | None:
    """Runtime demo clock (wins over DEMO_CLOCK in .env). None = back to .env / real time."""
    global _demo_clock
    _demo_clock = value if isinstance(value, time) or value is None else parse_demo_clock(value)
    return _demo_clock


def demo_clock() -> time | None:
    if _demo_clock is not None:
        return _demo_clock
    from ..config import get_settings

    return parse_demo_clock(get_settings().demo_clock)


def demo_clock_str() -> str | None:
    c = demo_clock()
    return c.strftime("%H:%M") if c else None


def real_local_now(cfg: dict[str, Any]) -> datetime:
    if _override is not None:
        return _override
    off = cfg.get("dispatch", {}).get("utc_offset_hours", 1)
    return (datetime.now(timezone.utc) + timedelta(hours=off)).replace(tzinfo=None)


def local_now(cfg: dict[str, Any]) -> datetime:
    base = real_local_now(cfg)
    c = demo_clock()
    return datetime.combine(base.date(), c) if c else base


def parse_hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end
