"""Collaborator endpoints (spec §8.5): supply, traceability, ESG CSV."""
from __future__ import annotations

import csv
import hashlib
import io
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import cfg, not_found
from ..models import FundLedger, Mission, Neighbourhood, Partner, Payment, Weighing

router = APIRouter(tags=["collaborators"])


def pseudonym(worker_id: str | None) -> str:
    if not worker_id:
        return "-"
    return "C-" + hashlib.sha256((get_settings().qr_secret + worker_id).encode()).hexdigest()[:8]


def partner_public(p: Partner) -> dict[str, Any]:
    return {"partner_id": p.id, "name": p.name, "type": p.type, "materials_accepted": p.materials_accepted,
            "lat": p.lat, "lon": p.lon, "city": p.city, "todo": p.todo,
            "operator_worker_id": p.operator_worker_id}


@router.get("/partners", summary="List partners (dashboard selector)")
def partners(db: Session = Depends(get_db)):
    return [partner_public(p) for p in db.scalars(select(Partner).order_by(Partner.id))]


def _rows(db: Session, partner_id: str) -> list[dict[str, Any]]:
    out = []
    from ..services.mission_ops import DONE_STATUSES

    ms = db.scalars(select(Mission).where(Mission.to_partner_id == partner_id, Mission.status.in_(DONE_STATUSES))
                    .order_by(Mission.completed_at))
    for m in ms:
        nb = db.get(Neighbourhood, m.neighbourhood_id) if m.neighbourhood_id else None
        for w in db.scalars(select(Weighing).where(Weighing.mission_id == m.id).order_by(Weighing.created_at)):
            dt = m.completed_at or w.created_at
            iso = dt.isocalendar()
            out.append({"bale_id": w.id, "mission_id": m.id, "material": w.material, "kg": w.kg,
                        "neighbourhood": nb.name if nb else (m.from_partner_id or "-"),
                        "collector": pseudonym(m.worker_id), "date": dt.date().isoformat(),
                        "week": f"{iso[0]}-W{iso[1]:02d}", "month": dt.strftime("%Y-%m"),
                        "worker_id": m.worker_id})
    return out


def _partner(db, pid) -> Partner:
    p = db.get(Partner, pid)
    if not p:
        raise not_found("partner")
    return p


@router.get("/collab/{partner_id}/supply", summary="kg by material, by neighbourhood, by week")
def supply(partner_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p = _partner(db, partner_id)
    rows = _rows(db, p.id)
    by_mat, by_nb, by_week = defaultdict(float), defaultdict(float), defaultdict(lambda: defaultdict(float))
    for r in rows:
        by_mat[r["material"]] += r["kg"]
        by_nb[r["neighbourhood"]] += r["kg"]
        by_week[r["week"]][r["material"]] += r["kg"]
    mission_ids = {r["mission_id"] for r in rows}
    social_workers = {f.worker_id for f in db.scalars(select(FundLedger).where(FundLedger.fund == "social"))
                      if f.mission_id in mission_ids}
    money = defaultdict(float)
    for f in db.scalars(select(FundLedger)):
        if f.mission_id in mission_ids:
            money[f.fund] += f.amount
    pays = [pay for pay in db.scalars(select(Payment)) if pay.mission_id in mission_ids]
    money["worker"] = sum(pay.amount for pay in pays if pay.status != "due")  # actually paid (daily payment)
    worker_due = sum(pay.amount for pay in pays if pay.status == "due")
    rnd = lambda d: {k: round(v, 3) for k, v in d.items()}  # noqa: E731
    return {"partner": partner_public(p), "total_kg": round(sum(by_mat.values()), 3),
            "by_material": rnd(by_mat), "by_neighbourhood": rnd(by_nb),
            "by_week": {w: rnd(v) for w, v in sorted(by_week.items())},
            "workers_covered_by_social_fund": len(social_workers),
            "paid": {"worker": round(money["worker"], 3), "social_fund": round(money["social"], 3),
                     "equipment_fund": round(money["equipment"], 3)},
            "due": {"worker": round(worker_due, 3)},
            "split": conf["split"]}


@router.get("/collab/{partner_id}/traceability", summary="One row per bale (collector pseudonymised)")
def traceability(partner_id: str, db: Session = Depends(get_db)):
    p = _partner(db, partner_id)
    return {"partner_id": p.id, "rows": [{k: v for k, v in r.items() if k not in ("worker_id", "week", "month")}
                                         for r in _rows(db, p.id)]}


@router.get("/collab/{partner_id}/esg-report.csv", summary="Monthly ESG report (CSV)",
            response_class=PlainTextResponse)
def esg_report(partner_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p = _partner(db, partner_id)
    rows = _rows(db, p.id)
    factors = conf.get("esg", {}).get("co2_avoided_per_kg", {})
    pay_by_m = defaultdict(float)
    for pay in db.scalars(select(Payment)):
        pay_by_m[pay.mission_id] += pay.amount
    fund_by_m = defaultdict(lambda: defaultdict(float))
    for f in db.scalars(select(FundLedger)):
        fund_by_m[f.mission_id][f.fund] += f.amount
    mission_kg = defaultdict(float)
    for r in rows:
        mission_kg[r["mission_id"]] += r["kg"]
    agg: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:  # money of a mission is allocated to its materials pro rata of kg (no double counting)
        a = agg.setdefault((r["month"], r["material"]),
                           {"kg": 0.0, "missions": set(), "workers": set(), "income": 0.0, "social": 0.0, "equip": 0.0})
        share = r["kg"] / mission_kg[r["mission_id"]] if mission_kg[r["mission_id"]] else 0
        a["kg"] += r["kg"]
        a["missions"].add(r["mission_id"])
        a["workers"].add(r["worker_id"])
        a["income"] += pay_by_m[r["mission_id"]] * share
        a["social"] += fund_by_m[r["mission_id"]]["social"] * share
        a["equip"] += fund_by_m[r["mission_id"]]["equipment"] * share
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["partner", "month", "material", "kg", "co2e_avoided_kg", "missions", "workers_paid",
                 "worker_income_tnd", "social_fund_tnd", "equipment_fund_tnd", "data_status"])
    for (month, mat), a in sorted(agg.items()):
        wr.writerow([p.name, month, mat, round(a["kg"], 3), round(a["kg"] * factors.get(mat, 0), 3),
                     len(a["missions"]), len(a["workers"]), round(a["income"], 3), round(a["social"], 3),
                     round(a["equip"], 3), "DEMO"])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="esg_{p.id}.csv"'})
