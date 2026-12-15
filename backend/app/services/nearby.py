"""Part F: no mission in the worker's area -> the nearest areas that DO have work, and "call me when work appears".

Deterministic: distances (haversine), travel minutes, heat and time-window filters are computed here, never by the
LLM. Rafiq only reads what this returns (via GET /workers/{id}/missions/nearby or the find_missions_nearby tool).
"""
from __future__ import annotations

import math
from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog, Bag, Mission, NotifyRequest, Partner, Worker, utcnow
from . import audit
from .clock import local_now, overlaps, parse_hhmm
from .geo import area_coords, haversine_m, nearest_area, normalise_area
from .heat import current_status

NO_DISTANT_LEVELS = ("dangerous", "extreme")


def role_mission_type(w: Worker) -> str:
    return "delivery" if w.role == "rider" else "collection"


def area_label(area: str | None, cfg: dict[str, Any]) -> str | None:
    return (cfg.get("areas", {}).get(area or "") or {}).get("label", area)


def travel_minutes(distance_m: float, mode: str, cfg: dict[str, Any]) -> int:
    n = cfg["nearby"]
    if mode == "riding":
        return max(1, math.ceil(distance_m / 1000 / n["riding_km_per_h"] * 60))
    return max(1, math.ceil(distance_m / n["walking_m_per_min"]))


def declined_today(db: Session, worker_id: str, cfg: dict[str, Any]) -> set[str]:
    """Missions this worker declined today (local day per clock.local_now). Source: audit_log 'mission_declined'."""
    off = cfg.get("dispatch", {}).get("utc_offset_hours", 1)
    day0_utc = datetime.combine(local_now(cfg).date(), time.min) - timedelta(hours=off)  # audit times are naive UTC
    rows = db.scalars(select(AuditLog.entity_id).where(
        AuditLog.action == "mission_declined", AuditLog.actor == worker_id,
        AuditLog.created_at >= day0_utc, AuditLog.created_at < day0_utc + timedelta(days=1)))
    return {r for r in rows if r}


def in_paused_hours(m: Mission, cfg: dict[str, Any]) -> bool:
    if not m.scheduled_start or not m.scheduled_end:
        return False
    p0, p1 = (parse_hhmm(x) for x in cfg["heat"]["paused_hours_when_dangerous"])
    day = m.scheduled_start.date()
    return overlaps(m.scheduled_start, m.scheduled_end, datetime.combine(day, p0), datetime.combine(day, p1))


def mission_point(db: Session, m: Mission, cfg: dict[str, Any]) -> tuple[float, float] | None:
    """Where the worker has to go first: first pickup bag (collection) / source partner (delivery) / area centre."""
    if m.type == "delivery" and m.from_partner_id:
        p = db.get(Partner, m.from_partner_id)
        if p:
            return p.lat, p.lon
    for bid in m.bag_ids or []:
        b = db.get(Bag, bid)
        if b and b.pickup_lat is not None and b.pickup_lon is not None:
            return b.pickup_lat, b.pickup_lon
    return area_coords(m.area, cfg)


def resolve_origin(w: Worker, cfg: dict[str, Any], area: str | None = None, lat: float | None = None,
                   lon: float | None = None) -> tuple[float, float, str]:
    if lat is not None and lon is not None:
        return float(lat), float(lon), normalise_area(area, cfg) if area else (nearest_area(lat, lon, cfg) or "")
    a = normalise_area(area or w.last_known_area or cfg["default_area"], cfg)
    coords = area_coords(a, cfg)
    if coords is None:  # unknown place: fall back to the worker's own area, then the default area
        a = normalise_area(w.last_known_area or cfg["default_area"], cfg)
        coords = area_coords(a, cfg) or area_coords(cfg["default_area"], cfg)
    return coords[0], coords[1], a


