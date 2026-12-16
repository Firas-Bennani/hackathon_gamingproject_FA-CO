> **Everything is submitted on GitHub:** https://github.com/Firas-Bennani/hackathon_gamingproject_FA-CO/tree/integration
> (branch `integration`: Unity game, backend, Rafiq, n8n, collaborator platform, docs and this submission folder).

# ReMedina — Game Design Document

Hackathon, Tunis, 15–17 December 2026. Tagline: **"You sort, they are protected, the medina revives."**

> Status legend: **Built** = in the repository and play-tested in the Unity editor or run with tests; **Not built yet** = to do before the jury; **Planned** = pitch / post-hackathon. Game: Unity 6 (6000.7), URP, code in `game/Assets/ReMedina` (branch `game-integration`), on top of Amal's medina (`Assets/ReLoopTN`, `Assets/Dev2`). Play-test screenshots: `submission/screenshots/game/`.

---

## 1. Vision and pitch

Tunis produces waste faster than it is collected. The people who actually recover it, the informal collectors (*barbechas*), work in the heat, without protection, and sell to middlemen at prices they cannot check.

ReMedina links three people:

1. **The citizen** plays a mobile 3D game set in a polluted Tunis medina. Every real piece of waste they scan and sort with the phone camera hits a monster ("Pollueur") and, once handed over to a real worker, revives the virtual street.
2. **The worker** does not need a smartphone or to read. **Rafiq**, a voice copilot speaking Tunisian Darija, calls them, offers missions scheduled away from the heat, explains the price line by line, checks they were paid, and gets help when they feel unwell.
3. **The collaborator** (recycler, factory, municipality) orders sorted material on a web platform, pays a guaranteed price, and receives traceable, counted deliveries.

The game is the hook; the fair, explainable pay and the heat protection of workers are the point.

## 2. Player roles

| Role | Interface | What they do | Status |
|---|---|---|---|
| **Citizen** (12+), female or male avatar | Game (Android target; Windows build as fallback) | Scan, sort, hand over real waste; fight Pollueurs; weekly boss; partner rewards | Built (S1–S7) |
| **Worker** (18+), female or male avatar, equal prominence | Real life: voice call with Rafiq (no app). In game: `W_WorkerMode` | Real life: accept missions, collect, deliver, get paid in cash the same day. In game: collect waste in the medina and sort it | Built (Rafiq text + voice, backend, `W_WorkerMode`) |
| **Collaborator** | Web platform `/dashboard/` (FR / EN / AR, right-to-left); S1 card opens it | Order material, pay the estimate, declare end of mission with photos, pay the worker in cash | Built |
| Supervisor (cooperative) | Admin endpoints + alerts list | Reviews contests, disputes, health alerts, callbacks | Built (API), no dedicated UI |

Equal treatment by design: the avatar choice is cosmetic. The price formula has no gender, age or speed input (missions are offered by availability, level and fewest missions today, never by speed).

## 3. Game scenes (S1–S7)

The game talks to the backend through `Core/ReMedinaApi` (UnityWebRequest, 8 s timeout, 20 s for images; WebSocket + 2 s polling for events). The **server URL** is set in the **settings gear** (top right, with a connection test). If the server cannot be reached, the game keeps going: points are saved locally, bags get a local id, and a toast says "Offline — saved locally".

| Scene | Status |
|---|---|
| S1 `S1_RoleSelect` | Built, play-tested |
| `W_WorkerMode` | Built, play-tested |
| S2 `S2_Intro` | Built, play-tested |
| S3 `S3_Neighbourhood` | Built, play-tested against the live backend |
| S4 `S4_Villain` | Built, play-tested |
| S5 `S5_Boss` | Built, play-tested (boss weakened 41 % by 820/1000 kg) |
| S6 `S6_Victory` | Built, play-tested |
| S7 `S7_Rewards` | Built, play-tested (live `/rewards`, redeem, New week) |

### 3.1 S1 — Choose role
Three cards: **Citizen**, **Worker** and **Collaborator**. Citizen and Worker each offer a female and a male avatar with equal prominence. **Collaborator** opens the web platform (`/dashboard/` on the configured server). Worker goes to `W_WorkerMode`.

