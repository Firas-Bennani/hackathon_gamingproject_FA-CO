"""Rafiq tool endpoints: POST /rafiq/tools/{tool} takes the LLM tool input and returns the SMALL JSON of spec §10.3.

Used by (1) every n8n tool workflow (one HTTP Request node) and (2) the direct-backend fallback in rafiq/brain.py.
Shaping lives here once, so n8n and the fallback always answer the same thing.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import bad, cfg
from ..models import CallLog, Contest, Worker
from ..schemas import ToolCall, UnwellIn
from ..security import require_service_key
from ..services import audit, shade
from ..services import mission_ops as ops
from ..services.geo import area_coords, normalise_area
from ..services.heat import current_status
from ..ws import Effects
from .worker import available_missions, report_unwell

router = APIRouter(prefix="/rafiq/tools", tags=["rafiq-tools"], dependencies=[Depends(require_service_key)])

TOOLS = ["get_worker_profile", "set_availability", "get_heat_status", "list_available_missions",
         "get_price_breakdown", "accept_mission", "decline_mission", "contest_price", "report_unwell",
         "find_shade", "end_call"]
TOOLS += ["find_missions_nearby", "notify_when_available"]  # Part F
TOOLS += ["get_delivery_summary", "get_earnings"]  # Part D: confirmation call after delivery, worker ledger
TOOLS += ["request_human_callback", "get_worker_context", "pause_my_mission"]  # Part B: honest uncertainty + deliberate-path context
TOOLS += ["confirm_cash_received"]  # collaborator platform (decision #67): payment_check call

from ..services.money import money_words  # noqa: E402,F401  (moved to a service; still importable from here)


def price_terms(pq) -> dict[str, Any]:
    """What Rafiq must say about a price BEFORE acceptance (decision #47)."""
    if pq is None:
        return {}
    if pq.kind == "estimate":
        return {"price_kind": "estimate", "guaranteed_min_tnd": pq.total, "guaranteed_min": money_words(pq.total),
                "after_weighing": "can_only_go_up"}  # more kg / quality bonus raise it; never below the minimum
    return {"price_kind": "final"}


def grouped_lines(pq) -> list[dict[str, Any]]:
    """One line per explanation_key with the amounts already summed (Rafiq never does arithmetic)."""
    out: dict[str, float] = {}
    for ln in pq.breakdown:
        out[ln["explanation_key"]] = round(out.get(ln["explanation_key"], 0.0) + float(ln["amount"]), 3)
    return [{"key": k, "amount": v, "amount_words": money_words(v)} for k, v in out.items()]


def parse_place(v: Any, conf: dict) -> tuple[float | None, float | None, str | None]:
    """area_or_coords: 'bab-souika' | 'Bab Souika' | '36.80,10.16' | {lat, lon} | {area}."""
    if isinstance(v, dict):
        if v.get("lat") is not None and v.get("lon") is not None:
            return float(v["lat"]), float(v["lon"]), None
        v = v.get("area")
    if isinstance(v, str) and "," in v:
        try:
            a, b = (float(x) for x in v.split(",", 1))
            return a, b, None
        except ValueError:
            pass
    if isinstance(v, str) and v.strip():
        return None, None, normalise_area(v, conf)
    return None, None, None


def _worker(db: Session, wid: str | None) -> Worker:
    w = db.get(Worker, wid) if wid else None
    if not w:
        raise bad("worker_not_found", 404)
    return w


@router.get("", summary="List tool names")
def list_tools():
    return {"tools": TOOLS}


@router.post("/{tool}", summary="Execute one Rafiq tool (small JSON answer)")
def run_tool(tool: str, body: ToolCall, bg: BackgroundTasks, db: Session = Depends(get_db), conf: dict = Depends(cfg)):
    a = body.model_dump()
    fx = Effects()
    try:
        out = _dispatch(tool, a, db, conf, fx)
    except ops.FlowError as e:
        db.rollback()
        return {"ok": False, "error": e.code}
    db.commit()
    fx.schedule(bg)
    return out


def _dispatch(tool: str, a: dict[str, Any], db: Session, conf: dict, fx: Effects) -> Any:
    if tool == "get_worker_profile":
        w = _worker(db, a.get("worker_id"))
        return {"worker_id": w.id, "name": w.display_name, "language": w.language, "level": w.level,
                "area": w.last_known_area, "role": w.role, "available_today": w.available_today}
    if tool == "set_availability":
        w = _worker(db, a.get("worker_id"))
        w.available_today = bool(a.get("available"))
        if a.get("area"):
            w.last_known_area = normalise_area(a["area"], conf)
        audit.log(db, w.id, "availability_set", "worker", w.id, {"available_today": w.available_today, "via": "rafiq"})
        return {"ok": True, "available_today": w.available_today, "area": w.last_known_area}
    if tool == "get_heat_status":
        h = current_status(db, normalise_area(a.get("area"), conf), conf)
        return {"level": h["level"], "apparent_temp": h["apparent_temp"], "rule_text_key": h["rules"]["rule_text_key"],
                "paused_hours": h["rules"]["paused_hours"]}
    if tool == "list_available_missions":
        w = _worker(db, a.get("worker_id"))
        res = available_missions(db, w, conf)
        out = []
        for m in res["missions"][:2]:
            pq = ops.current_quote(db, ops.get_mission(db, m["mission_id"]))
            out.append({"mission_id": m["mission_id"], "area": m["area"], "homes": m["homes"], "window": m["window"],
                        "total_tnd": m["total_tnd"], "total": money_words(m["total_tnd"]), **price_terms(pq)})
        return {"heat_level": res["heat_level"], "missions": out}
    if tool == "get_price_breakdown":
        m = ops.get_mission(db, a.get("mission_id", ""))
        heat = current_status(db, m.area or conf["default_area"], conf)
        pq = ops.refresh_offer_quote(db, m, heat["level"], conf)  # same price as the offer, warm bonus included
        if not pq:
            return {"ok": False, "error": "no_quote"}
        return {"mission_id": m.id, "total": pq.total, "total_words": money_words(pq.total),
                "worker_share": pq.worker_share, "lines": grouped_lines(pq),
                "floor_applied": pq.floor_applied, "kind": pq.kind, **price_terms(pq)}
    if tool == "accept_mission":
        m = ops.get_mission(db, a.get("mission_id", ""))
        ops.accept(db, m, a.get("worker_id"), conf, fx)  # WS mission_assigned
        pq = ops.current_quote(db, m)
        return {"ok": True, "mission_id": m.id, "window": ops.mission_public(db, m, conf)["window"],
                "accepted_total_tnd": pq.total if pq else None, "accepted_total": money_words(pq.total if pq else None),
                **price_terms(pq)}
    if tool == "decline_mission":
        m = ops.get_mission(db, a.get("mission_id", ""))
        ops.decline(db, m, a.get("worker_id"), conf)  # back to the pool, re-offered fairly to someone else
        return {"ok": True, "penalty": 0, "reoffered_to_other_worker": m.worker_id is not None}  # never the name
    if tool == "get_delivery_summary":  # Part D: Rafiq's confirmation call (every number computed here)
        from ..services.delivery import delivery_summary

        return delivery_summary(db, ops.get_mission(db, a.get("mission_id", "")), conf)
    if tool == "confirm_cash_received":  # decision #67: the worker's yes / no to "did you receive X dinars in cash?"
        from ..services.collab_orders import payment_check_result

        m = ops.get_mission(db, a.get("mission_id", ""))
        if a.get("worker_id") and m.worker_id and a["worker_id"] != m.worker_id:
            raise ops.FlowError(403, "not_your_mission")
        received = a.get("received")
        if isinstance(received, str):
            received = received.strip().lower() in ("true", "yes", "1", "oui", "نعم")
        via = a.get("via") if a.get("via") in ("voice", "keypad") else "voice"
        r = payment_check_result(db, m, bool(received), via, conf, fx)
        out = {"ok": True, "answer": r["answer"], "mission_id": m.id}
        if r["answer"] == "no":  # what Rafiq says: the cooperative pays from the guarantee; a supervisor calls
            out.update({"cooperative_pays": r["amount"], "cooperative_pays_words": r["amount_words"],
                        "micropoint_name": r["micropoint_name"], "supervisor_alerted": True, "penalty": 0})
        return out
    if tool == "get_earnings":
        from ..services.earnings import worker_earnings

        return worker_earnings(db, _worker(db, a.get("worker_id")).id, conf)
    if tool == "contest_price":
        m = ops.get_mission(db, a.get("mission_id", ""))
        c = Contest(mission_id=m.id, worker_id=a.get("worker_id") or m.worker_id,
                    reason_text=a.get("reason_text") or "(no reason given)")
        db.add(c)
        db.flush()
        pq = ops.current_quote(db, m)
        audit.log(db, c.worker_id or "unknown", "contest_opened", "contest", c.id, {"mission_id": m.id, "via": "rafiq"})
        fx.n8n("contest_opened", {"contest_id": c.id, "mission_id": m.id, "worker_id": c.worker_id,
                                  "reason_text": c.reason_text, "quote": ops.quote_public(pq, conf) if pq else None})
        return {"contest_id": c.id}
    if tool == "report_unwell":
        w = _worker(db, a.get("worker_id"))
        lat, lon, area = parse_place(a.get("area_or_coords"), conf)
        sev = a.get("severity") if a.get("severity") in ("mild", "severe") else "mild"
        r = report_unwell(db, w, UnwellIn(lat=lat, lon=lon, area=area, severity=sev,
                                          worker_words=a.get("worker_words")), conf, fx)
        out = {"severity": sev, "call_190": r["call_190"], "report_id": r["report_id"],
               # contact: an SMS alert was SENT. Nothing is known about arrival: never say "on the way" (Part A2)
               "contact_alerted": r["contact_alerted"], "contact_status": r["contact_status"],
               "supervisor_alerted": r["supervisor_alerted"], "missions_paused": r["missions_paused"],
               "penalty": 0}
        if sev == "severe":  # Part A3: stay where you are; shade only if < 1 min AND someone can help you move
            out["do_not_walk"] = True
            out["shade"] = []
            if r["shade_under_1_min"]:
                out["shade_under_1_min_if_someone_helps"] = r["shade_under_1_min"]
        else:
            out["shade"] = [{"name": z["name"], "name_ar": z.get("name_ar"), "kind": z["kind"],
                             "minutes": z["minutes"]} for z in r["shade"]]
            wp = r.get("water_point")
            out["water_point"] = ({"name": wp["name"], "name_ar": wp.get("name_ar"), "minutes": wp["minutes"]}
                                  if wp else None)
        return out
    if tool == "request_human_callback":  # Part B4: honest uncertainty -> a person calls back
        from .rafiq_support import request_callback

        w = _worker(db, a.get("worker_id"))
        urgency = a.get("urgency") if a.get("urgency") in ("low", "normal", "urgent") else "normal"
        al = request_callback(db, w, a.get("topic") or "(no topic)", urgency, conf, fx, a.get("reason"))
        return {"ok": True, "callback_id": al.id, "urgency": al.urgency,
                "what_to_say": "a person from the cooperative will call back; no time is promised"}
    if tool == "pause_my_mission":  # equipment broken / worker must stop: pause, never a penalty (decision #59)
        from ..models import Mission
        w = _worker(db, a.get("worker_id"))
        paused = []
        for m in db.scalars(select(Mission).where(Mission.worker_id == w.id,
                                                  Mission.status.in_(["accepted", "in_progress"]))):
            m.paused_from, m.status = m.status, "paused"
            paused.append(m.id)
            audit.log(db, w.id, "mission_paused", "mission", m.id,
                      {"reason": a.get("reason") or "worker_request", "penalty": 0, "via": "rafiq"})
        return {"ok": True, "missions_paused": paused, "penalty": 0,
                "note": "nothing to pause" if not paused else "paused, resume any time with the cooperative"}
    if tool == "get_worker_context":  # Part B2: full context for the deliberate path
        from .rafiq_support import worker_context

        return worker_context(db, _worker(db, a.get("worker_id")), conf)
    if tool == "find_shade":
        lat, lon, area = parse_place(a.get("area_or_coords"), conf)
        if lat is None:
            lat, lon = area_coords(area or conf["default_area"], conf) or area_coords(conf["default_area"], conf)
        return {"zones": [{"name": z["name"], "name_ar": z.get("name_ar"), "kind": z["kind"], "minutes": z["minutes"]}
                          for z in shade.nearest(db, lat, lon, conf)]}
    if tool == "end_call":
        log = CallLog(worker_id=a.get("worker_id"), language=a.get("language") or "darija",
                      transcript=a.get("transcript"), summary=a.get("summary"),
                      summary_darija=a.get("summary_darija"), reason=a.get("call_reason"),
                      tools_called=a.get("tools_called") or [], outcome=a.get("outcome"),
                      duration_s=a.get("duration_s"))
        db.add(log)
        db.flush()
        return {"ok": True, "call_log_id": log.id}
    if tool == "find_missions_nearby":  # Part F: no work here -> nearest areas with work (backend computes all)
        from ..services.nearby import find_nearby

        w = _worker(db, a.get("worker_id"))
        lat, lon, area = parse_place(a.get("area_or_coords"), conf)
        r = find_nearby(db, w, conf, area=area, lat=lat, lon=lon)
        return {"origin_area": r["origin"]["area"], "origin_label": r["origin"]["area_label"],
                "heat_level": r["heat_level"], "mode": r["mode"], "max_km": r["max_km"],
                "suggestions": r["suggestions"], "reason": r["reason"]}
    if tool == "notify_when_available":
        from ..services.nearby import create_request

        w = _worker(db, a.get("worker_id"))
        _, _, area = parse_place(a.get("area"), conf)
        try:
            r = create_request(db, w, area, a.get("until"), conf, fx)
        except ValueError:
            return {"ok": False, "error": "invalid_until"}
        return {"ok": True, "request_id": r.id, "area": r.area, "until_local": f"{r.until:%H:%M}"}
    raise bad("unknown_tool", 404, tools=TOOLS)
