"""Haversine + area helpers."""
from __future__ import annotations

import math
from typing import Any


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def area_coords(area: str | None, cfg: dict[str, Any]) -> tuple[float, float] | None:
    if not area:
        return None
    key = area.strip().lower().replace(" ", "-").replace("_", "-")
    areas = cfg.get("areas", {})
    if key in areas:
        return areas[key]["lat"], areas[key]["lon"]
    for k, v in areas.items():  # match on label too ("Bab Souika")
        if v.get("label", "").lower() == area.strip().lower():
            return v["lat"], v["lon"]
    return None


def normalise_area(area: str | None, cfg: dict[str, Any]) -> str:
    if not area:
        return cfg.get("default_area", "bab-souika")
    key = area.strip().lower().replace(" ", "-").replace("_", "-")
    if key in cfg.get("areas", {}):
        return key
    for k, v in cfg.get("areas", {}).items():
        if v.get("label", "").lower() == area.strip().lower():
            return k
    return key
