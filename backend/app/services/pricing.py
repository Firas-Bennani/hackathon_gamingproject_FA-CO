"""Deterministic, explainable mission pricing (spec §9.1). No I/O: pure function of inputs + config."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from .split import apply_split, d, money


def compute_quote(
    kg: dict[str, float],
    route_km: float,
    stops: int,
    medina_flag: bool,
    quality_ok: bool,
    heat_level: str,
    cfg: dict[str, Any],
    min_total: float | Decimal | None = None,
) -> dict[str, Any]:
    """Return {lines, subtotal, bonus, total, worker_share, social, equipment, platform, floor, floor_applied}.

    min_total: the estimate the worker accepted (decision #47): the final price is never below it; if the real
    weighing gives less, an `estimate_guarantee` line tops it up (paid by the platform's risk, not the worker).

    Every line has {label, amount, explanation_key, detail} so Rafiq can explain it in Darija.
    """
    mats = cfg["materials"]
    fees_cfg = cfg["mission_fees"]
    bon = cfg["bonuses"]
    split = cfg["split"]
    lines: list[dict[str, Any]] = []

    material_value = Decimal("0")
    for m, q in sorted(kg.items()):
        if m not in mats:
            raise ValueError(f"unknown material {m}")
        if q < 0:
            raise ValueError("kg must be >= 0")
        amount = money(d(q) * d(mats[m]["base_price"]))
        material_value += amount
        lines.append({
            "label": f"{m} {q} kg x {mats[m]['base_price']} TND/kg",
            "amount": amount, "explanation_key": "base_material",
            "detail": {"material": m, "kg": q, "price_per_kg": mats[m]["base_price"]},
        })

    km_extra = max(Decimal("0"), d(route_km) - 1)
    distance_fee = money(d(fees_cfg["per_km_after_first"]) * km_extra)
    if distance_fee:
        lines.append({"label": f"distance {money(km_extra)} km after the first km", "amount": distance_fee,
                      "explanation_key": "distance", "detail": {"route_km": route_km}})
    medina_fee = money(d(fees_cfg["medina_difficulty_flat"])) if medina_flag else Decimal("0")
    if medina_fee:
        lines.append({"label": "medina stairs / narrow streets", "amount": medina_fee,
                      "explanation_key": "medina_stairs", "detail": {}})
    extra_stops = max(0, int(stops) - 1)
    stops_fee = money(d(fees_cfg["per_extra_stop"]) * extra_stops)
    if stops_fee:
        lines.append({"label": f"{extra_stops} extra stops", "amount": stops_fee,
                      "explanation_key": "extra_stops", "detail": {"stops": stops}})

    subtotal = money(material_value + distance_fee + medina_fee + stops_fee)
    quality_bonus = money(subtotal * d(bon["quality_pct"])) if quality_ok else Decimal("0")
    heat_bonus = money(subtotal * d(bon["heat_warm_pct"])) if heat_level == "warm" else Decimal("0")
    if quality_bonus:
        lines.append({"label": f"quality bonus {bon['quality_pct']*100:.0f}%", "amount": quality_bonus,
                      "explanation_key": "quality_bonus", "detail": {}})
    if heat_bonus:
        lines.append({"label": f"warm-weather bonus {bon['heat_warm_pct']*100:.0f}%", "amount": heat_bonus,
                      "explanation_key": "heat_bonus", "detail": {}})
    bonus = quality_bonus + heat_bonus
    total = money(subtotal + bonus)

    worker_share = money(total * d(split["worker"]))
    floor = money(sum((d(q) * d(mats[m]["middleman_price"]) for m, q in kg.items()), Decimal("0")))
    floor_applied = False
    if worker_share < floor:
        floor_applied = True
        new_total = money(floor / d(split["worker"]))
        lines.append({"label": "minimum guarantee (never less than middleman price)",
                      "amount": money(new_total - total), "explanation_key": "minimum_guarantee",
                      "detail": {"floor_worker_share": floor}})
        total = new_total

    if min_total is not None and total < money(d(min_total)):
        top_up = money(d(min_total) - total)
        lines.append({"label": "accepted estimate guaranteed (never less than the price accepted)",
                      "amount": top_up, "explanation_key": "estimate_guarantee",
                      "detail": {"accepted_total": money(d(min_total))}})
        total = money(d(min_total))

    parts = apply_split(total, split)
    if floor_applied:
        # guarantee: worker gets at least the floor even after millime rounding
        if parts["worker"] < floor:
            parts["platform"] -= floor - parts["worker"]
            parts["worker"] = floor
    return {
        "lines": lines,
        "material_value": material_value,
        "subtotal": subtotal,
        "bonus": bonus,
        "total": total,
        "worker_share": parts["worker"],
        "social": parts["social"],
        "equipment": parts["equipment"],
        "platform": parts["platform"],
        "floor": floor,
        "floor_applied": floor_applied,
    }


def jsonable_quote(q: dict[str, Any]) -> dict[str, Any]:
    """Decimals -> floats (millime precision) for JSON storage/response."""
    def conv(v):
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v
    return conv(q)