def find_nearby(db: Session, w: Worker, cfg: dict[str, Any], area: str | None = None, lat: float | None = None,
                lon: float | None = None) -> dict[str, Any]:
    """Offered missions OUTSIDE the origin area for this worker's role, nearest first, filtered by radius, heat and
    reachable time window. Max cfg.nearby.max_suggestions. Does not commit (refresh_offer_quote may add a quote)."""
    from ..routers.rafiq_tools import money_words, price_terms  # one place for Rafiq money shaping
    from .mission_ops import refresh_offer_quote

    n = cfg["nearby"]
    olat, olon, oarea = resolve_origin(w, cfg, area, lat, lon)
    rider = w.role == "rider"
    mode = "riding" if rider else "walking"
    max_km = float(n["rider_max_km"] if rider else n["collector_max_km"])
    heat = current_status(db, oarea, cfg) if oarea else {"level": cfg["heat"]["offline_fallback"]["level"]}
    out: dict[str, Any] = {"worker_id": w.id,
                           "origin": {"lat": olat, "lon": olon, "area": oarea, "area_label": area_label(oarea, cfg)},
                           "heat_level": heat["level"], "max_km": max_km, "mode": mode, "suggestions": [],
                           "reason": None}
    if heat["level"] in NO_DISTANT_LEVELS:  # never send a worker further away in dangerous heat
        out["reason"] = "heat_no_distant_missions"
        return out

    declined = declined_today(db, w.id, cfg)
    q = select(Mission).where(Mission.status == "offered", Mission.type == role_mission_type(w),
                              (Mission.worker_id == w.id) | (Mission.worker_id.is_(None)))
    cands = [m for m in db.scalars(q.order_by(Mission.id)) if m.area != oarea and m.id not in declined]
    if not cands:
        out["reason"] = "no_open_missions"
        return out

    now = local_now(cfg)
    levels: dict[str, str] = {}
    ranked: list[tuple[float, Mission, int, str]] = []
    for m in cands:
        lvl = levels.get(m.area or "")
        if lvl is None:
            lvl = levels[m.area or ""] = current_status(db, m.area or cfg["default_area"], cfg)["level"]
        if lvl == "extreme" or (lvl == "dangerous" and in_paused_hours(m, cfg)):
            continue
        pt = mission_point(db, m, cfg)
        if pt is None:
            continue
        dist = haversine_m(olat, olon, pt[0], pt[1])
        if dist > max_km * 1000:
            continue
        minutes = travel_minutes(dist, mode, cfg)
        if m.scheduled_end and now + timedelta(minutes=minutes + n["mission_min_minutes"]) > m.scheduled_end:
            continue  # cannot arrive and still do the work before the window closes
        ranked.append((dist, m, minutes, lvl))
    ranked.sort(key=lambda x: (x[0], x[1].id))

    for dist, m, minutes, lvl in ranked[: int(n["max_suggestions"])]:
        pq = refresh_offer_quote(db, m, lvl, cfg)  # the price shown is the price accepted (warm bonus included)
        total = pq.total if pq else None
        out["suggestions"].append({
            "mission_id": m.id, "type": m.type, "area": m.area, "area_label": area_label(m.area, cfg),
            "distance_km": round(dist / 1000, 1), "minutes": minutes, "mode": mode,
            "homes": len(m.bag_ids or []), "est_kg_total": round(sum((m.est_kg or {}).values()), 1),
            "window": (f"{m.scheduled_start:%H:%M}-{m.scheduled_end:%H:%M}"
                       if m.scheduled_start and m.scheduled_end else None),
            "total_tnd": total, "total": money_words(total), **price_terms(pq)})
    if not out["suggestions"]:
        out["reason"] = "none_in_range"
    return out


# ---------- "call me when a mission appears" ----------

def parse_until(value: str | None, cfg: dict[str, Any]) -> datetime:
    """None -> end of today (local); 'HH:MM' -> today at that time (tomorrow if already past); ISO datetime.
    Returns naive local time. Raises ValueError on garbage."""
    now = local_now(cfg)
    if value is None or not str(value).strip():
        return datetime.combine(now.date(), time(23, 59))
    s = str(value).strip()
    if ":" in s and len(s) <= 5:
        t = parse_hhmm(s)
        dt = datetime.combine(now.date(), t)
        return dt if dt > now else dt + timedelta(days=1)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:  # convert to naive local (Tunisia = fixed offset)
        off = cfg.get("dispatch", {}).get("utc_offset_hours", 1)
        dt = (dt - dt.utcoffset()).replace(tzinfo=None) + timedelta(hours=off)
    return dt


def request_public(r: NotifyRequest) -> dict[str, Any]:
    return {"request_id": r.id, "worker_id": r.worker_id, "area": r.area, "until": r.until.isoformat(),
            "until_local": f"{r.until:%H:%M}", "status": r.status, "mission_id": r.mission_id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "notified_at": r.notified_at.isoformat() if r.notified_at else None}


def create_request(db: Session, w: Worker, area: str | None, until: str | None, cfg: dict[str, Any],
                   fx) -> NotifyRequest:
    a = normalise_area(area or w.last_known_area or cfg["default_area"], cfg)
    until_dt = parse_until(until, cfg)
    r = db.scalars(select(NotifyRequest).where(NotifyRequest.worker_id == w.id, NotifyRequest.area == a,
                                               NotifyRequest.status == "open")).first()
    if r:  # one open request per worker and area: just move its deadline
        r.until = until_dt
    else:
        r = NotifyRequest(worker_id=w.id, area=a, until=until_dt, status="open")
        db.add(r)
    db.flush()
    audit.log(db, w.id, "notify_requested", "notify_request", r.id, {"area": a, "until": until_dt.isoformat()})
    fx.n8n("notify_requested", {"request_id": r.id, "worker_id": w.id, "area": a, "until": until_dt.isoformat()})
    return r


def notify_for_missions(db: Session, missions: list[Mission], cfg: dict[str, Any], fx=None) -> list[dict[str, Any]]:
    """Called by dispatch after it created missions: open (not expired) requests for those areas -> notified,
    and n8n 'mission_available_for_worker' (n8n then asks Rafiq to call the worker)."""
    now = local_now(cfg)
    done: list[dict[str, Any]] = []
    for r in db.scalars(select(NotifyRequest).where(NotifyRequest.status == "open").order_by(NotifyRequest.created_at)):
        if r.until < now:
            r.status = "expired"
            continue
        w = db.get(Worker, r.worker_id)
        if not w:
            continue
        m = next((m for m in missions if m.area == r.area and m.status == "offered"
                  and m.type == role_mission_type(w) and m.worker_id in (None, w.id)), None)
        if m is None:
            continue
        r.status, r.notified_at, r.mission_id = "notified", utcnow(), m.id
        payload = {"worker_id": w.id, "mission_id": m.id, "area": r.area, "request_id": r.id}
        audit.log(db, "dispatch", "notify_request_notified", "notify_request", r.id, payload)
        if fx is not None:
            fx.n8n("mission_available_for_worker", payload)
        done.append(payload)
    db.flush()
    return done


def expire_requests(db: Session, cfg: dict[str, Any]) -> None:
    now = local_now(cfg)
    for r in db.scalars(select(NotifyRequest).where(NotifyRequest.status == "open", NotifyRequest.until < now)):
        r.status = "expired"
    db.flush()
