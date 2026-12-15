"""Nearest shade / rest / water points (spec §9.5)."""
from __future__ import annotations

import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ShadeZone
from .geo import haversine_m


def rank_zones(zones: list[dict[str, Any]], lat: float, lon: float, cfg: dict[str, Any], top_n: int | None = None) -> list[dict[str, Any]]:
    speed = cfg["shade"]["walking_m_per_min"]
    top_n = top_n or cfg["shade"]["top_n"]
    out = []
    for z in zones:
        dist = haversine_m(lat, lon, z["lat"], z["lon"])
        out.append({**z, "distance_m": round(dist), "minutes": max(1, math.ceil(dist / speed))})
    out.sort(key=lambda z: z["distance_m"])
    return out[:top_n]


def nearest(db: Session, lat: float, lon: float, cfg: dict[str, Any], top_n: int | None = None,
            kind: str | None = None) -> list[dict[str, Any]]:
    zones = [
        {"id": z.id, "name": z.name, "name_ar": z.name_ar, "kind": z.kind, "lat": z.lat, "lon": z.lon,
         "open_hours": z.open_hours, "verified": z.verified}
        for z in db.scalars(select(ShadeZone)) if kind is None or z.kind == kind
    ]
    return rank_zones(zones, lat, lon, cfg, top_n)
