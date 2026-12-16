"""Seed / reset demo data (spec §13). Run: python backend/app/seed/seed.py

Everything here is DEMO data. Real partners, shade zones and workers must come from the TEAM.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # backend/
    __package__ = "app.seed"

from sqlalchemy.orm import Session  # noqa: E402

from ..config import get_config  # noqa: E402
from ..db import Base, SessionLocal, engine, init_db  # noqa: E402
from ..models import (Bag, Citizen, FundLedger, Mission, Neighbourhood, Partner, Payment,  # noqa: E402
                      PointsLedger, Scan, ShadeZone, Weighing, Worker, utcnow)

HERE = Path(__file__).resolve().parent
CENTER = (36.8046, 10.1690)  # Bab Souika (DEMO)

# 14 waiting bags, all within ~300 m of the first one (one mission of 14 stops)
BAG_OFFSETS = [(0, 0), (0.0008, 0.0006), (-0.0007, 0.0009), (0.0012, -0.0004), (-0.0011, -0.0008),
               (0.0004, 0.0015), (-0.0003, -0.0016), (0.0016, 0.0010), (-0.0015, 0.0012), (0.0009, -0.0013),
               (-0.0018, 0.0002), (0.0019, -0.0009), (0.0002, 0.0021), (-0.0006, -0.0022)]


def _load(name: str):
    with open(HERE / name, encoding="utf-8") as f:
        return json.load(f)


# Part F (nearby missions): DEMO neighbourhoods around Bab Souika with a few waiting pickup bags each, so dispatch
# creates one collection mission per area (no collector lives there -> open for anyone nearby).
# Coordinates are DEMO (verified: false), offsets keep every bag within ~150 m of the area centre.
NEARBY_AREAS = {
    "bab-bnet": {"name": "Bab Bnet", "offsets": [(0, 0), (0.0006, 0.0004), (-0.0005, 0.0007), (0.0003, -0.0008)],
                 "progress_pct": 18, "boss_current_kg": 310},
    "halfaouine": {"name": "Halfaouine", "offsets": [(0, 0), (0.0007, -0.0003), (-0.0004, 0.0006), (0.0009, 0.0008),
                                                      (-0.0008, -0.0005)], "progress_pct": 22, "boss_current_kg": 420},
    "bab-jedid": {"name": "Bab Jedid", "offsets": [(0, 0), (-0.0006, 0.0005), (0.0005, 0.0009), (-0.0009, -0.0004)],
                  "progress_pct": 9, "boss_current_kg": 150},
}


def _seed_nearby_areas(db: Session, cfg: dict, created: datetime) -> int:
    n_bags = 0
    for area, spec in NEARBY_AREAS.items():
        c = cfg["areas"][area]
        db.add(Neighbourhood(id=area, name=spec["name"], city="Tunis", area=area, progress_pct=spec["progress_pct"],
                             boss_target_kg=1000, boss_current_kg=spec["boss_current_kg"]))
        db.flush()
        for i, (dlat, dlon) in enumerate(spec["offsets"]):
            cid, bid = f"cit-{area}-{i + 1:02d}", f"bag-{area}-{i + 1:02d}"
            db.add(Citizen(id=cid, display_name=f"{spec['name']} {i + 1:02d}", age_band="adult",
                           neighbourhood_id=area, points=30 + 5 * i))
            items = {k: v for k, v in {"pet": 12 + i % 4, "can": 6 + i % 3, "cardboard": 1 + i % 2}.items() if v}
            n = sum(items.values())
            for k, mat in enumerate(m for m, cnt in items.items() for _ in range(cnt)):
                db.add(Scan(id=f"scan-{bid}-{k + 1:02d}", citizen_id=cid, material=mat, confidence=0.9, status="ok",
                            sorted_bin=mat, sort_correct=True, sort_time_ms=1500, bag_id=bid, created_at=created))
            est = round(sum(cnt * cfg["materials"][m]["kg_per_item"] for m, cnt in items.items()), 3)
            db.add(Bag(id=bid, citizen_id=cid, neighbourhood_id=area, items=items, correct_count=n,
                       handover_type="pickup", pickup_lat=round(c["lat"] + dlat, 6), pickup_lon=round(c["lon"] + dlon, 6),
                       medina_flag=(i % 2 == 0), status="waiting", est_kg=est,
                       created_at=created + timedelta(minutes=30 + i)))
            mult = cfg["points"]["handover_pickup_multiplier"]
            db.add(PointsLedger(citizen_id=cid, bag_id=bid, reason="bag_pending", credited=False,
                                points=int(n * cfg["points"]["per_object_correct_sort"] * mult)))
            n_bags += 1
    db.flush()
    return n_bags


def wipe(db: Session) -> None:
    for t in reversed(Base.metadata.sorted_tables):
        db.execute(t.delete())
    db.commit()


def seed_all(db: Session) -> dict:
    from ..services.mission_ops import save_quote

    cfg = get_config()
    init_db()
    wipe(db)
    now = utcnow()
    yesterday = now - timedelta(days=1)

    db.add_all([
        Neighbourhood(id="bab-souika", name="Bab Souika", city="Tunis", area="bab-souika", progress_pct=34,
                      boss_target_kg=1000, boss_current_kg=820),
        Neighbourhood(id="medina", name="Médina de Tunis", city="Tunis", area="medina", progress_pct=12,
                      boss_target_kg=1000, boss_current_kg=140),
    ])
    for w in _load("workers.json"):
        db.add(Worker(**{k: v for k, v in w.items() if not k.startswith("_")}))
    for p in _load("partners.json"):
        db.add(Partner(**p))
    for z in _load("shade_zones.json")["zones"]:
        db.add(ShadeZone(**z))
    db.flush()

    # Citizens: Yasmine (minor) + 13 neighbours
    db.add(Citizen(id="cit-yasmine", display_name="Yasmine", age_band="minor", neighbourhood_id="bab-souika",
                   points=120, streak_days=3, last_sort_date=(date.today() - timedelta(days=1))))
    for i in range(1, 14):
        db.add(Citizen(id=f"cit-voisin-{i:02d}", display_name=f"Voisin {i:02d}", age_band="adult",
                       neighbourhood_id="bab-souika", points=40 + 5 * i))
    db.flush()

    # 14 waiting pickup bags (Yasmine's is the first: the demo "collect" step validates it)
    for i, (dlat, dlon) in enumerate(BAG_OFFSETS):
        cid = "cit-yasmine" if i == 0 else f"cit-voisin-{i:02d}"
        bid = "bag-yasmine" if i == 0 else f"bag-seed-{i:02d}"
        items = {"pet": 2, "can": 1} if i == 0 else \
            {k: v for k, v in {"pet": 16 + i % 5, "can": 8 + i % 4, "cardboard": 2 + i % 2,
                                "glass": 3 if i % 3 == 0 else 0}.items() if v}
        n = 0
        for mat, count in items.items():
            for _ in range(count):
                n += 1
                db.add(Scan(id=f"scan-{bid}-{n:02d}", citizen_id=cid, material=mat, confidence=0.9, status="ok",
                            sorted_bin=mat, sort_correct=True, sort_time_ms=1500, bag_id=bid, created_at=yesterday))
        est = round(sum(c * cfg["materials"][m]["kg_per_item"] for m, c in items.items()), 3)
        db.add(Bag(id=bid, citizen_id=cid, neighbourhood_id="bab-souika", items=items, correct_count=n,
                   handover_type="pickup", pickup_lat=round(CENTER[0] + dlat, 6), pickup_lon=round(CENTER[1] + dlon, 6),
                   medina_flag=(i % 2 == 0), status="waiting", est_kg=est, created_at=yesterday + timedelta(minutes=i)))
        mult = cfg["points"]["handover_pickup_multiplier"]
        db.add(PointsLedger(citizen_id=cid, bag_id=bid, points=int(n * cfg["points"]["per_object_correct_sort"] * mult),
                            reason="bag_pending", credited=False))
    db.flush()
    nearby_bags = _seed_nearby_areas(db, cfg, yesterday)

    # DEMO history: completed missions so the dashboard / ESG report are not empty
    history = [
        ("w-am-salah", 33, {"pet": 9.2, "can": 3.1}, "partner-recycler-todo"),
        ("w-moussa", 26, {"pet": 6.5, "cardboard": 12.0}, "partner-recycler-todo"),
        ("w-am-salah", 19, {"pet": 11.4, "can": 4.0, "cardboard": 6.0}, "partner-recycler-todo"),
        ("w-am-salah", 12, {"organic": 25.0}, "partner-composter-todo"),
        ("w-moussa", 6, {"pet": 7.7, "can": 2.2}, "partner-recycler-todo"),
        ("w-am-salah", 2, {"pet": 10.1, "can": 3.6, "glass": 8.0}, "partner-recycler-todo"),
    ]
    for k, (wid, days_ago, kg, dest) in enumerate(history):
        done = now - timedelta(days=days_ago)
        m = Mission(id=f"mis-hist-{k + 1:02d}", type="collection", worker_id=wid, status="completed",
                    neighbourhood_id="bab-souika", area="bab-souika", bag_ids=[], to_partner_id=dest,
                    scheduled_start=done.replace(hour=6, minute=0, second=0, microsecond=0),
                    scheduled_end=done.replace(hour=9, minute=0, second=0, microsecond=0),
                    est_kg=kg, route_km=1.8, stops=10, medina_flag=True, created_at=done, completed_at=done)
        db.add(m)
        db.flush()
        for mat, q in kg.items():
            db.add(Weighing(mission_id=m.id, material=mat, kg=q, weighed_by="partner", created_at=done))
        pq = save_quote(db, m, "final", kg, quality_ok=True, heat_level="normal", cfg=cfg, actor="seed")
        pq.created_at = done
        db.add(Payment(mission_id=m.id, worker_id=wid, amount=pq.worker_share, created_at=done, status="paid",
                       method="cash", paid_by="partner", payer_id=dest, paid_at=done))  # daily payment: paid
        db.add(FundLedger(worker_id=wid, fund="social", amount=pq.social, mission_id=m.id, created_at=done))
        db.add(FundLedger(worker_id=wid, fund="equipment", amount=pq.equipment, mission_id=m.id, created_at=done))
    _seed_micropoint_today(db, cfg, now)
    from ..services.collab_orders import seed_profiles  # collaborator platform profiles (decision #67)

    seed_profiles(db)
    db.commit()
    return {"ok": True, "neighbourhoods": 2 + len(NEARBY_AREAS), "workers": 4, "citizens": 14 + nearby_bags,
            "bags_waiting": len(BAG_OFFSETS) + nearby_bags,
            "bags_waiting_by_neighbourhood": {"bab-souika": len(BAG_OFFSETS),
                                              **{a: len(s["offsets"]) for a, s in NEARBY_AREAS.items()}},
            "shade_zones": len(_load("shade_zones.json")["zones"]), "partners": 3, "history_missions": len(history)}


MICROPOINT = {"id": "mp-bab-souika", "name": "DEMO Micro-point Bab Souika (Hanen)", "type": "micro-point",
              "materials_accepted": ["pet", "can", "cardboard", "glass"], "lat": 36.8052, "lon": 10.1683,
              "city": "Tunis", "todo": True, "operator_worker_id": "w-hanen"}


def _seed_micropoint_today(db: Session, cfg: dict, now: datetime) -> None:
    """Part D (DEMO): a micro-point run by Hanen + one small collection verified there TODAY whose worker share is
    still DUE, so GET /micropoints/mp-bab-souika/daily-payouts has something to pay at the end of the day."""
    from ..models import DeliveryVerification
    from ..services.mission_ops import save_quote

    db.add(Partner(**MICROPOINT))
    kg = {"pet": 3.2, "can": 1.1}
    m = Mission(id="mis-mp-today-01", type="collection", worker_id="w-moussa", status="delivered_verified",
                neighbourhood_id="bab-souika", area="bab-souika", bag_ids=[], to_partner_id=MICROPOINT["id"],
                est_kg=kg, route_km=0.6, stops=4, medina_flag=False, created_at=now, completed_at=now)
    db.add(m)
    db.flush()
    for mat, q in kg.items():
        db.add(Weighing(mission_id=m.id, material=mat, kg=q, weighed_by="partner", created_at=now))
    pq = save_quote(db, m, "final", kg, quality_ok=True, heat_level="normal", cfg=cfg, actor="seed")
    db.add(Payment(mission_id=m.id, worker_id=m.worker_id, amount=pq.worker_share, created_at=now, status="due",
                   method="cash"))
    db.add(FundLedger(worker_id=m.worker_id, fund="social", amount=pq.social, mission_id=m.id, created_at=now))
    db.add(FundLedger(worker_id=m.worker_id, fund="equipment", amount=pq.equipment, mission_id=m.id, created_at=now))
    db.add(DeliveryVerification(mission_id=m.id, partner_id=MICROPOINT["id"], status="delivered_verified",
                                weights=kg, photo_counts=None, vision_status="unavailable", coherent=True, reasons=[],
                                created_at=now))


def reset_runtime_state() -> None:
    from ..services import calls, n8n_client, sms

    calls.OUTBOUND.clear()
    from ..services.clock import set_demo_clock, set_local_now
    from ..ws import manager

    sms.OUTBOX.clear()
    n8n_client.SENT.clear()
    manager.history.clear()
    set_local_now(None)
    set_demo_clock(None)  # back to DEMO_CLOCK from .env (or real time)


if __name__ == "__main__":
    init_db()
    with SessionLocal() as s:
        print(json.dumps(seed_all(s), indent=2))
    print("seeded:", engine.url.render_as_string(hide_password=True))
