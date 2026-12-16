"""Money helpers shared by routers and services (all arithmetic stays in the backend, never in Rafiq or JS)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable

from .split import d, money


def money_words(total: float | None) -> dict[str, int] | None:
    """17.021 -> {dinars: 17, millimes: 21}: Rafiq says the two integers, never adds or rounds them itself."""
    if total is None:
        return None
    millimes = int(round(float(total) * 1000))
    return {"dinars": millimes // 1000, "millimes": millimes % 1000}


def msum(values: Iterable[Any]) -> float:
    """Exact millime sum of stored amounts (Decimal), returned as a float rounded to 0.001."""
    return float(money(sum((d(v) for v in values), Decimal("0"))))


def with_words(out: dict[str, Any], *keys: str) -> dict[str, Any]:
    """Add `<key>_words` = {dinars, millimes} next to every money key."""
    for k in keys:
        out[f"{k}_words"] = money_words(out.get(k))
    return out
