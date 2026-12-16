"""Collaborator platform endpoints (decision #67). Additions only: the older /collab/{id}/supply, traceability,
esg-report.csv and weekly invoice keep working. DEMO payments, no real money."""
from __future__ import annotations

import csv
import io
import json
from datetime import date as Date
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg
from ..services import collab_orders as co
from ..services.clock import local_now
from ..services.collab_ai import parse_mission_text
from ..services.collab_reco import recommend
from ..services.mission_ops import FlowError, get_mission
from ..ws import Effects

router = APIRouter(prefix="/collab", tags=["collaborator-platform"])


def _run(fn):
    try:
        return fn()
    except FlowError as e:
        raise bad(e.code, e.status, message=e.message, **getattr(e, "extra", {}))


class ParseIn(BaseModel):
    text: str = Field(..., examples=["J'ai besoin de 500 kg de bouteilles PET avant vendredi"])
    kind: Optional[Literal["need", "waste"]] = Field(None, description="the tab the user is on (default guess)")
    collab_id: Optional[str] = Field(None, examples=["collab-plastique-ben-arous"])


class OrderIn(BaseModel):
    kind: Literal["need", "waste"] = Field(..., examples=["need"])
    material: str = Field(..., examples=["pet"])
    quantity: float = Field(..., gt=0, examples=[500])
    unit: Literal["kg", "item"] = Field("kg", examples=["kg"])
    deadline: Optional[Date] = Field(None, examples=["2026-12-18"])
    text: Optional[str] = Field(None, examples=["J'ai besoin de 500 kg de bouteilles PET avant vendredi"])
    to_partner_id: Optional[str] = Field(None, description="declared waste: the buyer (from Collaborators)")
    from_partner_id: Optional[str] = Field(None, description="need: a seller company (pickup by rider)")
    parsed: Optional[dict] = None


class PayIn(BaseModel):
    card_last4: Optional[str] = Field("4242", description="DEMO checkout: never a real card")


class PaymentCheckIn(BaseModel):
    received: bool = Field(..., examples=[True])
    via: Literal["voice", "keypad", "dashboard", "demo", "rafiq"] = Field("dashboard")


@router.get("/profiles", summary="Collaborator profiles (switch at the top of the platform)")
def list_profiles(conf: dict = Depends(cfg)):
    return [co.profile_public(p, conf) for p in co.profiles()]