### 3.2 W_WorkerMode — the worker's side
The chosen worker avatar walks Amal's medina, collects waste with her pickup system and sorts it with her sorting mini-game: +10 points per pickup, +15 per item in the right bin (local points). It shows the worker's side of the story; real workers use Rafiq by phone.

### 3.3 S2 — Intro animation (~26 s, skippable)
- Polluted medina fly-through: black smoke over Bab Bhar square, litter in every street, dead fish on the shore, a grey sky, with captions.
- The citizen is at home on the phone. A **12 s ad** plays on the phone screen:
  > "You don't have to be a superhero to make a difference. Just an active, responsible citizen."
- The citizen stands up → S3.

### 3.4 S3 — Neighbourhood and missions
- HUD: **player level** (individual points) and **neighbourhood collective level** (`GET /citizens/{id}/progress`: individual + collective, with boss progress).
- Mission **"Waste collection"**, a checklist:
  - **T1 Scan the waste with the phone camera.** The photo goes to `POST /vision/classify`: Chaima's YOLO11s plus a CLIP second opinion (§5.5). `sure` → the matching Pollueur appears (e.g. Plastikor for PET). `unsure` → **"Which one is it? A or B?"** with 2 buttons (the 2 best guesses, e.g. cardboard or organic). `none` → retake the photo.
  - **T2 Selfie with the waste + phone GPS** → `POST /scans` then `POST /bags`. The bag becomes a real **mission for workers** at the next dispatch (deterministic price). The backend tells n8n (`events/bag_created`).
  - **T3 Walk to the virtual collection point**: Amal's MicroPoint on Rue Zitouna, about 46 m away, with a waypoint arrow and a beacon.
  - **T4 Drop the item in the right bin.** A wrong bin gives feedback and you try again.
- Rewards:
  - In game: +10 game points per task.
  - Backend: real points (10 per correct sort, ×1.5 pickup or ×1.2 micro-point, +20 % quality, +50 for a 7-day streak, daily cap 300). They stay pending until a worker confirms the bag with a signed QR code that expires after 60 s.
  - Collective: street progress +3 % per collected bag, plus the kg that feed the boss.

### 3.5 S4 — Villain encounter (90 s)
- Sort **3 items** (PET, cans, cardboard) into tinted bins against a **90 s timer**; a wrong bin costs 5 s.
- **Exactly 2 evil spirits** (Plastikor + Canetor) with health bars. Each attacks rarely, every **6–8 s** (5 damage, a dodgeable glob). Every 11–15 s one spirit tips a sorted item back out.
- The player can hit them with the **attack button**. Win bonus = 60 + 40 per spirit defeated + seconds left. Losing costs nothing real.

### 3.6 S5 — End-of-week final boss
- **Shop** before the fight, paid with **individual points first, then neighbourhood points**:
  - sword: 60, or 120 for level 2;
  - special: 80, hits through the boss's guard at 50 %;
  - shield: 50.
  - Gear is kept for the week, so a retry keeps it.
- **Boss HP = 800 × (1 − 0.5 × current_kg / target_kg)**. The kg come from the backend (`GET /neighbourhoods/bab-souika`), so the real tonnage collected by the neighbourhood **weakens the boss**. Offline estimate: 600 kg.
- The boss is **harder to hit and attacks more**:
  - it attacks every **2.4–3.4 s**;
  - it can only be hit during a **1.6 s opening** (green ring) after each attack;
  - even then it **dodges 20 %** of hits.
- **Win:** the shop is refunded, plus **+150 / +100** points. **Lose:** a retry panel.

### 3.7 S6 — Victory animation (~20 s, mirror of S2)
Restored medina: blue sky, birds (procedural song), people in the streets, colours back on doors and walls; the camera ends on the mosque.

### 3.8 S7 — Rewards
- **Live catalogue from `GET /rewards?citizen_id=`**: individual rewards cost credited points. The collective "5 GB for the neighbourhood" is free once a week after the boss is defeated.
- **Redeem** → `POST /citizens/{id}/redeem` (DEMO voucher, audited). If offline or refused, the reward is reserved locally so the demo never blocks.
- **Save** points for next week, or **New week** → `POST /neighbourhoods/{id}/new-week`: the boss goes back to 0 kg, the street stays revived, and the game returns to S3 for week 2.

