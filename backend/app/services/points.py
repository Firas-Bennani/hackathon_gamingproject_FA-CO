"""Citizen points (spec §9.2). Pure computations; DB crediting lives in services/game_flow.py."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any


def bag_points(correct_count: int, handover_type: str, quality_ok: bool, cfg: dict[str, Any]) -> int:
    p = cfg["points"]
    base = correct_count * p["per_object_correct_sort"]
    mult = p["handover_pickup_multiplier"] if handover_type == "pickup" else p["handover_micropoint_multiplier"]
    value = base * mult
    if quality_ok:
        value *= 1 + p["quality_bonus_pct"]
    return int(math.floor(value + 1e-9))


def apply_daily_cap(requested: int, already_credited_today: int, cfg: dict[str, Any]) -> int:
    cap = cfg["points"]["daily_cap_per_household"]
    return max(0, min(requested, cap - already_credited_today))


def next_streak(last_sort_date: date | None, streak_days: int, today: date) -> int:
    if last_sort_date == today:
        return max(streak_days, 1)
    if last_sort_date == today - timedelta(days=1):
        return streak_days + 1
    return 1


def streak_bonus(old_streak: int, new_streak: int, cfg: dict[str, Any]) -> int:
    """+50 each time the streak reaches a multiple of 7 days."""
    if new_streak != old_streak and new_streak > 0 and new_streak % 7 == 0:
        return cfg["points"]["streak_7_days_bonus"]
    return 0


def citizen_level(points: int) -> int:
    """Simple display level for the game: 1 + every 200 points, max 10."""
    return min(10, 1 + points // 200)
