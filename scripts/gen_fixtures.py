"""Regenerate backend/app/mock/fixtures.json by recording the REAL API on a throwaway SQLite DB.

Run:  .venv/Scripts/python scripts/gen_fixtures.py
Keys are "METHOD /path/template" (without /api/v1). MOCK_MODE=1 serves them.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory
tmp = Path(tempfile.mkdtemp(prefix="reloop_fx_"))
os.environ.update({"DATABASE_URL": f"sqlite:///{(tmp / 'fx.db').as_posix()}", "MOCK_MODE": "0", "N8N_BASE_URL": "",
                   "HEAT_LIVE": "0", "QR_SECRET": "mock-secret"})
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import FIXTURES_PATH, app  # noqa: E402

API = "/api/v1"
fx: dict[str, dict] = {}
# /vision/classify examples (real answers of Chaima's YOLO + CLIP on test photos, Workstream D)
CLASSIFY_SURE = {"material": "can", "confidence": 0.8369, "image_phash": "c3cbcee6e6676763", "status": "sure",
                 "guesses": [{"material": "can", "confidence": 0.8369, "source": "yolo+clip"}], "unsure_reasons": [],
                 "count_mode": "items", "model_label": "can", "detections": 1,
                 "second_opinion": {"engine": "clip", "status": "ok", "ms": 151, "reason": "",
                                    "probs": {"pet": 0.3021, "can": 0.5167, "glass": 0.1313, "cardboard": 0.0292,
                                              "organic": 0.0036}},
                 "elapsed_ms": 461}
CLASSIFY_UNSURE = {"material": "can", "confidence": 0.4514, "image_phash": "050509190e70454e", "status": "unsure",
                   "guesses": [{"material": "can", "confidence": 0.4514, "source": "yolo+clip"},
                               {"material": "cardboard", "confidence": 0.3775, "source": "clip"}],
                   "unsure_reasons": ["low_confidence_class", "models_disagree"], "count_mode": "weight_only",
                   "model_label": "can", "detections": 1,
                   "second_opinion": {"engine": "clip", "status": "ok", "ms": 127, "reason": "",
                                      "probs": {"pet": 0.0899, "can": 0.0888, "glass": 0.0177, "cardboard": 0.755,
                                                "organic": 0.0211}},
                   "elapsed_ms": 808}


def rec(key: str, r, events=None, note=None):
    if r.headers.get("content-type", "").startswith("text/csv"):
        fx[key] = {"text": r.text, "media_type": "text/csv"}
    else:
        fx[key] = {"response": r.json(), "status": r.status_code}
    if events:
        fx[key]["events"] = events
    if note:
        fx[key]["note"] = note


with TestClient(app) as c:
    c.post(f"{API}/admin/demo/reset")
    rec("GET /citizens/{citizen_id}", c.get(f"{API}/citizens/cit-yasmine"))
    r = c.post(f"{API}/citizens", json={"display_name": "Yasmine", "age_band": "minor", "neighbourhood_id": "bab-souika"})
    rec("POST /citizens", r)
    cid = r.json()["citizen_id"]
    r = c.post(f"{API}/scans", json={"citizen_id": cid, "material": "pet", "confidence": 0.93, "image_phash": "f0e1d2c3b4a59687"})
    s = r.json()
    rec("POST /scans", r, [{"_room": "bab-souika", "type": "pollueur_spawned", "scan_id": s["scan_id"],
                            "pollueur": "plastikor", "level": 1}])
    rec("POST /scans/{scan_id}/sort", c.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "pet", "time_ms": 1850}))
    r = c.post(f"{API}/bags", json={"citizen_id": cid, "scan_ids": [s["scan_id"]], "handover_type": "pickup",
                                    "lat": 36.8049, "lon": 10.1687, "medina_flag": True})
    rec("POST /bags", r, note="qr_token in mock mode is NOT valid for /qr/validate (signed with a different secret)")
    bag_id = r.json()["bag_id"]
    rec("GET /bags/{bag_id}", c.get(f"{API}/bags/{bag_id}"))
    rec("POST /qr/issue", c.post(f"{API}/qr/issue", json={"subject_type": "bag", "subject_id": bag_id}))
    tok = c.post(f"{API}/qr/issue", json={"subject_type": "bag", "subject_id": bag_id}).json()["qr_token"]
    rec("POST /qr/validate", c.post(f"{API}/qr/validate", json={"token": tok, "scanner_worker_id": "w-am-salah"}))
    r = c.post(f"{API}/bags/{bag_id}/confirm", json={"worker_id": "w-am-salah", "quality_ok": False})
    rec("POST /bags/{bag_id}/confirm", r, [
        {"_room": "bab-souika", "type": "bag_collected", "bag_id": bag_id, "worker_display": "Am Salah", "points": 15},
        {"_room": "bab-souika", "type": "street_progress", "neighbourhood_id": "bab-souika", "progress_pct": 37},
        {"_room": "bab-souika", "type": "boss_progress", "current_kg": 820.03, "target_kg": 1000},
        {"_room": "bab-souika", "type": "worker_hero", "worker_display": "Am Salah", "message_key": "helped_revive_street"}])
    rec("GET /neighbourhoods/{nb_id}", c.get(f"{API}/neighbourhoods/bab-souika"))

    rec("GET /workers", c.get(f"{API}/workers"))
    rec("GET /workers/{worker_id}", c.get(f"{API}/workers/w-am-salah"))
    rec("POST /dispatch/run", c.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}))
    rec("GET /workers/{worker_id}/missions/available", c.get(f"{API}/workers/w-am-salah/missions/available"))
    mid = c.get(f"{API}/workers/w-am-salah/missions/available").json()["missions"][0]["mission_id"]
    rec("GET /missions/{mission_id}", c.get(f"{API}/missions/{mid}"))
    rec("GET /missions/{mission_id}/price", c.get(f"{API}/missions/{mid}/price"))
    rec("POST /missions/{mission_id}/contest", c.post(f"{API}/missions/{mid}/contest", json={"reason_text": "The scale showed more"}))
    rec("GET /admin/contests", c.get(f"{API}/admin/contests"))
    ctt = c.get(f"{API}/admin/contests").json()[0]["contest_id"]
    rec("POST /admin/contests/{contest_id}", c.post(f"{API}/admin/contests/{ctt}", json={"decision": "rejected", "note": "Scale checked"}))
    rec("GET /workers/{worker_id}/missions", c.get(f"{API}/workers/w-am-salah/missions"))
    rec("POST /missions/{mission_id}/accept", c.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"}))
    rec("POST /missions/{mission_id}/start", c.post(f"{API}/missions/{mid}/start", json={}))
    rec("POST /missions/{mission_id}/weigh", c.post(f"{API}/missions/{mid}/weigh", json={"material": "pet", "kg": 8.4, "weighed_by": "partner"}))
    c.post(f"{API}/missions/{mid}/weigh", json={"material": "can", "kg": 2.1, "weighed_by": "partner"})
    c.post(f"{API}/missions/{mid}/weigh", json={"material": "cardboard", "kg": 4.0, "weighed_by": "partner"})
    r = c.post(f"{API}/missions/{mid}/complete")
    rec("POST /missions/{mission_id}/complete", r)
    fx["POST /missions/{mission_id}/complete"]["response"]["bags_credited"] = fx["POST /missions/{mission_id}/complete"]["response"]["bags_credited"][:2]
    fx["POST /missions/{mission_id}/complete"]["note"] = "bags_credited truncated to 2 items in the fixture"
    # decline on a fresh mission
    c.post(f"{API}/admin/demo/reset")
    m2 = c.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]
    rec("POST /missions/{mission_id}/decline", c.post(f"{API}/missions/{m2}/decline", json={"worker_id": "w-am-salah"}))
    rec("POST /workers/{worker_id}/availability", c.post(f"{API}/workers/w-am-salah/availability", json={"available_today": True, "area": "bab-souika"}))
    rec("POST /workers/{worker_id}/unwell", c.post(f"{API}/workers/w-karim/unwell", json={"area": "bab-souika", "severity": "mild", "worker_words": "ma nhessech rou7i labes"}))
    rec("GET /shade-zones/nearest", c.get(f"{API}/shade-zones/nearest", params={"lat": 36.8046, "lon": 10.169}))
    rec("GET /heat", c.get(f"{API}/heat", params={"area": "bab-souika"}))
    rec("GET /workers/{worker_id}/history", c.get(f"{API}/workers/w-am-salah/history"))
    rec("GET /partners", c.get(f"{API}/partners"))
    rec("GET /collab/{partner_id}/supply", c.get(f"{API}/collab/partner-recycler-todo/supply"))
    rec("GET /collab/{partner_id}/traceability", c.get(f"{API}/collab/partner-recycler-todo/traceability"))
    rec("GET /collab/{partner_id}/esg-report.csv", c.get(f"{API}/collab/partner-recycler-todo/esg-report.csv"))
    rec("POST /heat/evaluate", c.post(f"{API}/heat/evaluate", json={"area": "bab-souika", "apparent_temp": 38.2}),
        [{"_room": None, "type": "heat_alert", "level": "dangerous", "area": "bab-souika"}])
    rec("POST /admin/heat", c.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "extreme"}),
        [{"_room": None, "type": "heat_alert", "level": "extreme", "area": "bab-souika"}])
    rec("POST /admin/missions/{mission_id}/pause", c.post(f"{API}/admin/missions/{m2}/pause"))
    rec("POST /admin/missions/{mission_id}/resume", c.post(f"{API}/admin/missions/{m2}/resume"))
    rec("GET /admin/fraud-flags", c.get(f"{API}/admin/fraud-flags"))
    audit = c.get(f"{API}/admin/audit", params={"limit": 3})
    rec("GET /admin/audit", audit)
    rec("GET /admin/sms-outbox", c.get(f"{API}/admin/sms-outbox"))
    rec("GET /admin/n8n-events", c.get(f"{API}/admin/n8n-events"))
    rec("GET /admin/ws-events", c.get(f"{API}/admin/ws-events"))
    rec("GET /rafiq/tools", c.get(f"{API}/rafiq/tools"))
    c.post(f"{API}/admin/demo/reset")
    c.post(f"{API}/admin/demo/step/morning")
    rec("POST /rafiq/tools/{tool}", c.post(f"{API}/rafiq/tools/list_available_missions", json={"worker_id": "w-am-salah"}),
        note="example for tool=list_available_missions; see docs/API_CONTRACT.md for every tool")
    # Part D: delivery verification at the partner + daily payment
    c.post(f"{API}/admin/demo/reset")
    m3 = c.post(f"{API}/admin/demo/step/morning").json()["mission"]
    c.post(f"{API}/missions/{m3['mission_id']}/accept", json={"worker_id": "w-am-salah"})
    photo = (ROOT / "backend" / "app" / "seed" / "sample_delivery.jpg").read_bytes()
    r = c.post(f"{API}/missions/{m3['mission_id']}/delivery",
               data={"partner_id": m3.get("to_partner_id") or "partner-recycler-todo",
                     "weights": json.dumps(m3["est_kg"])}, files={"photo": ("delivery.jpg", photo, "image/jpeg")})
    rec("POST /missions/{mission_id}/delivery", r, note="multipart: partner_id, weights (JSON string), photo, worker_qr?")
    rec("GET /missions/{mission_id}/delivery", c.get(f"{API}/missions/{m3['mission_id']}/delivery"))
    rec("POST /missions/{mission_id}/payout", c.post(f"{API}/missions/{m3['mission_id']}/payout", json={
        "method": "cash", "paid_by": "partner", "amount": r.json().get("amount_to_pay")}))
    rec("GET /workers/{worker_id}/earnings", c.get(f"{API}/workers/w-am-salah/earnings"))
    rec("GET /collab/{partner_id}/invoice", c.get(f"{API}/collab/partner-recycler-todo/invoice"))
    rec("GET /micropoints/{partner_id}/daily-payouts", c.get(f"{API}/micropoints/mp-bab-souika/daily-payouts"))
    rec("POST /micropoints/{partner_id}/payout", c.post(f"{API}/micropoints/mp-bab-souika/payout",
                                                        json={"worker_id": "w-moussa"}))
    rec("GET /admin/missions", c.get(f"{API}/admin/missions"))
    rec("GET /admin/deliveries", c.get(f"{API}/admin/deliveries"))
    rec("GET /admin/payouts/overdue", c.get(f"{API}/admin/payouts/overdue"))
    rec("GET /admin/outbound-calls", c.get(f"{API}/admin/outbound-calls"))
    # Part B: deliberate-path context, human callbacks, call memory, supervisor list
    rec("GET /workers/{worker_id}/context", c.get(f"{API}/workers/w-am-salah/context"))
    cb = c.post(f"{API}/workers/w-am-salah/callbacks", json={"topic": "asks how to register with the CNSS",
                                                             "urgency": "normal"})
    rec("POST /workers/{worker_id}/callbacks", cb)
    c.post(f"{API}/rafiq/tools/end_call", json={"worker_id": "w-am-salah", "summary": "Asked about the CNSS.",
                                                "summary_darija": "سأل على الضمان الاجتماعي.", "outcome": "callback"})
    rec("GET /workers/{worker_id}/call-summaries", c.get(f"{API}/workers/w-am-salah/call-summaries"))
    rec("GET /admin/alerts", c.get(f"{API}/admin/alerts"))
    rec("POST /admin/alerts/{alert_id}/done", c.post(f"{API}/admin/alerts/{cb.json()['callback_id']}/done"))
    # Part F: no mission here -> nearby areas, notify me
    c.post(f"{API}/admin/demo/reset")
    c.post(f"{API}/admin/demo/step/no_mission_here")
    rec("GET /workers/{worker_id}/missions/nearby", c.get(f"{API}/workers/w-am-salah/missions/nearby"))
    rec("POST /workers/{worker_id}/notify-when-available", c.post(
        f"{API}/workers/w-am-salah/notify-when-available", json={"area": "bab-souika", "until": "18:00"}))
    rec("GET /admin/notify-requests", c.get(f"{API}/admin/notify-requests"))
    # Collaborator platform (decision #67): profiles, AI parse, recommendations, order + DEMO deposit, end of mission
    # with photos, cash, Rafiq payment check (yes), payments, history, reports
    c.post(f"{API}/admin/demo/reset")
    c.post(f"{API}/admin/demo/step/morning")
    CO = "collab-plastique-ben-arous"
    rec("GET /collab/profiles", c.get(f"{API}/collab/profiles"))
    rec("GET /collab/profiles/{collab_id}", c.get(f"{API}/collab/profiles/{CO}"))
    rec("GET /collab/{collab_id}/available-supply", c.get(f"{API}/collab/{CO}/available-supply"))
    rec("POST /collab/ai/parse", c.post(f"{API}/collab/ai/parse", json={
        "text": "J'ai besoin de 500 kg de bouteilles PET avant vendredi", "kind": "need", "collab_id": CO}))
    rec("GET /collab/{collab_id}/recommendations", c.get(f"{API}/collab/collab-bois-manouba/recommendations",
                                                         params={"material": "wood", "kind": "waste", "kg": 300}))
    rec("POST /collab/{collab_id}/recommendations/{company_id}/use",
        c.post(f"{API}/collab/collab-bois-manouba/recommendations/demo-biochar-manouba/use"))
    rec("POST /collab/{collab_id}/estimate", c.post(f"{API}/collab/{CO}/estimate", json={
        "kind": "need", "material": "pet", "quantity": 100, "unit": "kg"}))
    o = c.post(f"{API}/collab/{CO}/orders", json={"kind": "need", "material": "pet", "quantity": 100, "unit": "kg",
                                                  "text": "J'ai besoin de 100 kg de bouteilles PET"})
    rec("POST /collab/{collab_id}/orders", o)
    oid = o.json()["order_id"]
    rec("POST /collab/orders/{order_id}/pay", c.post(f"{API}/collab/orders/{oid}/pay", json={"card_last4": "4242"}))
    rec("GET /collab/orders/{order_id}", c.get(f"{API}/collab/orders/{oid}"))
    rec("GET /collab/{collab_id}/orders", c.get(f"{API}/collab/{CO}/orders"))
    cmid = next(m["mission_id"] for m in c.get(f"{API}/collab/orders/{oid}").json()["missions"]
                if m["worker_id"] == "w-am-salah")
    c.post(f"{API}/missions/{cmid}/accept", json={"worker_id": "w-am-salah"})
    rec("GET /collab/{collab_id}/arriving", c.get(f"{API}/collab/{CO}/arriving", params={"worker_qr": "CARD-0001"}))
    photo = (ROOT / "backend/app/seed/sample_delivery.jpg").read_bytes()
    rec("POST /collab/{collab_id}/missions/{mission_id}/end", c.post(
        f"{API}/collab/{CO}/missions/{cmid}/end", data={"weights": json.dumps({"pet": 50}), "worker_qr": "CARD-0001"},
        files=[("photos", ("d.jpg", photo, "image/jpeg"))]))
    rec("POST /collab/{collab_id}/missions/{mission_id}/cash-paid", c.post(f"{API}/collab/{CO}/missions/{cmid}/cash-paid"))
    rec("POST /collab/missions/{mission_id}/payment-check", c.post(
        f"{API}/collab/missions/{cmid}/payment-check", json={"received": True, "via": "voice"}))
    rec("GET /collab/{collab_id}/payments", c.get(f"{API}/collab/{CO}/payments"))
    rec("GET /collab/{collab_id}/missions", c.get(f"{API}/collab/{CO}/missions"))
    rec("GET /collab/{collab_id}/reports/esg", c.get(f"{API}/collab/{CO}/reports/esg"))
    rec("GET /collab/{collab_id}/reports/esg.csv", c.get(f"{API}/collab/{CO}/reports/esg.csv"))
    rec("GET /collab/{collab_id}/reports/missions.csv", c.get(f"{API}/collab/{CO}/reports/missions.csv"))
    fx["POST /vision/detect"] = {"response": {"width": 320, "height": 240, "status": "ok", "detections": [
        {"label": "pet", "confidence": 0.6968, "box": [19, 40, 292, 145]},
        {"label": "pet", "confidence": 0.4385, "box": [208, 168, 242, 202]}]}, "status": 200}
    # game additions (decision #71): server info, progress, rewards, new week
    c.post(f"{API}/admin/demo/reset")
    si = c.get(f"{API}/server-info").json()
    fx["GET /server-info"] = {"response": {**si, "lan_ips": ["192.168.100.3", "192.168.1.29"], "port": 8000,
                                           "dashboard_url": "http://192.168.100.3:8000/dashboard/",
                                           "api_base": "http://192.168.100.3:8000/api/v1",
                                           "ws_url": "ws://192.168.100.3:8000/ws/neighbourhood/bab-souika",
                                           "collector_url": "http://192.168.100.3:8000/collector",
                                           "dashboard_urls": ["http://192.168.100.3:8000/dashboard/",
                                                              "http://192.168.1.29:8000/dashboard/"],
                                           "api_bases": ["http://192.168.100.3:8000/api/v1",
                                                         "http://192.168.1.29:8000/api/v1"]},
                              "status": 200}
    rec("GET /citizens/{citizen_id}/progress", c.get(f"{API}/citizens/cit-yasmine/progress"))
    rec("GET /neighbourhoods/{nb_id}/progress", c.get(f"{API}/neighbourhoods/bab-souika/progress"))
    rec("GET /rewards", c.get(f"{API}/rewards", params={"citizen_id": "cit-yasmine"}))
    rec("POST /citizens/{citizen_id}/redeem", c.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "data-1gb"}))
    c.post(f"{API}/admin/demo/step/boss_win")
    r = c.post(f"{API}/neighbourhoods/bab-souika/new-week")
    rec("POST /neighbourhoods/{nb_id}/new-week", r, [{"_room": "bab-souika", **{k: v for k, v in r.json().items()
                                                                                  if k != "previous"}}])
    # demo steps
    c.post(f"{API}/admin/demo/reset")
    rec("POST /admin/demo/step/{name}", c.post(f"{API}/admin/demo/step/morning"), note="example for name=morning")
    rec("POST /admin/demo/reset", c.post(f"{API}/admin/demo/reset"))
    fx["POST /vision/classify"] = {"response": CLASSIFY_SURE, "status": 200,
                                   "note": "status=sure example; see the unsure example below"}
    fx["GET /vision/status"] = {"response": {"yolo": "ok", "clip": {
        "engine": "clip-vit-b32-int8-onnx", "status": "ready", "reason": "", "warm_ms": 148, "timeout_s": 2.0,
        "switch": "auto"}}, "status": 200}

# keep only the last few audit lines / events small
fx["GET /admin/ws-events"]["response"] = fx["GET /admin/ws-events"]["response"][-5:]
FIXTURES_PATH.write_text(json.dumps(dict(sorted(fx.items())), indent=2, ensure_ascii=False), encoding="utf-8")
print(f"wrote {len(fx)} fixtures -> {FIXTURES_PATH}")