## 4. Core loop

```
scan (T1) -> Pollueur appears -> sort -> photo + GPS (T2) -> bag = worker mission
   -> worker accepts via Rafiq -> collects (QR) -> points credited, street revives
   -> delivery to collaborator -> verified -> worker paid in cash the same day
   -> weekly boss fed by real kg -> victory -> rewards
```

## 5. The system behind the game

### 5.1 Rafiq — Tunisian Darija voice copilot (Built)
- **Pipeline:** browser microphone (Pipecat 1.18 WebRTC) → Silero VAD → Groq Whisper large v3 (Darija hint) → `RafiqBrain` → TTS (edge-tts `ar-TN` voices for the prototype, Azure behind a flag). Text mode `rafiq/text_cli.py` uses the **same brain**.
- **Fast + deliberate thinking** (`turn_router.py`): keyword rules, then a quick Haiku classification when unsure.
  - **Fast path:** `claude-haiku-5-5`, streamed sentence by sentence.
  - **Deliberate path:** `claude-sonnet-5-5` with adaptive thinking and a **structured answer** (`reply` + `facts_used`), checked by **`fact_check.py`** before it is spoken: every number, money amount and place must come from a tool result, the worker context or the verified knowledge base; arrival-time promises are rejected. On failure: one rewrite, then a safe fixed line and a human callback.
  - Safety topics always take the deliberate path.
- **Tools only:** 19 tools (profile, availability, heat, missions, nearby missions, price breakdown, accept/decline, contest, report unwell, shade, callback, pause, context, earnings, delivery summary, confirm cash received, end call…). Rafiq never invents prices, missions, places or heat.
- **Darija in Arabic script only** before TTS (`script_guard.py`); amounts said through `darija_numbers.py`; fixed sentences recorded by a Tunisian team member (`fixed_lines.yaml`).
- **Safety:** an unwell worker triggers `report_unwell` first (SMS to the emergency contact + supervisor alert, active mission paused with no penalty). Severe signs (fainting, chest pain, confusion, vomiting): Rafiq says **call 190 (SAMU, Tunisia)**, do not walk, sit or lie down, contact alerted, stay on the line. Mild: nearest shade / water point with walking minutes. Declining work is never penalised.

### 5.2 Fair, explainable daily pay (Built)
- **Deterministic price** (`services/pricing.py`): material kg × price + distance + medina stairs flag + extra stops + quality and warm-heat bonuses, with a **minimum guarantee** (never below the middleman price). Every line has an explanation key that Rafiq says in Darija.
- **Split 80 / 5 / 3 / 12:** worker 80 %, social protection fund 5 %, equipment fund 3 %, platform 12 %. Money in Decimal, rounded to the millime; every price, payment and fund entry goes to `audit_log`.
- **The price the worker hears is a guaranteed minimum.** Contest by voice → a person checks.
- **Daily cash pay:** the worker share is DUE at delivery verification and paid in cash by the partner or the micro-point. ReMedina never holds it.
- **Collaborator orders — 80 % guarantee hold (DEMO payment):** the collaborator prepays the estimate; 20 % (5/3/12) is ReMedina's and 80 % is held as a guarantee. At the end of mission the collaborator pays the worker in cash and clicks "I paid". Rafiq makes the **payment-check call**: quantity × unit price, total, share, then "did you receive X in cash?".
  - **Yes** → the hold is released to the collaborator.
  - **No** → dispute, urgent supervisor alert, and the **guarantee pays the worker** through the micro-point.

### 5.3 Nearby work and heat protection (Built)
- Missions in the worker's own area; if none, max 2 **nearby** missions sorted by distance, or "call me when work appears here".
- **Heat levels** from Open-Meteo apparent temperature (DEMO thresholds 32 / 37 / 41 °C) or an admin override: `dangerous` → no missions 12:00–16:00; `extreme` → no new missions and existing ones paused, no penalty. The n8n heat guardian broadcasts the alert.
- **Shade zones** around Bab Souika (mosques, cafés, shaded streets, water points; DEMO data, `verified: false` until checked by the team).

