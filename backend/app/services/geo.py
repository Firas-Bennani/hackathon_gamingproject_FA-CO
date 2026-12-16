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


def _alias_key(area: str, cfg: dict[str, Any]) -> str | None:
    """Match on label ("Bab Souika") or on an alias ("bab benet", "الحلفاوين"); spaces / dashes ignored."""
    def squash(s: str) -> str:
        return " ".join(s.strip().lower().replace("-", " ").replace("_", " ").split())

    want = squash(area)
    for k, v in cfg.get("areas", {}).items():
        if squash(v.get("label", "")) == want or want in (squash(a) for a in v.get("aliases") or []):
            return k
    return None


def area_coords(area: str | None, cfg: dict[str, Any]) -> tuple[float, float] | None:
    if not area:
        return None
    key = area.strip().lower().replace(" ", "-").replace("_", "-")
    areas = cfg.get("areas", {})
    if key in areas:
        return areas[key]["lat"], areas[key]["lon"]
    k = _alias_key(area, cfg)  # match on label too ("Bab Souika") and aliases
    return (areas[k]["lat"], areas[k]["lon"]) if k else None


def nearest_area(lat: float, lon: float, cfg: dict[str, Any]) -> str | None:
    """Closest configured area centre to a point (used when only coordinates are known)."""
    areas = cfg.get("areas", {})
    if not areas:
        return None
    return min(areas, key=lambda k: haversine_m(lat, lon, areas[k]["lat"], areas[k]["lon"]))


def normalise_area(area: str | None, cfg: dict[str, Any]) -> str:
    if not area:
        return cfg.get("default_area", "bab-souika")
    key = area.strip().lower().replace(" ", "-").replace("_", "-")
    if key in cfg.get("areas", {}):
        return key
    return _alias_key(area, cfg) or key
