"""80/5/3/12 split (spec §1, §9.1). Pure functions, money as Decimal rounded to millimes."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

MILLIME = Decimal("0.001")


def d(x: Any) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


def money(x: Any) -> Decimal:
    """Round to 0.001 TND (millimes)."""
    return d(x).quantize(MILLIME, rounding=ROUND_HALF_UP)


def display_tnd(x: Any) -> str:
    """Display to 0.1 TND."""
    return f"{d(x).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)} TND"


def validate_split(split: dict) -> None:
    total = sum(d(v) for v in split.values())
    if total != Decimal("1"):
        raise ValueError(f"split must sum to 1.0, got {total}")


def apply_split(total: Any, split: dict) -> dict[str, Decimal]:
    """Split a total. Platform takes the rounding remainder so the four parts always sum to total."""
    validate_split(split)
    total = money(total)
    worker = money(total * d(split["worker"]))
    social = money(total * d(split["social_fund"]))
    equipment = money(total * d(split["equipment_fund"]))
    platform = total - worker - social - equipment
    return {"worker": worker, "social": social, "equipment": equipment, "platform": platform}
