"""Dispatch (spec §9.3): greedy clustering of waiting bags into collection missions, heat-aware schedule,
fair worker ordering (available today -> level -> fewest missions today; never by speed)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..logging_setup import redact_phone
from ..models import Bag, Mission, Neighbourhood, Partner, Worker
from .clock import local_now, overlaps, parse_hhmm
from .geo import haversine_m
from .heat import current_status

log = logging.getLogger("reloop.dispatch")


# ---------- pure helpers (unit-tested) ----------

def cluster_points(points: list[dict[str, Any]], radius_m: float, max_stops: int) -> list[list[dict[str, Any]]]:
    """Greedy: take the oldest unassigned point as seed, add every unassigned point within radius of the seed
    (closest first) until max_stops. Points need id, lat, lon."""
    remaining = list(points)
    clusters: list[list[dict[str, Any]]] = []
    while remaining:
        seed = remaining.pop(0)
        near = sorted(
            (p for p in remaining if haversine_m(seed["lat"], seed["lon"], p["lat"], p["lon"]) <= radius_m),
            key=lambda p: haversine_m(seed["lat"], seed["lon"], p["lat"], p["lon"]),
        )[: max_stops - 1]
        ids = {p["id"] for p in near}
        remaining = [p for p in remaining if p["id"] not in ids]
        clusters.append([seed, *near])
    return clusters


def route_km(points: list[dict[str, Any]]) -> float:
    """Nearest-neighbour path length through the stops, in km."""
    if len(points) < 2:
        return 0.0
    todo = list(points[1:])
    cur = points[0]
    dist = 0.0
    while todo:
        nxt = min(todo, key=lambda p: haversine_m(cur["lat"], cur["lon"], p["lat"], p["lon"]))
        dist += haversine_m(cur["lat"], cur["lon"], nxt["lat"], nxt["lon"])
        todo.remove(nxt)
        cur = nxt
    return round(dist / 1000, 3)


def allowed_windows(level: str, cfg: dict[str, Any]) -> list[tuple[str, str]]:
    if level == "extreme":
        return []
    wins = [tuple(w) for w in cfg["dispatch"]["windows"]]
    if level == "dangerous":
        p0, p1 = (parse_hhmm(x) for x in cfg["heat"]["paused_hours_when_dangerous"])
        day = datetime(2000, 1, 1)
        b0, b1 = datetime.combine(day, p0), datetime.combine(day, p1)
        wins = [w for w in wins if not overlaps(datetime.combine(day, parse_hhmm(w[0])),
                                                datetime.combine(day, parse_hhmm(w[1])), b0, b1)]
    return wins


def pick_window(level: str, now_local: datetime, cfg: dict[str, Any]) -> tuple[datetime, datetime] | None:
    wins = allowed_windows(level, cfg)
    for day_offset in (0, 1):
        day = (now_local + timedelta(days=day_offset)).date()
        for a, b in wins:
            start, end = datetime.combine(day, parse_hhmm(a)), datetime.combine(day, parse_hhmm(b))
            if end > now_local:
                return max(start, now_local.replace(second=0, microsecond=0)), end
    return None


def order_workers(workers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """available today first, then higher level, then fewest missions today. Never by speed."""
    return sorted(workers, key=lambda w: (not w["available_today"], -w["level"], w["missions_today"], w["id"]))


def estimate_kg(items: dict[str, int], cfg: dict[str, Any]) -> dict[str, float]:
    return {m: round(n * cfg["materials"][m]["kg_per_item"], 3) for m, n in items.items() if n}


def merge_kg(parts: list[dict[str, float]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for p in parts:
        for m, kg in p.items():
            out[m] = round(out.get(m, 0.0) + kg, 3)
    return out


# ---------- DB orchestration ----------

def _missions_today(db: Session, worker_id: str, now_local: datetime) -> int:
    day0 = datetime.combine(now_local.date(), datetime.min.time())
    return db.scalar(select(func.count()).select_from(Mission).where(
        Mission.worker_id == worker_id, Mission.scheduled_start >= day0,
        Mission.scheduled_start < day0 + timedelta(days=1))) or 0


def run_dispatch(db: Session, cfg: dict[str, Any], neighbourhood_id: str | None = None,
                 deliveries: list[dict[str, Any]] | None = None, fx=None) -> dict[str, Any]:
    """fx (ws.Effects, optional): receives the n8n 'mission_available_for_worker' events (Part F notify requests)."""
    from .mission_ops import save_quote

    now_local = local_now(cfg)
    q = select(Bag).where(Bag.status == "waiting", Bag.handover_type == "pickup").order_by(Bag.created_at, Bag.id)
    if neighbourhood_id:
        q = q.where(Bag.neighbourhood_id == neighbourhood_id)
    bags = db.scalars(q).all()
    by_nb: dict[str, list[Bag]] = {}
    for b in bags:
        by_nb.setdefault(b.neighbourhood_id, []).append(b)

    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for nb_id, nb_bags in by_nb.items():
        nb = db.get(Neighbourhood, nb_id)
        area = nb.area if nb else cfg["default_area"]
        heat = current_status(db, area, cfg)
        window = pick_window(heat["level"], now_local, cfg)
        if window is None:
            skipped.append({"neighbourhood_id": nb_id, "reason": f"heat_{heat['level']}_no_new_missions",
                            "bags": len(nb_bags)})
            continue
        pts = [{"id": b.id, "lat": b.pickup_lat, "lon": b.pickup_lon, "bag": b} for b in nb_bags
               if b.pickup_lat is not None]
        for cluster in cluster_points(pts, cfg["dispatch"]["cluster_radius_m"], cfg["dispatch"]["max_stops"]):
            cbags = [p["bag"] for p in cluster]
            kg = merge_kg([estimate_kg(b.items, cfg) for b in cbags])
            m = Mission(type="collection", status="offered", neighbourhood_id=nb_id, area=area,
                        bag_ids=[b.id for b in cbags], scheduled_start=window[0], scheduled_end=window[1],
                        est_kg=kg, route_km=route_km(cluster), stops=len(cbags),
                        medina_flag=any(b.medina_flag for b in cbags),
                        to_partner_id=_destination_for(db, kg, cluster[0]["lat"], cluster[0]["lon"]))
            db.add(m)
            db.flush()
            for b in cbags:
                b.status, b.mission_id = "assigned", m.id
            save_quote(db, m, "estimate", kg, quality_ok=False, heat_level=heat["level"], cfg=cfg, actor="dispatch")
            created.append({"mission": m, "area": area})

    # Fair assignment to collectors
    pool = [w for w in db.scalars(select(Worker).where(Worker.role == "collector", Worker.is_adult.is_(True)))]
    contacts: dict[str, dict[str, Any]] = {}
    for item in created:
        m, area = item["mission"], item["area"]
        cands = [{"id": w.id, "available_today": w.available_today, "level": w.level,
                  "missions_today": _missions_today(db, w.id, now_local), "w": w}
                 for w in pool if (w.last_known_area or area) == area]
        if not cands:
            continue
        w = order_workers(cands)[0]["w"]
        m.worker_id = w.id
        db.flush()
        c = contacts.setdefault(w.id, {"worker_id": w.id, "name": w.display_name, "language": w.language,
                                       "phone": redact_phone(w.phone), "has_smartphone": w.has_smartphone,
                                       "mission_ids": []})
        c["mission_ids"].append(m.id)

    delivery_out = [_create_delivery(db, d, cfg, now_local) for d in (deliveries or [])]
    # Part F: workers who asked "call me when a mission appears in <area>"
    from .nearby import notify_for_missions

    new_missions = [i["mission"] for i in created] + [
        m for m in (db.get(Mission, x["mission_id"]) for x in delivery_out if x and x.get("mission_id")) if m]
    notified = notify_for_missions(db, new_missions, cfg, fx) if new_missions else []
    return {
        "missions_created": [_mission_brief(i["mission"]) for i in created],
        "delivery_missions": [x for x in delivery_out if x],
        "skipped": skipped,
        "workers_to_contact": list(contacts.values()),
        "notify_requests_notified": notified,
    }


def _destination_for(db: Session, kg: dict[str, float], lat: float, lon: float) -> str | None:
    """Deterministic: nearest recycler/composter accepting the heaviest material of the mission."""
    if not kg:
        return None
    main = max(kg, key=kg.get)
    cands = [p for p in db.scalars(select(Partner)) if main in (p.materials_accepted or [])
             and p.type in ("recycler", "composter", "micro-point")]
    if not cands:
        return None
    # recyclers / composters first (a full collection round goes to the buyer); a micro-point only if none accepts it
    return min(cands, key=lambda p: (p.type == "micro-point", haversine_m(lat, lon, p.lat, p.lon))).id


def _mission_brief(m: Mission) -> dict[str, Any]:
    return {"mission_id": m.id, "neighbourhood_id": m.neighbourhood_id, "area": m.area, "stops": m.stops,
            "worker_id": m.worker_id, "window": _window_str(m), "est_kg": m.est_kg}


def _window_str(m: Mission) -> str | None:
    if not m.scheduled_start or not m.scheduled_end:
        return None
    return f"{m.scheduled_start:%H:%M}-{m.scheduled_end:%H:%M}"


def ask_recommendation(material: str, lat: float, lon: float) -> str | None:
    """Ask the existing n8n wf_agent_recommendation for a destination. None if unavailable."""
    s = get_settings()
    path = getattr(s, "n8n_recommendation_path", None) or "/webhook/recommendation"
    if not s.n8n_base_url:
        return None
    try:
        r = httpx.post(f"{s.n8n_base_url.rstrip('/')}{path}", json={"material": material, "lat": lat, "lon": lon},
                       headers={"X-ReLoop-Key": s.n8n_shared_secret}, timeout=s.n8n_tool_timeout_s)
        r.raise_for_status()
        return r.json().get("partner_id")
    except Exception:  # noqa: BLE001
        log.warning("recommendation agent unavailable; using nearest-partner fallback")
        return None


def _create_delivery(db: Session, d: dict[str, Any], cfg: dict[str, Any], now_local: datetime) -> dict[str, Any] | None:
    from .mission_ops import save_quote

    src = db.get(Partner, d.get("from_partner_id"))
    material = d.get("material")
    if not src or material not in cfg["materials"]:
        return None
    dest_id = d.get("to_partner_id") or ask_recommendation(material, src.lat, src.lon)
    dest = db.get(Partner, dest_id) if dest_id else None
    if dest is None:  # deterministic fallback: nearest partner accepting the material
        cands = [p for p in db.scalars(select(Partner)) if p.id != src.id and material in (p.materials_accepted or [])
                 and p.type in ("recycler", "composter")]
        if not cands:
            return None
        dest = min(cands, key=lambda p: haversine_m(src.lat, src.lon, p.lat, p.lon))
    heat = current_status(db, cfg["default_area"], cfg)
    window = pick_window(heat["level"], now_local, cfg)
    if window is None:
        return {"skipped": True, "reason": f"heat_{heat['level']}_no_new_missions"}
    km = round(haversine_m(src.lat, src.lon, dest.lat, dest.lon) / 1000, 3)
    kg = {material: float(d.get("kg", 0))}
    m = Mission(type="delivery", status="offered", area=cfg["default_area"], from_partner_id=src.id,
                to_partner_id=dest.id, scheduled_start=window[0], scheduled_end=window[1], est_kg=kg,
                route_km=km, stops=2, medina_flag=False)
    riders = [{"id": w.id, "available_today": w.available_today, "level": w.level,
               "missions_today": _missions_today(db, w.id, now_local), "w": w}
              for w in db.scalars(select(Worker).where(Worker.role == "rider", Worker.is_adult.is_(True)))]
    if riders:
        m.worker_id = order_workers(riders)[0]["w"].id
    db.add(m)
    db.flush()
    save_quote(db, m, "estimate", kg, quality_ok=False, heat_level=heat["level"], cfg=cfg, actor="dispatch")
    return _mission_brief(m) | {"from_partner_id": src.id, "to_partner_id": dest.id}
