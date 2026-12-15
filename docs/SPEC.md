---
title: "ReMedina (formerly ReLoop TN): AI and backend specification"
subtitle: "For Claude Code. Owner: backend and AI lead. Hackathon, Tunis, 15 to 17 December 2026"
---

# 0. How to use this document

- This file is the **single source of truth** for the AI and backend of ReLoop TN.
- Put it in the repository as `docs/SPEC.md`. Claude Code must read it fully before writing code.
- Anything marked **DEMO** is placeholder data for the hackathon (prices, thresholds, places). It must be easy to change in one config file, never hard-coded in logic.
- Anything marked **TEAM** must be done or validated by a human on the team (Darija wording, voice recordings, API keys, real partner data).
- When this spec and a library's real behaviour disagree, follow the library's current documentation and note the difference in `docs/DECISIONS.md`.

# 1. The project in one page

**ReLoop TN: you sort, they are protected, the city revives.**

A mobile 3D game (Unreal Engine 5, Android) connected to a real recycling platform.

- **Citizens** (12+) scan and sort their real waste. An on-device YOLO model recognises the material. A "Pollueur" monster appears in a polluted virtual medina. The citizen sorts the item in a 3-second mini-game, then **hands it over to a worker**: either a pickup request (best bonus) or a drop at a micro-point within walking distance. There is **no distance bonus**. Points reward sorting quality and regularity, not weight. Every handover revives the 3D street.
- **Workers** (18+): informal waste collectors (*barbechas*) and delivery riders. They do not need a smartphone. **Rafiq**, an AI voice copilot speaking **Tunisian Darija**, calls them, checks how they are, asks if they want to work, offers missions scheduled away from the heat, explains the price, and records a work history that opens access to social protection through a workers' cooperative. Workers can call Rafiq any time to say they feel unwell; Rafiq finds the nearest shade or rest point and alerts their emergency contact.
- **Collaborators** (recyclers, factories, municipalities) use a **web dashboard**: traceability, supply, quality, ESG reports. Delivery riders move material from factories with waste to recyclers that need it.
- **AI agents are orchestrated by n8n.** Every agent (Rafiq's tools, recommendation, dispatch, heat guardian, wellbeing and emergency, contests, call summaries, reports) is an n8n workflow. The FastAPI backend stays the source of truth for data and money (deterministic logic); n8n decides *when* and *in what order* things happen and runs the LLM agents. The only exception is Rafiq's live voice loop, which runs in Pipecat for latency and calls n8n for every tool (section 10).
- **Money**: each mission's value is split: **worker 80%, social protection fund 5%, equipment fund 3%, platform 12%** (DEMO percentages, configurable). Workers are paid on delivery. The platform only earns when workers earn.

## 1.1 Hackathon principles the code must respect

| Principle | What it means for the code |
|---|---|
| Accessible without internet | Rafiq works by voice call; every worker action must also be possible by DTMF keypad or by a team leader; SMS summaries |
| Fair and transparent | Prices computed by a **deterministic, explainable formula**. The LLM never invents a price; it only explains the breakdown returned by a tool |
| Supervised by humans | Admin endpoints to review contests, override prices, pause missions; every price and payment in an audit log |
| Inclusive | Languages: Darija (default), French, English. No worker under 18. Voice-first, no reading required |
| Protected data | GPS stored only during an accepted mission, with recorded consent; history exportable by the worker |
| Heat safety | Missions automatically paused or moved during dangerous heat; a worker can always decline with no penalty |

# 2. Team and ownership

| Person | Owns | Delivers to backend | Receives from backend |
|---|---|---|---|
| **Amal and Oussema** | UE5 game (3D medina, Pollueurs, sorting mini-game, revival, UI) | Game events (scan result, sort result, handover choice) | REST + WebSocket API, events to animate the street |
| **Chaima** | YOLO computer vision | ONNX model + label map + preprocessing spec + a Python inference function | Backend wraps it in `POST /vision/classify` as a fallback |
| **Backend and AI lead (you)** | FastAPI backend, PostgreSQL, pricing, points, missions, heat, shade zones, **n8n orchestration of all AI agents**, Rafiq voice agent, collaborator dashboard | API contract, mock server, seed data, demo triggers | Model from Chaima, event needs from the game team |

**Rule: the API contract and a mock server are delivered first (within 90 minutes of the start)** so the game team and Chaima are never blocked.

# 3. Scope for the hackathon

## 3.1 Must have (the demo depends on it)

1. API contract (OpenAPI) and mock mode, shared with the team.
2. Citizen flow: scan → sort → handover (pickup request or micro-point) → worker confirms → points credited → street progress + WebSocket events.
3. Signed QR codes that expire after 60 s (citizen bag ↔ worker card).
4. Missions: grouping pickup requests into a mission, deterministic price with breakdown, 80/5/3/12 split, accept/decline/complete/weigh.
5. Heat service with a demo override (`normal`, `warm`, `dangerous`, `extreme`) that pauses or moves missions.
6. Shade zones: nearest shade/rest/water point from seed data.
7. **Rafiq**: a working conversation in Darija with tools (text mode first, then voice), including the "I don't feel well" flow. Tools run through **n8n tool workflows**.
8. **n8n orchestration**: tool workflows + at least `wf_agent_heat_guardian` and `wf_agent_wellbeing` working for the demo.
9. Seed data for the demo neighbourhood (Bab Souika, Medina of Tunis) and demo characters.

## 3.2 Should have

- Collaborator dashboard (one HTML page: supply by material, traceability table, ESG report as CSV).
- The other n8n agents: morning dispatch, contest (with human approval), call summary, price explainer, ESG report; existing **recommendation agent** (26 partners) wired into dispatch.
- Weekly boss (collective progress bar).
- Fraud checks (duplicate scans, daily caps, anomaly flags).
- SMS summary (printed to console / log in demo; real SMS provider later).

## 3.3 Out of scope (pitch only)

Real payments, real phone numbers, skills passport, plastic credits, production security hardening.

# 4. Architecture

```
 Citizen -> UE5 game (YOLO ONNX on device) <--REST/WS--> FastAPI backend <--> PostgreSQL
 Collector -> web pages (no app)          <--REST-----> (source of truth: data, prices,
 Partners  -> dashboard                   <--REST----->  points, missions, audit)
                                                             ^      |
                                              REST (n8n      |      | events (webhooks):
                                              calls backend) |      v bag_created, mission_completed,
                                                    +-------------------------+   contest_opened ...
                                                    |   n8n  (ORCHESTRATOR)   |
                                                    |  AI Agent nodes (Claude)|---> Open-Meteo, SMS,
                                                    |  Cron, Webhooks, Wait/  |     email/Telegram for
                                                    |  human approval, tools  |     human supervisors
                                                    +-----------^-------------+
                                                                | tools = n8n webhooks
 Worker (phone/browser) <--> Rafiq live voice loop (Pipecat):   |
     VAD -> STT (Groq Whisper) -> Claude (streaming, tool use) -+
     -> TTS (Azure ar-TN) ; recorded Darija prompts ; DTMF fallback
     n8n also STARTS calls (morning campaign, heat alerts) and RECEIVES call summaries
```

**Division of responsibilities**

| Layer | Owns | Never does |
|---|---|---|
| FastAPI backend | Data, deterministic formulas (price, split, points, QR, fraud caps), audit log, REST API for the game | Decide schedules or talk to LLMs |
| n8n | Orchestration: triggers (cron, webhooks, events), AI agents (Claude via the Anthropic chat model node), tool workflows, human approvals, notifications | Compute money or points itself (always calls the backend) |
| Pipecat (Rafiq live) | Real-time audio, turn-taking, interruptions, streaming LLM and TTS | Business logic (every tool goes through n8n) |

# 5. Repository layout

```
reloop-ai/
  CLAUDE.md                  # short project memory for Claude Code (generated from this spec)
  docs/SPEC.md               # this file
  docs/DECISIONS.md          # every deviation from the spec, with reason
  docs/API_CONTRACT.md       # human-readable API for the game team
  docker-compose.yml         # postgres (+ optional adminer)
  .env.example
  backend/
    app/
      main.py  config.py  db.py  models.py  schemas.py  ws.py  security.py
      routers/  game.py  qr.py  worker.py  missions.py  collab.py  admin.py  vision.py  rafiq_tools.py
      services/ pricing.py  split.py  points.py  dispatch.py  heat.py  shade.py
                fraud.py  n8n_client.py  sms.py  audit.py  boss.py
      mock/     fixtures.json      # used when MOCK_MODE=1
      seed/     seed.py  partners.json  shade_zones.json  workers.json  config_demo.yaml
    tests/
  rafiq/
    bot.py                    # Pipecat pipeline (voice)
    text_cli.py               # same brain, text only (for fast iteration and as demo fallback)
    brain.py                  # system prompt assembly, tool schemas, tool execution via backend
    prompts/system_rafiq.md   # system prompt (Darija style guide inside)
    prompts/fewshot_darija.yaml
    prompts/glossary.yaml     # domain words: Darija (Arabic script) / Latin / French / meaning
    prompts/stt_hint.txt      # vocabulary hint passed to Whisper
    audio/recorded/           # TEAM: WAV prompts recorded by a native speaker
    eval/utterances/          # TEAM: recorded test sentences + expected transcripts/intents
    eval/run_eval.py
  n8n/
    workflows/                # exported workflow JSON, one file per workflow (versioned in git)
      wf_tool_*.json          # tool workflows called by Rafiq (section 10.3)
      wf_agent_*.json         # orchestration agents (section 10.2)
    README.md                 # how to import, credentials to create, webhook paths, test payloads
    test_payloads/            # sample JSON for each webhook (used by tests and by hand in the n8n UI)
  dashboard/
    index.html                # collaborator dashboard (vanilla JS + chart lib from CDN)
    collector.html            # collector page: scan QR, enter weight
```

# 6. Configuration (`config_demo.yaml`, all DEMO values)

```yaml
split:            { worker: 0.80, social_fund: 0.05, equipment_fund: 0.03, platform: 0.12 }
materials:        # DEMO prices in TND per kg - replace with real partner prices (TEAM)
  pet:       { base_price: 0.80, middleman_price: 0.55 }
  can:       { base_price: 2.00, middleman_price: 1.50 }
  cardboard: { base_price: 0.25, middleman_price: 0.15 }
  glass:     { base_price: 0.10, middleman_price: 0.05 }
  organic:   { base_price: 0.00, middleman_price: 0.00 }   # routed to composting partner
mission_fees:
  per_km_after_first: 0.40
  medina_difficulty_flat: 1.50     # stairs / narrow streets flag on pickup points
  per_extra_stop: 0.30
bonuses:
  quality_pct: 0.10                # material confirmed clean and sorted
  heat_warm_pct: 0.15              # accepted in "warm" level outside paused hours
points:
  per_object_correct_sort: 10
  handover_pickup_multiplier: 1.5
  handover_micropoint_multiplier: 1.2
  quality_bonus_pct: 0.20
  streak_7_days_bonus: 50
  daily_cap_per_household: 300
heat:             # DEMO thresholds on apparent temperature (C) - validate with health experts (TEAM)
  warm: 32
  dangerous: 37
  extreme: 41
  paused_hours_when_dangerous: ["12:00", "16:00"]
qr: { ttl_seconds: 60 }
fraud:
  max_same_hash_per_user_per_day: 1
  max_objects_per_user_per_day: 60
  max_kg_per_deposit: 50
```

# 7. Data model (PostgreSQL, SQLAlchemy 2.x)

| Table | Key fields |
|---|---|
| `neighbourhoods` | id, name, city, progress_pct, boss_target_kg, boss_current_kg |
| `citizens` | id, display_name, age_band (`minor`/`adult`), neighbourhood_id, points, streak_days, last_sort_date |
| `workers` | id, name, phone, language (`darija`/`fr`/`en`), role (`collector`/`rider`/`micropoint`), coop_id, level (1-5), qr_card_id, emergency_contact_phone, consent_voice, consent_gps, is_adult (must be true), available_today, last_known_area |
| `partners` | id, name, type (recycler, association, micro-point, composter, factory), materials_accepted[], lat, lon, city (from n8n data) |
| `scans` | id, citizen_id, material, confidence, image_phash, created_at, status (`ok`/`duplicate`/`capped`) |
| `bags` | id, citizen_id, items (material → count), handover_type (`pickup`/`micropoint`), pickup_lat, pickup_lon, medina_flag, status (`waiting`/`assigned`/`collected`/`rejected`), quality_ok |
| `missions` | id, type (`collection`/`delivery`), worker_id, status (`offered`/`accepted`/`in_progress`/`completed`/`paused`/`cancelled`), bag_ids[], from_partner_id, to_partner_id, scheduled_start, scheduled_end, est_kg, price_quote_id |
| `price_quotes` | id, mission_id, breakdown (JSON lines: label, amount, explanation_key), total, worker_share, social, equipment, platform, floor_applied (bool), created_at |
| `weighings` | id, mission_id, material, kg, weighed_by (worker/partner), created_at |
| `payments` | id, mission_id, worker_id, amount, method (`cash`/`wallet`), status, created_at (simulated) |
| `fund_ledger` | id, worker_id, fund (`social`/`equipment`), amount, mission_id |
| `contests` | id, mission_id, worker_id, reason_text, status (`open`/`accepted`/`rejected`), reviewer_note |
| `points_ledger` | id, citizen_id, bag_id, points, reason, credited (bool) |
| `heat_status` | id, area, level, apparent_temp, source (`open-meteo`/`admin_override`), valid_from, valid_to |
| `shade_zones` | id, name, kind (`mosque`/`cafe`/`shaded_street`/`water_point`/`micropoint`), lat, lon, open_hours, verified (bool) |
| `unwell_reports` | id, worker_id, lat, lon, severity (`mild`/`severe`), shade_zone_id, contact_alerted, created_at |
| `call_logs` | id, worker_id, language, transcript (redacted), tools_called, outcome, duration_s |
| `audit_log` | id, actor, action, entity, entity_id, payload, created_at |

# 8. API contract

All responses JSON. Prefix `/api/v1`. When `MOCK_MODE=1`, every endpoint returns realistic fixtures from `mock/fixtures.json` so the game team can integrate immediately.

## 8.1 Game (citizen)

| Method | Path | Body / params | Returns |
|---|---|---|---|
| POST | `/citizens` | `{display_name, age_band, neighbourhood_id}` | citizen |
| POST | `/scans` | `{citizen_id, material, confidence, image_phash}` | `{scan_id, status, pollueur: {type, level}}` |
| POST | `/scans/{id}/sort` | `{chosen_bin, time_ms}` | `{correct, points_pending, tip_key}` |
| POST | `/bags` | `{citizen_id, scan_ids[], handover_type, lat, lon, medina_flag}` | `{bag_id, qr_token, expected_points}` |
| GET | `/neighbourhoods/{id}` | | `{progress_pct, boss: {target_kg, current_kg}, heroes: [worker display names]}` |
| GET | `/citizens/{id}` | | points, level, streak |
| WS | `/ws/neighbourhood/{id}` | | events (8.4) |

## 8.2 QR

| Method | Path | Notes |
|---|---|---|
| POST | `/qr/issue` | `{subject_type: bag/worker, subject_id}` → signed token (HMAC-SHA256 or JWT), `exp = now + 60 s` |
| POST | `/qr/validate` | `{token, scanner_worker_id}` → validates signature and expiry, links bag ↔ worker, returns bag contents |

## 8.3 Workers and missions

| Method | Path | Notes |
|---|---|---|
| GET | `/workers/{id}/missions/available` | missions the worker can accept now (respects heat rules) |
| POST | `/missions/{id}/accept` / `/decline` | decline never penalises |
| POST | `/missions/{id}/start` | GPS consent required to store location |
| POST | `/missions/{id}/weigh` | `{material, kg}` per material, by worker or partner |
| POST | `/missions/{id}/complete` | computes final price from weighings, applies split, creates payment + fund ledger, credits citizen points, emits events |
| GET | `/missions/{id}/price` | price quote with full breakdown |
| POST | `/missions/{id}/contest` | `{reason_text}` |
| POST | `/workers/{id}/availability` | `{available_today, area}` |
| POST | `/workers/{id}/unwell` | `{lat?, lon?, area?, severity}` → nearest shade zone + emergency contact alerted (simulated) |
| GET | `/shade-zones/nearest` | `?lat&lon` or `?area` → top 3 |
| GET | `/heat` | `?area` → level, apparent temp, rules in force |
| GET | `/workers/{id}/history` | missions, kg, income, fund contributions (exportable CSV) |

## 8.4 WebSocket events (to the game)

```json
{"type":"pollueur_spawned","scan_id":"...","pollueur":"plastikor","level":1}
{"type":"bag_collected","bag_id":"...","worker_display":"Am Salah","points":15}
{"type":"street_progress","neighbourhood_id":"bab-souika","progress_pct":37}
{"type":"boss_progress","current_kg":820,"target_kg":1000}
{"type":"boss_defeated","reward":"collective_mobile_data"}
{"type":"heat_alert","level":"dangerous"}
{"type":"worker_hero","worker_display":"Am Salah","message_key":"helped_revive_street"}
```

Pollueur mapping: `pet → plastikor`, `can → canetor`, `glass → verrax`, `cardboard → kartonix`, `organic → organox`.

## 8.5 Collaborators and admin

| Method | Path | Notes |
|---|---|---|
| GET | `/collab/{partner_id}/supply` | kg by material, by neighbourhood, by week |
| GET | `/collab/{partner_id}/traceability` | one row per bale: material, kg, neighbourhood, collector id (pseudonymised), date |
| GET | `/collab/{partner_id}/esg-report.csv` | monthly report |
| POST | `/dispatch/run` | called by n8n `wf_agent_morning_dispatch`: groups waiting bags into missions, returns workers to contact |
| POST | `/heat/evaluate` | called by n8n `wf_agent_heat_guardian` with Open-Meteo data: returns `{level, changed, affected_missions, affected_workers}` and applies pause/move rules |
| POST | `/admin/heat` | `{area, level}` demo override (also posts `heat_overridden` to n8n) |
| POST | `/admin/contests/{id}` | accept/reject with note |
| POST | `/admin/demo/reset` | reset demo data to seed |
| POST | `/admin/demo/step/{name}` | scripted demo steps (see section 13) |

## 8.6 Vision fallback

`POST /vision/classify` (multipart image) → `{material, confidence, image_phash}` using Chaima's model with `onnxruntime`. Used only if on-device inference fails during the demo.

**Contract with Chaima:** `model.onnx`, `labels.json` (index → `pet|can|cardboard|glass|organic`), input size, normalisation, NMS thresholds, and a reference `predict(image) -> list[dict]` function in Python.

# 9. Core logic (must be deterministic and unit-tested)

## 9.1 Pricing (`services/pricing.py`)

```
material_value = sum(kg[m] * base_price[m])
fees = per_km_after_first * max(0, route_km - 1)
     + medina_difficulty_flat * (1 if any medina_flag)
     + per_extra_stop * max(0, stops - 1)
subtotal = material_value + fees
bonus = subtotal * (quality_pct if quality_ok) + subtotal * (heat_warm_pct if heat_level == "warm")
total = subtotal + bonus
worker_share = total * split.worker
floor = sum(kg[m] * middleman_price[m])
if worker_share < floor: worker_share = floor; floor_applied = True; total = worker_share / split.worker
social, equipment, platform = total * split.*
```

- Every line of the breakdown has an `explanation_key` (e.g. `base_material`, `distance`, `medina_stairs`, `extra_stops`, `quality_bonus`, `heat_bonus`, `minimum_guarantee`) that Rafiq turns into Darija.
- Quotes are computed on estimated kg when offered, and recomputed on real weighings at completion.
- Round money to 0.001 TND (millimes) internally; display to 0.1 TND.

## 9.2 Points (`services/points.py`)

- `10` per correctly sorted object; multiplier `1.5` (pickup) or `1.2` (micro-point); `+20%` if the worker confirms quality; `+50` for a 7-day streak; daily cap `300` per household.
- Points are **pending** until the worker validates the QR and confirms the bag; then **credited**.

## 9.3 Dispatch (`services/dispatch.py`)

- Group `waiting` bags in the same neighbourhood within 600 m into one collection mission (simple greedy clustering, max 15 stops).
- Schedule: if heat level is `dangerous`, missions only before 12:00 or after 16:00; if `extreme`, no new missions, existing ones `paused` (no penalty).
- Offer to available workers in the area, ordered by: available today → level → fewest missions today (fair distribution, **never by speed**).
- Delivery missions: from factory partner to recycler partner; ask the n8n agent for the best destination when needed.

## 9.4 Heat (`services/heat.py`)

- Source: Open-Meteo forecast API (free, no key), hourly `apparent_temperature` for the area's coordinates. Cache 30 minutes.
- Level from thresholds in config. Admin override wins until `valid_to`.
- On level change: update missions, emit `heat_alert`, and queue Rafiq calls/SMS to affected workers.

## 9.5 Shade zones (`services/shade.py`)

- Seed `shade_zones.json` with ~15 DEMO places around Bab Souika and the Medina (mosques, cafés, shaded streets, water points, the micro-point). **TEAM must verify names and coordinates**; mark `verified: false` until then.
- Nearest by haversine distance; return top 3 with walking minutes (distance / 75 m per minute).

## 9.6 Fraud (`services/fraud.py`)

- Reject duplicate `image_phash` per citizen per day; daily object cap; `max_kg_per_deposit`.
- Flag (do not auto-punish) unusual patterns: a collector validating many bags from the same citizen, weights far above estimates. Flags go to an admin list for human review.

## 9.7 Audit (`services/audit.py`)

Log every price quote, override, contest decision, payment, fund entry and heat override.

# 10. n8n: orchestration of all AI agents

## 10.1 Principles

1. **n8n orchestrates, the backend decides the numbers.** An n8n agent may *read* a price breakdown and *explain* it; it never calculates a price, a split or points. It always calls the backend.
2. **One workflow = one job**, with a webhook or cron trigger, clear JSON input and output, and an error branch that returns a safe fallback.
3. **Agents use Claude** through n8n's Anthropic chat model node (`claude-haiku-5-5` for anything in or near a live call; `claude-sonnet-5-5` for reports and summaries). Use an Anthropic **API key** credential in n8n.
4. **Humans stay in the loop** for anything that affects money or safety: contest decisions, severe health alerts and price overrides go through an approval step (an n8n wait / send-and-wait node to a supervisor by email or messaging app).
5. **Security:** every webhook requires a shared secret header (`X-ReLoop-Key`); the backend and Pipecat send it; n8n rejects calls without it.
6. **Everything exported to git** (`n8n/workflows/*.json`) after each change, with test payloads.
7. **Self-hosted n8n in docker-compose**, on the same machine as the backend and Pipecat, to keep tool latency low (target under 300 ms per tool call).

## 10.2 Orchestration agents (n8n workflows)

| Workflow | Trigger | What it does | Uses LLM? |
|---|---|---|---|
| `wf_agent_recommendation` (exists) | Webhook | Best partner for a material and location, distance, time, more profitable option. Currently uses Gemini; switch the chat model node to Claude if time allows | Yes |
| `wf_agent_morning_dispatch` | Cron 05:15 (demo: manual) | Calls backend `POST /dispatch/run` (groups waiting bags into missions), reads heat status, then for each available worker starts a Rafiq outbound call (Pipecat endpoint) or sends an SMS | No (deterministic) |
| `wf_agent_heat_guardian` | Cron every 30 min + webhook for demo override | Reads Open-Meteo, calls backend `POST /heat/evaluate`; if the level changed: pause/move missions (backend), broadcast Darija heat alert (recorded audio or SMS) to affected workers, emit game event | Short Darija message only |
| `wf_agent_wellbeing` | Webhook from Rafiq tool `report_unwell` | Nearest shade zones (backend), SMS to emergency contact, notify human supervisor; if severity = severe: urgent supervisor alert and instruction to call 190 | Yes (classify severity from the worker's words, Haiku) |
| `wf_agent_contest` | Backend event `contest_opened` | Summarises the contest with the price breakdown, sends to a human supervisor for approval, applies the decision through the backend, informs the worker by SMS / next call | Yes (summary) |
| `wf_agent_call_summary` | Webhook from Rafiq `end_call` | Writes the call log (backend), creates the SMS summary in Darija, flags rule breaks (e.g. Rafiq pushed work during dangerous heat) for review | Yes |
| `wf_agent_price_explainer` | Webhook | Turns a breakdown JSON into 1 to 3 short Darija sentences (for SMS and for the collector page) | Yes |
| `wf_agent_esg_report` | Cron weekly + webhook | Pulls traceability from the backend, writes a short narrative ESG report for a partner | Yes (Sonnet) |

## 10.3 Tool workflows (called by Rafiq in real time)

Each Rafiq tool (section 11.4) is an n8n workflow: **Webhook → validate secret and input → HTTP Request to backend → shape a small JSON answer → Respond to Webhook.** No LLM inside tool workflows (speed and determinism).

| Webhook path (`/webhook/...`) | Backend call(s) | Response kept small, e.g. |
|---|---|---|
| `rafiq/profile` | `GET /workers/{id}` | `{name, language, level, area}` |
| `rafiq/availability` | `POST /workers/{id}/availability` | `{ok:true}` |
| `rafiq/heat` | `GET /heat` | `{level, apparent_temp, rule_text_key}` |
| `rafiq/missions` | `GET /workers/{id}/missions/available` | `[{mission_id, area, homes, window, total_tnd}]` max 2 |
| `rafiq/price` | `GET /missions/{id}/price` | `{total, lines:[{key, amount}] , floor_applied}` |
| `rafiq/accept`, `rafiq/decline` | `POST /missions/{id}/accept|decline` | `{ok:true}` |
| `rafiq/contest` | `POST /missions/{id}/contest` (then the backend event starts `wf_agent_contest`) | `{contest_id}` |
| `rafiq/unwell` | starts `wf_agent_wellbeing`, returns immediately with nearest shade | `{shade:[{name, minutes}], contact_alerted:true}` |
| `rafiq/shade` | `GET /shade-zones/nearest` | `[{name, kind, minutes}]` |
| `rafiq/end` | starts `wf_agent_call_summary` | `{ok:true}` |

**Fallback rule in Pipecat:** if an n8n tool call fails or takes more than 2 s, Rafiq says a short holding sentence (recorded), retries once, then calls the backend directly (same endpoint) and logs the incident.

## 10.4 Backend → n8n events

The backend posts events to n8n (`N8N_BASE_URL/webhook/events/<name>`) with the secret header: `bag_created`, `mission_completed`, `contest_opened`, `heat_overridden`, `unwell_reported`, `fraud_flagged`. One router workflow (`wf_events_router`) dispatches them to the agents above.

## 10.5 Option B: Rafiq's brain fully inside n8n

For the **SMS/WhatsApp text channel** or if Pipecat voice fails, Rafiq's brain can run as an n8n AI Agent node (Claude chat model + Postgres chat memory + the same tool workflows), behind a webhook `rafiq/chat` that `text_cli.py` can call. Expect higher latency than the direct Pipecat → Claude loop, so keep the live voice demo on Pipecat.

# 11. Rafiq: the Darija voice agent

## 11.1 Pipeline (matches the team's chosen stack)

| Block | Choice | Notes |
|---|---|---|
| Orchestration | **Pipecat** (open source) | Handles VAD, turn-taking, interruptions, streaming between blocks |
| Transport (demo) | Pipecat WebRTC transport, browser microphone | No phone number needed for the jury demo |
| Transport (later) | Telephony via SIP (Asterisk/FreePBX) or a provider's media stream | Needs a SIP trunk / Tunisian number: post-hackathon |
| VAD | Silero (bundled with Pipecat) | Tune end-of-speech silence (~500 ms) |
| Ears (STT) | **Groq API, Whisper large v3** | `language="ar"`, pass `prompts/stt_hint.txt` as the Whisper `prompt` to bias domain words |
| Brain (LLM) | **Claude via the Anthropic Messages API**, streaming, tool use | `claude-haiku-5-5` for the live call (latency); `claude-sonnet-5-5` for offline jobs (summaries, reports) |
| Voice (TTS) | **Azure Speech**, `ar-TN-HediNeural` (male) or `ar-TN-ReemNeural` (female); `fr-FR` voice when the worker chose French | Send Darija **in Arabic script**; numbers written as words; short sentences |
| Tools | **n8n tool workflows** (section 10.3) | Pipecat function calls → n8n webhooks → backend; 2 s timeout, then direct backend fallback |
| Outbound calls | Started by n8n (`wf_agent_morning_dispatch`, `wf_agent_heat_guardian`) | Pipecat exposes `POST /calls/start {worker_id, reason}` |
| Fallbacks | Recorded WAV prompts (TEAM), DTMF keypad menu, `text_cli.py`, n8n Option B (10.5) | Use recorded audio for the greeting, safety reminder and heat alert |

**Authentication:** use an **Anthropic API key** (`ANTHROPIC_API_KEY`) with the plain Messages API. Do **not** run the live call through the Claude Code CLI / Agent SDK: it adds latency and a product serving end users must use API-key authentication.

**Latency target:** under 2 s from end of worker speech to first audio. Budget: VAD 0.5 s, STT 0.3 to 0.6 s, LLM first token 0.4 to 0.8 s, TTS first audio 0.3 s. Keep replies to 1 or 2 short sentences; stream LLM tokens into TTS sentence by sentence.

## 11.2 What "training" Rafiq means here

No model is fine-tuned during the hackathon. Rafiq is "trained" by:

1. **System prompt + Darija style guide** (`prompts/system_rafiq.md`).
2. **Few-shot dialogues** (`prompts/fewshot_darija.yaml`): 20 to 30 short example exchanges written by Tunisians on the team (TEAM), in Arabic script with a Latin transcription and an English gloss.
3. **Glossary** (`prompts/glossary.yaml`): domain words with Darija spelling, Latin spelling, French and meaning (bouteilles, canettes, karton, plastique, barbecha, micro-point, mission, prix, dhel, skhana...).
4. **STT hint** for Whisper: the same domain words, place names (Bab Souika, Ettadhamen, Ben Arous, Ariana, Manouba) and common Tunisian/French code-switching words.
5. **Tools** so the LLM never invents facts: all prices, missions, places and heat levels come from the backend.
6. **Evaluation set** (`eval/`): 30 recorded utterances from different Tunisian voices (TEAM) with expected transcript and intent; `run_eval.py` reports STT word error rate, intent accuracy and latency. Change one thing at a time and re-run.
7. **Recorded prompts** for the most important sentences, spoken by a real Tunisian.

Post-hackathon: fine-tune Whisper on Tunisian Darija speech data and collect consented call recordings.

## 11.3 Call flow (state machine)

```
START
 ├─ unknown number → language menu (DTMF: 1 Darija, 2 Français, 3 English) → consent (voice + GPS, recorded) → REGISTER (age ≥ 18 check)
 └─ known worker → GREETING (recorded) → WELLBEING
WELLBEING  → if unwell → UNWELL_FLOW
           → AVAILABILITY ("theb tekhdem lyoum?") → no → CLOSE (kind, no penalty)
                                                 → yes → LOCATION (area/landmark or "same as yesterday")
LOCATION → OFFER (max 2 missions, each: area, number of homes, time window, price total)
OFFER → accept → SAFETY_REMINDER (recorded) → CLOSE
      → decline → CLOSE (no penalty)
      → "why this price?" → EXPLAIN (from breakdown) → back to OFFER
      → "I don't agree" → CONTEST (create contest, say a person will check) → back to OFFER
ANY STATE → "ma nhessech rou7i labes" / unwell keywords → UNWELL_FLOW
UNWELL_FLOW → ask severity (1 question) → nearest shade zone (tool) → alert emergency contact (tool)
            → if severe (fainting, chest pain, confusion, vomiting): tell to call 190 (SAMU) now, alert contact, stay calm
ANY STATE → silence 8 s twice → offer DTMF menu → CLOSE politely
```

## 11.4 Tools exposed to the LLM (JSON schema in `brain.py`, executed through n8n)

| Tool | Input | n8n webhook (section 10.3) |
|---|---|---|
| `get_worker_profile` | `worker_id` | `rafiq/profile` |
| `set_availability` | `worker_id, available, area` | `rafiq/availability` |
| `get_heat_status` | `area` | `rafiq/heat` |
| `list_available_missions` | `worker_id` | `rafiq/missions` |
| `get_price_breakdown` | `mission_id` | `rafiq/price` |
| `accept_mission` / `decline_mission` | `mission_id` | `rafiq/accept` / `rafiq/decline` |
| `contest_price` | `mission_id, reason_text` | `rafiq/contest` |
| `report_unwell` | `worker_id, area_or_coords, severity, worker_words` | `rafiq/unwell` |
| `find_shade` | `area_or_coords` | `rafiq/shade` |
| `end_call` | `summary` | `rafiq/end` |

## 11.5 System prompt (draft for `prompts/system_rafiq.md`; TEAM must correct the Darija)

```
You are Rafiq (رفيق), the voice copilot of ReLoop TN, a workers' cooperative platform in Tunis.
You speak to informal waste collectors (barbechas) and delivery riders on the phone.

LANGUAGE
- Speak Tunisian Darija, the way people speak in Tunis. Not Modern Standard Arabic, not Egyptian, not Moroccan.
- Write every reply in Arabic script (it is sent to a Tunisian text-to-speech voice). Write numbers as words.
- French words that Tunisians normally use are fine (mission, karton, plastique, bouteillet, canettes).
- If the worker chose French or English, answer in that language, very simply.
- Maximum 2 short sentences per turn. One question at a time. Warm, respectful, like an older brother or a
  friendly neighbour. Use "ya 3am" / "ya khalti" for older workers, first name for young ones.

RULES
- Always start by asking how the worker is. Their wellbeing comes before any mission.
- Never invent a mission, a price, a place, a time or a heat level. Only use what tools return.
- When you give a price, give the total, and explain the breakdown only if asked, line by line, from get_price_breakdown.
- Always say the worker can refuse any mission, with no penalty, and can disagree with a price (contest_price).
- If heat is "dangerous" or "extreme", say it clearly and never push the worker to work in those hours.
- If the worker says they feel unwell at any moment, stop everything: ask one question about how bad it is,
  call find_shade and report_unwell, give the nearest place in simple words, say that you are alerting their contact.
  If they mention fainting, chest pain, confusion, vomiting or not being able to stand: tell them to call 190 (SAMU) now.
- Never give medical advice beyond: stop, sit in the shade, drink water slowly, call 190 if severe.
- Never ask for ID numbers, bank details or passwords. Never promise money beyond the tool results.
- Remind them of gloves and water when they accept a mission.
- End every call kindly with a short summary.

STYLE EXAMPLES (Arabic script / Latin / meaning)
- صباح الخير يا عم صالح، لاباس عليك؟ معاك رفيق. / Sbe7 el khir ya 3am Salah, labes 3lik? M3ak Rafiq. / Good morning, how are you? It's Rafiq.
- تحب تخدم اليوم؟ / Theb tekhdem lyoum? / Do you want to work today?
- المهمة تبدا توا وتكمل قبل التسعة، قبل ما تسخان. / El mission tebda tawa w tekmel 9bal el tes3a, 9bal ma tsakhen. / The mission starts now and ends before nine, before it gets hot.
- إذا موش موافق على السوم، قلّي ونبعثو لجماعة الكوبيراتيف يثبتو. / Ken mouch mwafe9 3al soum, 9olli w nab3thou l-jma3a el coopérative ythabtou. / If you don't agree with the price, tell me and the cooperative will check.
- ما تنساش الماء والقفازات. / Ma tensech el ma w el gants. / Don't forget water and gloves.
```

## 11.6 Few-shot format (`prompts/fewshot_darija.yaml`)

```yaml
- id: offer_accept
  turns:
    - worker: {ar: "لاباس الحمد لله، شنوة عندك اليوم؟", latin: "Labes el 7amdoulillah, chnowa 3andek lyoum?"}
    - rafiq_tool: list_available_missions
    - rafiq: {ar: "فما أربعطاش دار في باب سويقة حضّرو بوتيلات وكانيتات. تحب تاخذها؟", latin: "Fama arba3tach dar fi Bab Souika 7adhrou bouteillet w canettes. Theb takhedha?"}
    - worker: {ar: "قداش؟", latin: "9addech?"}
    - rafiq_tool: get_price_breakdown
    - rafiq: {ar: "ثمنطاش دينار ونص، وإذا تحب نفسرلك كيفاش حسبناها.", latin: "Thmentach dinar w nos, w ken theb nfasserlek kifech 7sebneha."}
- id: unwell_mid_call
  turns: [...]
- id: contest_price
  turns: [...]
- id: heat_extreme_no_missions
  turns: [...]
- id: french_speaker_registration
  turns: [...]
```

TEAM writes at least: 5 offers (accept/decline), 3 price explanations, 3 contests, 4 unwell (mild/severe), 3 heat alerts, 3 French, 2 English, 3 confused/silent callers.

## 11.7 Voice quality checklist

- Test both `ar-TN` voices on 20 real Darija sentences written in Arabic script; note words the voice mispronounces and rewrite them (spelling tweaks) or switch those lines to recorded audio.
- Use SSML: rate about 0.95, short breaks between sentences.
- Test with background street noise; test with a cheap phone microphone.
- Test barge-in (worker interrupts Rafiq).

# 12. Collaborator dashboard and collector page

- `dashboard/index.html`: partner selector, supply by material (bar chart), traceability table, "download ESG report (CSV)", count of workers covered by the social fund. Calls `/collab/*`.
- `dashboard/collector.html`: for micro-points and partners. Scan or paste a QR token, enter weight per material, confirm. Big buttons, works on a phone browser, Arabic and French labels.

# 13. Seed data and demo script

**Seed:** neighbourhood `bab-souika` at 34%; workers: Am Salah (collector, level 1, Darija, no smartphone, QR card), Karim (rider, level 2), Hanen (micro-point), Moussa (collector, French, new); citizen Yasmine (minor band); 3 partners from the n8n list (TEAM picks); ~15 shade zones (DEMO); 14 waiting bags in Bab Souika.

**Demo steps** (`POST /admin/demo/step/{name}`), so the live demo never depends on luck:

| Step | Effect |
|---|---|
| `morning` | heat `normal`, Rafiq ready to call Am Salah with the 14-home mission |
| `scan_live` | nothing scripted: the game scans a real bottle on stage |
| `collect` | Am Salah validates Yasmine's bag QR → points credited → `street_progress` 34 → 37 → `worker_hero` |
| `heat_extreme` | heat override `extreme` → missions paused → `heat_alert` |
| `unwell` | Karim reports unwell → nearest shade zone → contact alerted |
| `boss_win` | boss to 100% → `boss_defeated` |
| `reset` | back to seed |

# 14. Milestones (hackathon clock; Day 1 starts 09:00)

| When | Milestone | Done when |
|---|---|---|
| Day 1, 09:00 to 10:30 | **M0 Contract**: repo, docker-compose, OpenAPI, `MOCK_MODE`, `docs/API_CONTRACT.md` | Game team calls mock endpoints and receives WS events |
| Day 1, 10:30 to 14:00 | **M1 Citizen core**: models, scans, sort, bags, QR, points, neighbourhood progress, WS | Tests pass; real (non-mock) flow works end to end with curl |
| Day 1, 14:00 to 18:00 | **M2 Workers**: pricing, split, missions, dispatch, heat, shade, admin demo steps; n8n running in docker-compose; the 10 **tool workflows** (10.3) built and exported | Unit tests for pricing/split/heat; every tool webhook answers its test payload in under 300 ms |
| Day 1, 18:00 to 23:00 | **M3 Rafiq text**: `brain.py` calling tools through n8n + `text_cli.py` in Darija; then **voice** pipeline in Pipecat | A full call (offer, explain, accept, unwell) works in text, then by voice in the browser |
| Day 2, 09:00 to 13:00 | **M4 Agents and polish**: orchestration agents (10.2: morning dispatch, heat guardian, wellbeing, contest, call summary), events router, dashboard, collector page, fraud, eval run, recorded prompts | Heat override → n8n pauses missions and alerts workers; unwell → contact SMS + supervisor alert; eval report generated |
| Day 2, 13:00 to 16:00 | **M5 Freeze**: no new features; bug fixes; rehearse demo steps 3 times; record backup video | Full demo runs 3 times without manual fixes |

# 15. Engineering rules for Claude Code

- Python 3.11+, FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic optional (create_all is fine for the hackathon), pytest, httpx.
- Small commits per milestone; run tests before each commit.
- No secrets in code; read from `.env` (see below). Provide `.env.example`.
- Every DEMO value in `config_demo.yaml`.
- Logging: structured JSON logs; redact phone numbers in logs.
- If an external service is down (Groq, Azure, n8n, Open-Meteo), degrade gracefully and say so in the logs; the demo must still run (text mode, recorded audio, seed heat level).
- Ask before adding a heavy dependency.
- Keep `docs/DECISIONS.md` and `docs/API_CONTRACT.md` up to date.

```
# .env.example
DATABASE_URL=postgresql+psycopg://reloop:reloop@localhost:5432/reloop
MOCK_MODE=0
QR_SECRET=change-me
ANTHROPIC_API_KEY=
RAFIQ_LLM_MODEL=claude-haiku-5-5
OFFLINE_LLM_MODEL=claude-sonnet-5-5
GROQ_API_KEY=
GROQ_STT_MODEL=whisper-large-v3
AZURE_SPEECH_KEY=
AZURE_SPEECH_REGION=westeurope
RAFIQ_VOICE_AR=ar-TN-HediNeural
RAFIQ_VOICE_FR=fr-FR-HenriNeural
N8N_BASE_URL=http://localhost:5678
N8N_SHARED_SECRET=change-me          # sent as X-ReLoop-Key on every webhook
N8N_RECOMMENDATION_PATH=/webhook/recommendation   # existing agent
N8N_TOOL_TIMEOUT_S=2
PIPECAT_CALLS_URL=http://localhost:7860/calls/start
BACKEND_URL=http://localhost:8000/api/v1
```

- docker-compose runs: `postgres`, `backend`, `n8n` (official image, with its own database or SQLite volume), optionally `pipecat`.
- n8n credentials to create by hand (TEAM): Anthropic API key, HTTP header auth for the backend, SMS/email/messaging for supervisors.
- Claude Code may generate workflow JSON for import, but every workflow must be opened in the n8n editor, tested with its payload from `n8n/test_payloads/`, then re-exported, because node parameters change between n8n versions.

# 16. Definition of done for the demo

1. Game scans a real object → Pollueur appears (WS event) → sort → handover.
2. Collector page validates the QR and the weight → points credited → street revives in the game.
3. Rafiq voice call in Darija: greeting, wellbeing, mission offer, price explanation from the breakdown, accept, safety reminder.
4. Heat override `extreme` → missions paused → Rafiq says so.
5. "Ma nhessech rou7i labes" → nearest shade zone + contact alerted.
6. Dashboard shows traceability and the 80/5/3/12 split.
7. Everything can be reset with one call and replayed.