### 5.4 Collaborator platform (Built)
`dashboard/index.html`, vanilla JS, works offline, **FR / EN / AR** with Arabic right-to-left (66 headless-Chrome screenshots, 0 overflow).
- **AI need parser:** "J'ai besoin de 500 kg de bouteilles PET avant vendredi" → material, kg, deadline, missions, deposit. Deterministic, explainable (shows the matched words), multilingual including Darija in Arabic and Latin script.
- **Supply** by neighbourhood, **recommendations** of buyers (distance 35 %, price 25 %, capacity 25 %, rating 15 %), **deposit** (DEMO checkout, no real money), **end of mission** with photos: YOLO draws boxes and counts items; a photo showing more than the scale flags review, never a penalty for the worker. Reports as CSV / print to PDF.

### 5.5 Computer vision — YOLO used twice, plus CLIP (Built)
1. **Citizen scan in the game:** S3 sends the photo to `POST /vision/classify`, which runs Chaima's YOLO11s (5 classes: PET, can, glass, cardboard, organic) on the laptop. Amal's on-device detector (Unity Inference Engine, `reloop_yolo11s.onnx`) is still in the project.
2. **Delivery counting on the platform:** `POST /vision/detect` draws boxes and counts items. It is a numpy + Pillow port of the team's ONNX inference (letterbox 640, conf 0.30, NMS 0.45).
- **CLIP second opinion on every photo:** `clip-vit-base-patch32` int8 ONNX, running locally on the CPU with no paid API, adds about 0.1–0.25 s.
  - Why every photo: YOLO can be confidently wrong (crushed cardboard → `can` 0.81), and its cardboard class is weak (val mAP50 0.04).
  - Cardboard is **never** `sure` and paper counts as cardboard. An unsure answer gives the game 2 buttons and is counted by weight only.
  - If CLIP is slower than 2 s, it switches itself off and the answer is YOLO only.

### 5.6 n8n orchestration (Built: 23 workflows exported, imported and published on the local n8n)
n8n decides *when*; the backend decides the numbers. Every tool call: n8n webhook → backend, 2 s timeout → direct backend fallback.
- **Agents / events:**
  - `wf_agent_heat_guardian`: Open-Meteo + backend heat evaluation + Darija alert.
  - `wf_agent_wellbeing`: severity, shade, emergency contact, supervisor.
  - `wf_event_payment_check`: starts Rafiq's cash check call.
  - `wf_event_bag_created`: receives the game's new bags.
- **Rafiq tools (19):** `wf_tool_profile`, `wf_tool_availability`, `wf_tool_heat`, `wf_tool_missions`, `wf_tool_nearby`, `wf_tool_notify`, `wf_tool_price`, `wf_tool_accept`, `wf_tool_decline`, `wf_tool_contest`, `wf_tool_unwell`, `wf_tool_shade`, `wf_tool_callback`, `wf_tool_pause`, `wf_tool_context`, `wf_tool_earnings`, `wf_tool_delivery_summary`, `wf_tool_cash_received`, `wf_tool_end`.
- Planned (spec §10.2): morning dispatch campaign, contest summary, call summary, price explainer, ESG report.

## 6. SDG contribution

| SDG target | How ReMedina contributes |
|---|---|
| **8.8** Labour rights, safe working environments | Heat rules pause work in dangerous heat, decline without penalty, Rafiq's unwell flow and 190 instruction, transparent price with contest, audit log |
| **1.3** Social protection for all | 5 % of every mission goes to a social protection fund; the recorded work history helps the cooperative with the CNSS papers (no eligibility promised) |
| **12.5** Reduce waste generation through recycling | Citizens sort at source; sorted, counted material reaches recyclers who ordered it |
| **11.6** Municipal waste management in cities | Neighbourhood-level supply data, traceability per bale, collection missions in the narrow medina streets trucks cannot reach |
| **13.1** Resilience to climate hazards | Live apparent-temperature monitoring, missions moved out of 12:00–16:00, shade and water points |
| **10.2** Inclusion irrespective of status | Voice-first in Darija, no smartphone or reading needed, keypad fallback; FR / EN / AR platform with right-to-left Arabic |
| **5** Gender equality | Female worker and citizen avatars in the game; the price formula has no gender input, so equal pay for equal work is built into the code; a female worker (Hanen) is part of the demo data |