@router.get("/profiles/{collab_id}", summary="One collaborator profile")
def get_profile(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    _, prof = _run(lambda: co.get_collab(db, collab_id))
    return co.profile_public(prof, conf)


@router.get("/{collab_id}/available-supply", summary="Materials near the collaborator (kg by material/neighbourhood)")
def available_supply(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p, prof = _run(lambda: co.get_collab(db, collab_id))
    return co.supply_view(db, p, prof, conf)


@router.post("/ai/parse", summary="'ReMedina AI reads it': material, quantity, unit, deadline (demo dataset)")
def ai_parse(body: ParseIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    out = parse_mission_text(body.text, local_now(conf).date(), conf, default_kind=body.kind)
    out["kind"] = body.kind or out["kind_guess"] or "need"
    if out["ok"] and body.collab_id:
        try:
            p, _ = co.get_collab(db, body.collab_id)
            from ..services.collab_ai import worker_type_for

            out["worker_type"] = worker_type_for(out["kind"], out["kg"] or 0, conf)
            if out["kind"] == "need":
                out["estimate"] = co.plan_order(db, p, "need", out["material"], out["kg"], conf)
            else:
                best = recommend(out["material"], "waste", out["kg"], p.lat, p.lon, conf, top=1)
                if best:
                    dest = co.ensure_company_partner(db, best[0]["company_id"])
                    out["suggested_destination"] = best[0]
                    out["estimate"] = co.plan_order(db, p, "waste", out["material"], out["kg"], conf,
                                                    to_partner_id=dest.id)
                    db.commit()
        except FlowError as e:
            out["estimate_error"] = {"code": e.code, "message": e.message}
    return out


@router.post("/{collab_id}/estimate", summary="Estimate an edited order (missions, deposit, 20% / 80%) - creates nothing")
def estimate(collab_id: str, body: OrderIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p, _ = _run(lambda: co.get_collab(db, collab_id))
    kg = body.quantity if body.unit == "kg" else \
        body.quantity * float(conf["materials"].get(body.material, {}).get("kg_per_item", 0) or 0)
    return _run(lambda: co.plan_order(db, p, body.kind, body.material, round(kg, 3), conf, body.from_partner_id,
                                      body.to_partner_id))


@router.post("/{collab_id}/orders", summary="Create a need / declare waste -> estimate + DEMO checkout (awaiting_payment)")
def create_order(collab_id: str, body: OrderIn, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p, _ = _run(lambda: co.get_collab(db, collab_id))
    data = body.model_dump()
    data["deadline"] = body.deadline.isoformat() if body.deadline else None
    o = _run(lambda: co.create_order(db, p, data, conf))
    db.commit()
    return co.order_public(db, o, conf)


@router.post("/orders/{order_id}/pay", summary="DEMO online payment of the full estimate -> missions published")
def pay_order(order_id: str, bg: BackgroundTasks, body: PayIn | None = None, db: Session = Depends(get_db),
              conf: dict = Depends(cfg)):
    fx = Effects()
    o = _run(lambda: co.get_order(db, order_id))
    out = _run(lambda: co.pay_order(db, o, conf, fx, (body.card_last4 if body else None)))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/orders/{order_id}", summary="One order with its missions and deposit")
def get_order(order_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    return co.order_public(db, _run(lambda: co.get_order(db, order_id)), conf)


@router.get("/{collab_id}/orders", summary="Orders of a collaborator (newest first)")
def list_orders(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    from sqlalchemy import select

    from ..models import CollabOrder

    _run(lambda: co.get_collab(db, collab_id))
    q = select(CollabOrder).where(CollabOrder.collab_id == collab_id).order_by(CollabOrder.created_at.desc())
    return [co.order_public(db, o, conf) for o in db.scalars(q)]


@router.get("/{collab_id}/recommendations", summary="Top 3 companies that can buy your waste / sell you your need")
def recommendations(collab_id: str, material: str, kind: Literal["need", "waste"] = "waste", kg: float = 100,
                    db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    p, _ = _run(lambda: co.get_collab(db, collab_id))
    return {"collab_id": collab_id, "material": material, "kind": kind, "kg": kg,
            "results": recommend(material, kind, kg, p.lat, p.lon, conf),
            "dataset": "seed/ai_demo/collaborators.yaml (fictional companies, DEMO)"}


@router.post("/{collab_id}/recommendations/{company_id}/use",
             summary="Use a recommended company as destination (waste) or source (need)")
def use_recommendation(collab_id: str, company_id: str, db: Session = Depends(get_db)):
    _run(lambda: co.get_collab(db, collab_id))
    partner = _run(lambda: co.ensure_company_partner(db, company_id))
    db.commit()
    return {"partner_id": partner.id, "name": partner.name, "type": partner.type}


@router.get("/{collab_id}/missions", summary="Mission history (?status=&material=&date_from=&date_to=)")
def missions(collab_id: str, status: Optional[str] = None, material: Optional[str] = None,
             date_from: Optional[Date] = None, date_to: Optional[Date] = None, db: Session = Depends(get_db),
             conf: dict = Depends(cfg)):
    _run(lambda: co.get_collab(db, collab_id))
    return co.history(db, collab_id, conf, status, material, date_from, date_to)


@router.get("/{collab_id}/arriving", summary="Missions that can be closed now (?worker_qr= card id or QR token)")
def arriving(collab_id: str, worker_qr: Optional[str] = None, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    _run(lambda: co.get_collab(db, collab_id))
    return _run(lambda: co.arriving(db, collab_id, conf, worker_qr))


@router.post("/{collab_id}/missions/{mission_id}/end",
             summary="Declare end of mission: photos (AI count) + kg per material -> amount to pay IN CASH")
async def end_of_mission(collab_id: str, mission_id: str, bg: BackgroundTasks,
                         weights: str = Form(..., description='JSON {"pet": 50}'),
                         worker_qr: Optional[str] = Form(None),
                         photos: list[UploadFile] = File(default=[]), db: Session = Depends(get_db),
                         conf: dict = Depends(cfg)):
    try:
        w = json.loads(weights)
    except (TypeError, ValueError):
        raise bad("weights_not_json", 422, message='weights = JSON {"pet": 50}')
    raws = [await f.read() for f in photos or []]
    raws = [r for r in raws if r]
    p, _ = _run(lambda: co.get_collab(db, collab_id))
    m = _run(lambda: get_mission(db, mission_id))
    fx = Effects()
    out = _run(lambda: co.end_of_mission(db, p, m, w, raws, worker_qr, conf, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.post("/{collab_id}/missions/{mission_id}/cash-paid",
             summary="'I paid the worker in cash' -> Rafiq payment_check call (n8n, direct fallback)")
def cash_paid(collab_id: str, mission_id: str, bg: BackgroundTasks, db: Session = Depends(get_db),
              conf: dict = Depends(cfg)):
    p, _ = _run(lambda: co.get_collab(db, collab_id))
    m = _run(lambda: get_mission(db, mission_id))
    fx = Effects()
    out = _run(lambda: co.declare_cash_paid(db, p, m, conf, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.post("/missions/{mission_id}/payment-check",
             summary="Worker's answer to Rafiq: received the cash? yes -> release the hold; no -> payment_dispute")
def payment_check(mission_id: str, body: PaymentCheckIn, bg: BackgroundTasks, db: Session = Depends(get_db),
                  conf: dict = Depends(cfg)):
    m = _run(lambda: get_mission(db, mission_id))
    fx = Effects()
    out = _run(lambda: co.payment_check_result(db, m, body.received, body.via, conf, fx))
    db.commit()
    fx.schedule(bg)
    return out


@router.get("/{collab_id}/payments", summary="Deposits, 20% kept, 80% held, cash paid, released, disputes (DEMO)")
def payments(collab_id: str, db: Session = Depends(get_db)):
    _run(lambda: co.get_collab(db, collab_id))
    return co.payments_view(db, collab_id)


@router.get("/{collab_id}/reports/esg", summary="ESG report: kg by material, CO2e avoided (formula), workers paid")
def report_esg(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    _run(lambda: co.get_collab(db, collab_id))
    return co.esg_report(db, collab_id, conf)


def _csv(rows: list[list], name: str) -> PlainTextResponse:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/{collab_id}/reports/esg.csv", summary="ESG report (CSV)", response_class=PlainTextResponse)
def report_esg_csv(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    _run(lambda: co.get_collab(db, collab_id))
    r = co.esg_report(db, collab_id, conf)
    rows = [["collab_id", "material", "kg", "co2_factor_kg_per_kg", "co2e_avoided_kg", "data_status"]]
    rows += [[collab_id, x["material"], x["kg"], x["co2_factor"], x["co2e_avoided_kg"], "DEMO"] for x in r["by_material"]]
    rows += [[], ["missions_done", r["missions_done"]], ["workers_paid", r["workers_paid"]],
             ["worker_income_paid_tnd", r["worker_income_paid"]],
             ["protection_contributions_tnd", r["protection_contributions"]],
             ["equipment_contributions_tnd", r["equipment_contributions"]], ["formula", r["co2_formula"]]]
    return _csv(rows, f"esg_{collab_id}.csv")


@router.get("/{collab_id}/reports/missions.csv", summary="Mission history (CSV)", response_class=PlainTextResponse)
def report_missions_csv(collab_id: str, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    _run(lambda: co.get_collab(db, collab_id))
    rows = [["mission_id", "date", "kind", "status", "materials", "est_kg", "real_kg", "worker", "total_tnd",
             "worker_share_tnd", "hold_status"]]
    for r in co.history(db, collab_id, conf):
        rows.append([r["mission_id"], r["date"], r["kind"], r["status"], " ".join(r["materials"]),
                     json.dumps(r["est_kg"]), json.dumps(r["real_kg"]), r["worker_display"] or "-", r["total_tnd"],
                     r["worker_share_tnd"], r["escrow_status"] or "-"])
    return _csv(rows, f"missions_{collab_id}.csv")
