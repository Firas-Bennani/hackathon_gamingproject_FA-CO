"""Generate docs/API_CONTRACT.md from backend/app/mock/fixtures.json (real recorded responses).

  .venv/Scripts/python scripts/gen_fixtures.py && .venv/Scripts/python scripts/gen_api_contract.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory
FX = json.loads((ROOT / "backend/app/mock/fixtures.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs/API_CONTRACT.md"
B = "http://localhost:8000/api/v1"

# (key, who uses it, short description, concrete path, request body or None, query string)
SECTIONS: list[tuple[str, list[tuple]]] = [
    ("1. Game (citizen) — Amal & Oussema", [
        ("POST /citizens", "game", "Create a player. `age_band`: `minor` | `adult`.", "/citizens",
         {"display_name": "Yasmine", "age_band": "minor", "neighbourhood_id": "bab-souika"}, ""),
        ("GET /citizens/{citizen_id}", "game", "Points (credited), pending points, level, streak.", "/citizens/cit-yasmine", None, ""),
        ("POST /scans", "game", "After on-device YOLO. `material`: `pet|can|cardboard|glass|organic`. "
         "`status`: `ok` | `duplicate` (same image_phash today) | `capped` (daily cap). `pollueur` is null unless ok. "
         "Also broadcasts `pollueur_spawned` on the WebSocket.", "/scans",
         {"citizen_id": "cit-yasmine", "material": "pet", "confidence": 0.93, "image_phash": "f0e1d2c3b4a59687"}, ""),
        ("POST /scans/{scan_id}/sort", "game", "Result of the 3-second mini-game. `chosen_bin` = material name of the bin. "
         "409 if the scan is duplicate/capped or already sorted.", "/scans/SCAN_ID/sort", {"chosen_bin": "pet", "time_ms": 1850}, ""),
        ("POST /bags", "game", "Handover. `handover_type`: `pickup` (needs lat/lon, x1.5 points) | `micropoint` (x1.2). "
         "Returns a QR token valid **60 s** (re-issue with `/qr/issue`). Points stay *pending* until a worker confirms.",
         "/bags", {"citizen_id": "cit-yasmine", "scan_ids": ["SCAN_ID"], "handover_type": "pickup", "lat": 36.8049,
                   "lon": 10.1687, "medina_flag": True}, ""),
        ("GET /bags/{bag_id}", "game", "Bag status: `waiting` → `assigned` → `collected`.", "/bags/BAG_ID", None, ""),
        ("GET /neighbourhoods/{nb_id}", "game", "Street progress %, weekly boss, heroes (workers who collected here).",
         "/neighbourhoods/bab-souika", None, ""),
        ("GET /server-info", "game settings screen", "**Added** (decision #70). Public, no secrets: the laptop LAN IPs and "
         "the URLs a phone on the same Wi-Fi must use. Example below with the demo laptop IPs.", "/server-info", None, ""),
        ("GET /citizens/{citizen_id}/progress", "game", "**Added** (decision #71). Individual points (credited, pending, "
         "this week, level) + collective neighbourhood points/level for the current week + boss progress.",
         "/citizens/cit-yasmine/progress", None, ""),
        ("GET /neighbourhoods/{nb_id}/progress", "game", "**Added** (decision #71). Collective points/level, week number, "
         "street progress, boss with `progress_pct`.", "/neighbourhoods/bab-souika/progress", None, ""),
        ("GET /rewards", "game", "**Added** (decision #71). DEMO rewards catalogue (`individual`: costs credited points; "
         "`collective`: free once per week per citizen after the boss is defeated). With `?citizen_id=` each item has "
         "`can_redeem` + `reason` (`not_enough_points` | `boss_not_defeated` | `already_claimed_this_week`).",
         "/rewards", None, "?citizen_id=cit-yasmine"),
        ("POST /citizens/{citizen_id}/redeem", "game", "**Added** (decision #71). Spend credited points on a reward; "
         "returns a DEMO voucher code. 409 with `reason` above (+ `needed`, `have`), 404 `reward_not_found`. Audited.",
         "/citizens/cit-yasmine/redeem", {"reward_id": "data-1gb"}, ""),
        ("POST /neighbourhoods/{nb_id}/new-week", "game / demo button", "**Added** (decision #71). New week: boss back to "
         "0 kg and not defeated, week number +1, weekly collective points restart. Optional body "
         "`{\"reset_street\": true}` also resets the street progress. Broadcasts `new_week`. Audited.",
         "/neighbourhoods/bab-souika/new-week", None, ""),
    ]),
    ("2. QR (bag ↔ worker card)", [
        ("POST /qr/issue", "game / collector page", "`subject_type`: `bag` | `worker`. Token = HMAC-SHA256, `exp` = now + 60 s.",
         "/qr/issue", {"subject_type": "bag", "subject_id": "bag-yasmine"}, ""),
        ("POST /qr/validate", "collector page", "Checks signature + expiry. Errors: 401 `qr_bad_signature`/`qr_bad_format`, "
         "**410 `qr_expired`**, 409 `already_collected`.", "/qr/validate", {"token": "QR_TOKEN", "scanner_worker_id": "w-am-salah"}, ""),
        ("POST /bags/{bag_id}/confirm", "collector page", "**Added** (see DECISIONS): after validate, the worker confirms "
         "(quality ok?) → points credited, events `bag_collected`, `street_progress`, `boss_progress`, `worker_hero`.",
         "/bags/BAG_ID/confirm", {"worker_id": "w-am-salah", "quality_ok": True}, ""),
    ]),
    ("3. Workers and missions", [
        ("GET /workers", "dashboard", "List workers (phones redacted).", "/workers", None, ""),
        ("GET /workers/{worker_id}", "Rafiq", "Worker profile.", "/workers/w-am-salah", None, ""),
        ("GET /workers/{worker_id}/missions/available", "Rafiq", "Missions the worker can accept now. Empty when heat is `extreme`; "
         "in `dangerous`, nothing scheduled 12:00–16:00.", "/workers/w-am-salah/missions/available", None, ""),
        ("GET /workers/{worker_id}/missions", "collector page", "Added: the worker's current missions "
         "(offered/accepted/in_progress/paused); `?include_completed=true` for all.", "/workers/w-am-salah/missions", None, ""),
        ("GET /missions/{mission_id}", "all", "Mission details. `window` is local Tunis time.", "/missions/MISSION_ID", None, ""),
        ("POST /missions/{mission_id}/accept", "Rafiq", "409 `heat_extreme_missions_paused` during extreme heat.",
         "/missions/MISSION_ID/accept", {"worker_id": "w-am-salah"}, ""),
        ("POST /missions/{mission_id}/decline", "Rafiq", "Never penalised (`penalty: 0`); mission goes back to the pool.",
         "/missions/MISSION_ID/decline", {"worker_id": "w-am-salah"}, ""),
        ("POST /missions/{mission_id}/start", "collector page", "GPS is stored only if the worker gave GPS consent.",
         "/missions/MISSION_ID/start", {"lat": 36.8046, "lon": 10.169}, ""),
        ("POST /missions/{mission_id}/weigh", "collector page / partner", "One call per material. 422 if kg > 50 (fraud cap).",
         "/missions/MISSION_ID/weigh", {"material": "pet", "kg": 8.4, "weighed_by": "partner"}, ""),
        ("POST /missions/{mission_id}/complete", "collector page", "Final price from weighings, 80/5/3/12 split, payment "
         "(simulated) + fund ledger, credits remaining bags' points, emits events.", "/missions/MISSION_ID/complete", {}, ""),
        ("GET /missions/{mission_id}/price", "Rafiq / collector page", "Latest quote (estimate, or final after completion). "
         "Each line has an `explanation_key`: `base_material`, `distance`, `medina_stairs`, `extra_stops`, `quality_bonus`, "
         "`heat_bonus`, `minimum_guarantee`.", "/missions/MISSION_ID/price", None, ""),
        ("POST /missions/{mission_id}/contest", "Rafiq", "Opens a contest for human review (n8n `contest_opened`).",
         "/missions/MISSION_ID/contest", {"reason_text": "The scale showed more"}, ""),
        ("POST /workers/{worker_id}/availability", "Rafiq", "", "/workers/w-am-salah/availability",
         {"available_today": True, "area": "bab-souika"}, ""),
        ("POST /workers/{worker_id}/unwell", "Rafiq", "`severity`: `mild` | `severe` (severe → `call_190: true`). "
         "Emergency contact alerted by (simulated) SMS.", "/workers/w-karim/unwell",
         {"area": "bab-souika", "severity": "mild", "worker_words": "ma nhessech rou7i labes"}, ""),
        ("GET /shade-zones/nearest", "Rafiq", "`?lat&lon` or `?area=bab-souika`. Top 3 with walking minutes (75 m/min).",
         "/shade-zones/nearest", None, "?lat=36.8046&lon=10.169"),
        ("GET /heat", "game / Rafiq", "Level `normal|warm|dangerous|extreme`, apparent temp, `source` "
         "(`offline`, `open-meteo`, `n8n`, `admin_override`, `demo`), rules in force.", "/heat", None, "?area=bab-souika"),
        ("GET /workers/{worker_id}/history", "worker / coop", "Add `?format=csv` for the export.",
         "/workers/w-am-salah/history", None, ""),
    ]),
    ("4. Collaborators (dashboard)", [
        ("GET /partners", "dashboard", "Partner selector. `todo: true` = placeholder partner.", "/partners", None, ""),
        ("GET /collab/{partner_id}/supply", "dashboard", "kg by material / neighbourhood / ISO week, workers covered by the "
         "social fund, money paid, split.", "/collab/partner-recycler-todo/supply", None, ""),
        ("GET /collab/{partner_id}/traceability", "dashboard", "One row per bale; collector pseudonymised (`C-xxxxxxxx`).",
         "/collab/partner-recycler-todo/traceability", None, ""),
        ("GET /collab/{partner_id}/esg-report.csv", "dashboard", "Monthly CSV (DEMO CO2 factors).",
         "/collab/partner-recycler-todo/esg-report.csv", None, ""),
    ]),
    ("5. Orchestration (n8n) and admin", [
        ("POST /dispatch/run", "n8n morning dispatch", "Groups waiting pickup bags (600 m, max 15 stops) into missions, "
         "assigns collectors fairly, returns workers to contact. Optional `deliveries` for factory → recycler missions.",
         "/dispatch/run", {"neighbourhood_id": "bab-souika"}, ""),
        ("POST /heat/evaluate", "n8n heat guardian", "Send Open-Meteo `apparent_temp` (or `hourly_apparent_temp`). "
         "Applies pause/move rules if the level changed. An active admin override wins.", "/heat/evaluate",
         {"area": "bab-souika", "apparent_temp": 38.2}, ""),
        ("POST /admin/heat", "demo / supervisor", "Override for `minutes` (default 180). Broadcasts `heat_alert`, posts "
         "`heat_overridden` to n8n.", "/admin/heat", {"area": "bab-souika", "level": "extreme"}, ""),
        ("GET /admin/contests", "supervisor", "", "/admin/contests", None, ""),
        ("POST /admin/contests/{contest_id}", "supervisor (via n8n approval)", "`decision`: `accepted|rejected`; "
         "optional `adjusted_kg` → the backend recomputes the price (+ extra payment if higher).",
         "/admin/contests/CONTEST_ID", {"decision": "rejected", "note": "Scale checked"}, ""),
        ("POST /admin/missions/{mission_id}/pause", "supervisor", "", "/admin/missions/MISSION_ID/pause", {}, ""),
        ("POST /admin/missions/{mission_id}/resume", "supervisor", "", "/admin/missions/MISSION_ID/resume", {}, ""),
        ("GET /admin/fraud-flags", "supervisor", "Flags for human review (never auto-punished).", "/admin/fraud-flags", None, ""),
        ("GET /admin/audit", "supervisor", "Every quote, payment, fund entry, override, contest decision.", "/admin/audit", None, "?limit=3"),
        ("GET /admin/sms-outbox", "demo", "Simulated SMS.", "/admin/sms-outbox", None, ""),
        ("GET /admin/n8n-events", "debug", "Events posted to n8n (or `noop` when N8N_BASE_URL is empty).", "/admin/n8n-events", None, ""),
        ("GET /admin/ws-events", "debug", "Last WebSocket events broadcast.", "/admin/ws-events", None, ""),
        ("POST /admin/demo/reset", "demo", "Back to seed data.", "/admin/demo/reset", {}, ""),
        ("POST /admin/demo/step/{name}", "demo", "`morning`, `scan_live`, `collect`, `heat_extreme`, `unwell`, `boss_win`, `reset`.",
         "/admin/demo/step/morning", {}, ""),
    ]),
    ("6. Rafiq tools (n8n tool workflows + direct fallback)", [
        ("GET /rafiq/tools", "n8n / Rafiq", "Tool names.", "/rafiq/tools", None, ""),
        ("POST /rafiq/tools/{tool}", "n8n / Rafiq", "Body = the tool input. Small JSON answers (spec §10.3). Business errors "
         "come back as `{\"ok\": false, \"error\": \"...\"}` with HTTP 200 so the LLM can explain them.",
         "/rafiq/tools/list_available_missions", {"worker_id": "w-am-salah"}, ""),
    ]),
    ("7. Vision fallback (Chaima)", [
        ("POST /vision/classify", "game (phone camera photo, JPEG multipart)", "multipart `image`. Chaima's YOLO "
         "(`pet_plastic` -> `pet`) + a local CLIP second opinion. `status` = `sure` (1 guess) | `unsure` (2 guesses: "
         "show 2 buttons) | `none` (nothing recognised). 503 `vision_model_missing` until Chaima's model is in "
         "`backend/vision_model/`. Budget < 3 s.", "/vision/classify", "MULTIPART", ""),
        ("GET /vision/status", "debug / demo check", "YOLO installed? CLIP second opinion state "
         "(`ready` | `loading` | `disabled` | `unavailable`, with the reason).", "/vision/status", None, ""),
        ("POST /vision/detect", "collaborator platform", "multipart `image`. Every detection with its box `[x1, y1, x2, y2]` "
         "(original pixels). Never fails: `status` = `ok` | `model_missing` | `bad_image` | `error`.",
         "/vision/detect", "MULTIPART", ""),
    ]),
    ("7b. Collaborator platform (decision #67, DEMO payments)", [
        ("GET /collab/profiles", "platform", "The collaborator profiles (switch at the top).", "/collab/profiles", None, ""),
        ("GET /collab/profiles/{collab_id}", "platform", "", "/collab/profiles/collab-plastique-ben-arous", None, ""),
        ("GET /collab/{collab_id}/available-supply", "platform (Supply)", "kg by material and neighbourhood from citizens' "
         "bags, incoming missions.", "/collab/collab-plastique-ben-arous/available-supply", None, ""),
        ("POST /collab/ai/parse", "platform (Create mission)", "'ReMedina AI reads it': DEMO dataset parser (no LLM). "
         "Returns material, quantity, unit, kg, deadline, worker type and, with `collab_id`, the estimate.",
         "/collab/ai/parse", {"text": "J'ai besoin de 500 kg de bouteilles PET avant vendredi", "kind": "need",
                              "collab_id": "collab-plastique-ben-arous"}, ""),
        ("POST /collab/{collab_id}/estimate", "platform", "Estimate of an edited order. Creates nothing.",
         "/collab/collab-plastique-ben-arous/estimate", {"kind": "need", "material": "pet", "quantity": 100, "unit": "kg"}, ""),
        ("GET /collab/{collab_id}/recommendations", "platform (Collaborators)", "Top 3 companies (fictional DEMO dataset) "
         "with a one-line `reason_key`. `kind=waste`: who buys; `kind=need`: who sells.",
         "/collab/collab-bois-manouba/recommendations", None, "?material=wood&kind=waste&kg=300"),
        ("POST /collab/{collab_id}/recommendations/{company_id}/use", "platform", "Use as destination / source.",
         "/collab/collab-bois-manouba/recommendations/demo-biochar-manouba/use", {}, ""),
        ("POST /collab/{collab_id}/orders", "platform", "Create a need (buyer) or declare waste (seller, needs "
         "`to_partner_id`). Status `awaiting_payment`.", "/collab/collab-plastique-ben-arous/orders",
         {"kind": "need", "material": "pet", "quantity": 100, "unit": "kg"}, ""),
        ("POST /collab/orders/{order_id}/pay", "platform (DEMO checkout)", "Deposit = full estimate; 20% ReMedina, 80% "
         "held per mission. Missions are offered like any mission.", "/collab/orders/ORDER_ID/pay", {"card_last4": "4242"}, ""),
        ("GET /collab/orders/{order_id}", "platform", "", "/collab/orders/ORDER_ID", None, ""),
        ("GET /collab/{collab_id}/orders", "platform", "", "/collab/collab-plastique-ben-arous/orders", None, ""),
        ("GET /collab/{collab_id}/arriving", "platform (End of mission)", "Accepted / in-progress missions; "
         "`worker_qr` = card id or QR token.", "/collab/collab-plastique-ben-arous/arriving", None, "?worker_qr=CARD-0001"),
        ("POST /collab/{collab_id}/missions/{mission_id}/end", "platform (End of mission)", "multipart `weights` (JSON) + "
         "`photos` (several) + optional `worker_qr`. AI count with boxes; `delivered_verified` or `needs_review`; "
         "`amount_to_pay` IN CASH.", "/collab/collab-plastique-ben-arous/missions/MISSION_ID/end", "MULTIPART", ""),
        ("POST /collab/{collab_id}/missions/{mission_id}/cash-paid", "platform", "'I paid the worker in cash' -> payout "
         "recorded + Rafiq `payment_check` call (n8n `events/payment_check`, direct Pipecat fallback).",
         "/collab/collab-plastique-ben-arous/missions/MISSION_ID/cash-paid", {}, ""),
        ("POST /collab/missions/{mission_id}/payment-check", "Rafiq / dashboard demo", "Worker's answer. `received=true` "
         "-> hold released; `false` -> `payment_dispute`, the hold pays the worker via the micro-point, urgent alert. "
         "Rafiq uses the tool `confirm_cash_received` (same logic).", "/collab/missions/MISSION_ID/payment-check",
         {"received": True, "via": "voice"}, ""),
        ("GET /collab/{collab_id}/payments", "platform (Payments)", "Deposits, 20%, held, cash paid, released, disputes.",
         "/collab/collab-plastique-ben-arous/payments", None, ""),
        ("GET /collab/{collab_id}/missions", "platform (History)", "Filters `status`, `material`, `date_from`, `date_to`.",
         "/collab/collab-plastique-ben-arous/missions", None, ""),
        ("GET /collab/{collab_id}/reports/esg", "platform (Reports)", "kg by material, CO2e avoided with the formula.",
         "/collab/collab-plastique-ben-arous/reports/esg", None, ""),
        ("GET /collab/{collab_id}/reports/esg.csv", "platform", "", "/collab/collab-plastique-ben-arous/reports/esg.csv", None, ""),
        ("GET /collab/{collab_id}/reports/missions.csv", "platform", "",
         "/collab/collab-plastique-ben-arous/reports/missions.csv", None, ""),
    ]),
]

WS_EVENTS = [
    ("pollueur_spawned", "after `POST /scans` (status ok)", {"type": "pollueur_spawned", "scan_id": "scan_0a1b2c3d4e", "pollueur": "plastikor", "level": 1}),
    ("bag_collected", "worker confirmed a bag", {"type": "bag_collected", "bag_id": "bag-yasmine", "worker_display": "Am Salah", "points": 54}),
    ("street_progress", "after each collected bag (+3 % DEMO)", {"type": "street_progress", "neighbourhood_id": "bab-souika", "progress_pct": 37}),
    ("boss_progress", "kg added to the weekly boss", {"type": "boss_progress", "current_kg": 820.84, "target_kg": 1000}),
    ("boss_defeated", "boss reaches 100 % (once)", {"type": "boss_defeated", "reward": "collective_mobile_data"}),
    ("new_week", "after `POST /neighbourhoods/{nb_id}/new-week` (added, decision #71)", {"type": "new_week", "neighbourhood_id": "bab-souika", "week_no": 2, "boss": {"target_kg": 1000.0, "current_kg": 0.0, "defeated": False, "progress_pct": 0.0}, "progress_pct": 37.0}),
    ("heat_alert", "heat level changed (sent to EVERY neighbourhood socket)", {"type": "heat_alert", "level": "extreme", "area": "bab-souika"}),
    ("worker_hero", "after a collected bag", {"type": "worker_hero", "worker_display": "Am Salah", "message_key": "helped_revive_street"}),
    ("hello", "first message after connecting (extra)", {"type": "hello", "neighbourhood_id": "bab-souika", "mock_mode": False}),
    ("pong", "reply to the text message `ping` (extra, keep-alive)", {"type": "pong"}),
]


def j(x) -> str:
    return json.dumps(x, indent=2, ensure_ascii=False)



CLASSIFY_UNSURE = {"material": "can", "confidence": 0.4514, "image_phash": "050509190e70454e", "status": "unsure",
                   "guesses": [{"material": "can", "confidence": 0.4514, "source": "yolo+clip"},
                               {"material": "cardboard", "confidence": 0.3775, "source": "clip"}],
                   "unsure_reasons": ["low_confidence_class", "models_disagree"], "count_mode": "weight_only",
                   "model_label": "can", "detections": 1,
                   "second_opinion": {"engine": "clip", "status": "ok", "ms": 127, "reason": "",
                                      "probs": {"pet": 0.0899, "can": 0.0888, "glass": 0.0177, "cardboard": 0.755,
                                                "organic": 0.0211}},
                   "elapsed_ms": 808}
EXTRA = {"POST /vision/classify": (
    "\nUnsure example (crushed cardboard: YOLO says `can` 0.81, CLIP says cardboard): show 2 buttons, "
    "`guesses[0]` / `guesses[1]`, and send the chosen material to `POST /scans`.\n```json\n"
    + json.dumps(CLASSIFY_UNSURE, indent=2) + "\n```\n"
    "\nFields added Dec 16 (Workstream D, additions only; `material`, `confidence`, `image_phash` unchanged):\n\n"
    "| field | meaning |\n|---|---|\n"
    "| `status` | `sure` \\| `unsure` \\| `none`. `material`/`confidence` = `guesses[0]` (null/0.0 when `none`) |\n"
    "| `guesses` | `[{material, confidence, source}]`: 1 when sure, 2 when unsure, 0 when none. `source` = "
    "`yolo` \\| `clip` \\| `yolo+clip` \\| `confusion` (usual look-alike, confidence 0) |\n"
    "| `unsure_reasons` | `low_confidence` (YOLO top < 0.50), `no_detection`, `low_confidence_class` (cardboard or "
    "paper is a candidate: YOLO mAP50 0.04 on cardboard), `models_disagree` (CLIP >= 0.5 on another material) |\n"
    "| `count_mode` | `items` \\| `weight_only`. Cardboard and every unsure answer: weight only (no per-item "
    "count), like delivery verification (`collab.vision_low_confidence`) |\n"
    "| `model_label` | Chaima's raw class of the best box (`pet_plastic`, `can`, ...) or null |\n"
    "| `detections` | number of YOLO boxes |\n"
    "| `second_opinion` | `{engine: \"clip\", status: ok\\|disabled\\|unavailable\\|loading\\|timeout\\|error, ms, "
    "reason, probs?}`. Paper counts as cardboard. Not `ok` -> YOLO-only rule |\n"
    "| `elapsed_ms` | server time for the request |\n")}


def main() -> None:
    L = []
    w = L.append
    w("# ReMedina — API contract (for the game team)\n")
    w("> Generated by `scripts/gen_api_contract.py` from **real recorded responses** (`backend/app/mock/fixtures.json`). "
      "Ids in examples (`scan_…`, `mis_…`, `bag_…`) are random per run; seed ids (`bab-souika`, `cit-yasmine`, `bag-yasmine`, "
      "`w-am-salah`, `w-karim`, `w-hanen`, `w-moussa`, `partner-recycler-todo`) are stable.\n")
    w("**The contract is frozen.** Any change will be listed in `MORNING_REPORT.md` / announced to the team.\n")
    w("## 0. Run it\n")
    w("```bash\n# Windows, from the repo root (no Docker needed: SQLite + auto-seed)\npython -m venv .venv\n"
      ".venv\\Scripts\\pip install -r backend\\requirements.txt\n"
      ".venv\\Scripts\\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000\n\n"
      "# Mock mode: every endpoint returns the fixture below, whatever you send (PowerShell)\n"
      "$env:MOCK_MODE=\"1\"; .venv\\Scripts\\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000\n```\n")
    w("- Base URL: `http://<laptop-ip>:8000/api/v1` (phone and laptop on the same Wi-Fi; use `--host 0.0.0.0`).\n"
      "- Interactive docs (try every call): `http://localhost:8000/docs` — OpenAPI JSON: `/openapi.json`.\n"
      "- WebSocket: `ws://<laptop-ip>:8000/api/v1/ws/neighbourhood/bab-souika` (also without `/api/v1`).\n"
      "- All bodies are JSON (`Content-Type: application/json`). Errors: HTTP 4xx with `{\"detail\": {\"error\": \"code\", ...}}` "
      "(validation errors use FastAPI's standard 422 format).\n"
      "- Mock mode: responses carry the header `X-ReMedina-Mock: 1`; POSTs that would emit events also broadcast the sample "
      "WebSocket events, so you can test animations. The mock `qr_token` cannot be validated.\n"
      "- Reset the demo world any time: `curl -X POST " + B + "/admin/demo/reset`.\n")
    w("### Typical game flow\n")
    w("1. `POST /citizens` (once) → keep `citizen_id`.\n2. Open the WebSocket for the neighbourhood.\n"
      "3. YOLO result → `POST /scans` → spawn the Pollueur (`pollueur.type`, or the `pollueur_spawned` event).\n"
      "4. Mini-game → `POST /scans/{scan_id}/sort`.\n5. Handover → `POST /bags` with the scan ids → show the QR (`qr_token`, 60 s; "
      "refresh with `POST /qr/issue`).\n6. Worker validates → you receive `bag_collected`, `street_progress`, `boss_progress`, "
      "`worker_hero` → revive the street.\n7. `GET /citizens/{id}` and `GET /neighbourhoods/{id}` to refresh the UI.\n")
    w("Pollueur mapping: `pet → plastikor`, `can → canetor`, `glass → verrax`, `cardboard → kartonix`, `organic → organox`.\n")
    for title, eps in SECTIONS:
        w(f"\n## {title}\n")
        for key, who, desc, path, body, qs in eps:
            method = key.split(" ")[0]
            w(f"\n### `{key}`\n")
            w(f"*Used by:* {who}. {desc}\n")
            if body == "MULTIPART" and path.endswith("/end"):
                curl = (f'curl -X POST "{B}{path}" -F \'weights={{"pet": 50}}\' -F "worker_qr=CARD-0001" '
                        f'-F "photos=@photo1.jpg" -F "photos=@photo2.jpg"')
            elif body == "MULTIPART":
                curl = f'curl -X POST "{B}{path}" -F "image=@bottle.jpg"'
            elif method == "GET":
                curl = f'curl "{B}{path}{qs}"'
            elif body:
                curl = f"curl -X POST \"{B}{path}\" -H \"Content-Type: application/json\" \\\n  -d '{json.dumps(body, ensure_ascii=False)}'"
            else:
                curl = f'curl -X POST "{B}{path}"'
            w(f"```bash\n{curl}\n```\n")
            fx = FX.get(key)
            if fx is None:
                w("_(no fixture)_\n")
            elif "text" in fx:
                w(f"Response (`text/csv`):\n```csv\n{fx['text'].strip()}\n```\n")
            else:
                w(f"Response (HTTP {fx.get('status', 200)}):\n```json\n{j(fx['response'])}\n```\n")
            if fx and fx.get("note"):
                w(f"_Note: {fx['note']}_\n")
            if key in EXTRA:
                w(EXTRA[key])
    w("\n### Rafiq tools — every tool\n")
    w("| tool | input | answer |\n|---|---|---|\n")
    tools = [
        ("get_worker_profile", {"worker_id": "w-am-salah"}, '{worker_id, name, language, level, area, role, available_today}'),
        ("set_availability", {"worker_id": "w-am-salah", "available": True, "area": "bab-souika"}, '{ok, available_today, area}'),
        ("get_heat_status", {"area": "bab-souika"}, '{level, apparent_temp, rule_text_key, paused_hours}'),
        ("list_available_missions", {"worker_id": "w-am-salah"}, '{heat_level, missions:[{mission_id, area, homes, window, total_tnd}] (max 2)}'),
        ("get_price_breakdown", {"mission_id": "MISSION_ID"}, '{mission_id, total, worker_share, lines:[{key, amount}], floor_applied, kind}'),
        ("accept_mission", {"mission_id": "MISSION_ID", "worker_id": "w-am-salah"}, '{ok, mission_id, window}'),
        ("decline_mission", {"mission_id": "MISSION_ID", "worker_id": "w-am-salah"}, '{ok, penalty:0}'),
        ("contest_price", {"mission_id": "MISSION_ID", "worker_id": "w-am-salah", "reason_text": "..."}, '{contest_id}'),
        ("report_unwell", {"worker_id": "w-karim", "area_or_coords": "bab-souika", "severity": "mild", "worker_words": "..."},
         '{shade:[{name, minutes}], contact_alerted, call_190, report_id}'),
        ("find_shade", {"area_or_coords": "36.8046,10.169"}, '{zones:[{name, kind, minutes}]}'),
        ("end_call", {"worker_id": "w-am-salah", "summary": "...", "outcome": "accepted"}, '{ok, call_log_id}'),
    ]
    for name, inp, ans in tools:
        w(f"| `{name}` | `{json.dumps(inp, ensure_ascii=False)}` | `{ans}` |\n")
    w("\n## 8. WebSocket events (`/api/v1/ws/neighbourhood/{id}`)\n")
    w("Connect, then read JSON text frames. Send the text `ping` to get `{\"type\":\"pong\"}`. "
      "`heat_alert` goes to every socket; all others go to the neighbourhood's sockets.\n")
    w("```python\nimport asyncio, websockets\nasync def main():\n    async with websockets.connect('ws://localhost:8000/api/v1/ws/neighbourhood/bab-souika') as ws:\n"
      "        while True:\n            print(await ws.recv())\nasyncio.run(main())\n```\n")
    w("Trigger events without the game: `curl -X POST " + B + "/admin/demo/step/collect` (bag_collected, street_progress, "
      "boss_progress, worker_hero), `.../step/heat_extreme` (heat_alert), `.../step/boss_win` (boss_defeated).\n")
    for name, when, ex in WS_EVENTS:
        w(f"\n### `{name}` — {when}\n```json\n{json.dumps(ex, ensure_ascii=False)}\n```\n")
    w("\n## 9. Changelog\n- v0.1.0 (Dec 15, overnight): first version.\n"
      "- Dec 16: collaborator platform (section 7b), `POST /vision/detect`, Rafiq tool `confirm_cash_received`, mission "
      "status `payment_dispute`, `collab_order_id` in mission objects, demo steps `collab_publish_need`, "
      "`collab_end_of_mission`, `payment_check_yes`, `payment_check_no`. Additions only; game endpoints unchanged.\n"
      "- Dec 16 (Workstream D): `POST /vision/classify` adds `status` (sure/unsure/none), `guesses`, "
      "`unsure_reasons`, `count_mode`, `model_label`, `detections`, `second_opinion`, `elapsed_ms` (CLIP second "
      "opinion, cardboard/unsure counted by weight only); new `GET /vision/status`. Additions only.\n")
    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