## 7. Art direction

- **Setting:** the Medina of Tunis (pilot area Bab Souika): white walls, **blue doors**, ochre trims, arches, palm trees, lamp posts, the Bab El Bhar gate and a mosque (PBR textures in the game).
- **Two palettes**, from `Assets/ReLoopTN/Settings/Medina_Profile_Polluted.asset` / `Medina_Profile_Restored.asset` (values in `MedinaPalette.cs`):

| Element | Polluted | Restored |
|---|---|---|
| Wall | `#85878B` | `#F4F1EA` |
| Blue door | `#535966` | `#1E60A8` |
| Ground | `#626066` | `#D4A359` |
| Sky top | `#5C546B` | `#3A8FD4` |
| Fog | `#72806A` | `#DCEAF2` |
| Vegetation | `#657359` | `#4E8C44` |

- Heatwave tint: sun `#FFB870`, fog `#E8BA8B`. Waste colours: PET `#2EA8F2`, can `#C4CDD6`, glass `#49B882`, cardboard `#B8844A`, organic `#7A9E3E`.
- **Pollueurs**, one per material: Plastikor (PET), Canetor (can), Verrax (glass), Kartonix (cardboard), Organox (organic); boss: the Plastic Monster.
- Characters: female and male citizens, female and male workers, a barbecha with a cart, 12 civilian NPCs of all ages.

## 8. Continuity plan

1. **Pilot:** one medina neighbourhood (Bab Souika): one cooperative, one micro-point, about 10 workers, 2–3 recyclers, one school or youth club for citizens. Verify shade zones and prices with the team and partners first.
2. **Business model:** on collaborator orders, 20 % on top of the worker's 80 % (5 % social fund, 3 % equipment fund, 12 % ReMedina). ReMedina earns only when workers earn. Partner rewards (mobile data, vouchers) funded by sponsors who want citizen engagement; ESG reports for collaborators.
3. **Payments:** a **licensed payment partner** holds the guarantee and moves money. ReMedina never holds worker money; cash at delivery stays the default for workers without accounts.
4. **Voice:** today Whisper + Claude + edge-tts (prototype). Later: a Tunisian voice model (Whisper fine-tuned on consented Darija calls, a Tunisian TTS voice), a real phone line (SIP / Tunisian number), SMS summaries.
5. **Data and privacy:** GPS stored only during an accepted mission with recorded consent; collectors pseudonymised for collaborators (salted hash); transcripts redacted; history exportable by the worker; no worker under 18; secrets only in `.env`, API keys rotated after the hackathon.

## 9. What is built vs planned (honest summary)

| Built and tested | Not built yet (before the jury) | Planned |
|---|---|---|
| Backend: FastAPI, prices, split, points, QR, heat, shade, fraud, audit, game progress / rewards / new week, phone access (`/server-info`); 300+ tests; `run_demo.py` 26/26 | **Android APK**: the Android Build Support module of Unity is missing (to install in the morning) | Real payments via a licensed partner |
| Game S1–S7 + `W_WorkerMode`, play-tested in the editor against the live backend, offline fallback | **Windows build** (fallback for the demo) | Real phone line, SMS provider |
| Rafiq text + voice: fast/deliberate paths, fact check, 190 flow, payment check call | | Remaining n8n agents (dispatch, contest, summaries, ESG) |
| 23 n8n workflows published locally | | Tunisian voice model |
| Collaborator platform FR/EN/AR; YOLO + CLIP vision | | Real partner rewards (catalogue is DEMO) |

All prices, thresholds, places and companies are DEMO values (`backend/app/seed/config_demo.yaml`); Darija texts are marked TO REVIEW by a native speaker.
