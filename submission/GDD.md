# ReMedina — Game Design Document

Hackathon, Tunis, 15–17 December 2026. Tagline: **"You sort, they are protected, the medina revives."**

> Status legend used in this document: **Built** = in the repository and tested/run; **In progress** = being integrated during the final sprint (verify on the build before the jury); **Planned** = pitch / post-hackathon.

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
| **Citizen** (12+) | Android game (Unity, URP) | Scan, sort, hand over real waste; fight Pollueurs; weekly boss; partner rewards | Built (scenes and systems, see §3) / In progress (backend link) |
| **Worker** (18+), male or female avatar | Voice call with Rafiq (no app); in game as NPC/avatar (`MaleWorker`, `FemaleWorker`, `BarbechaWorker` prefabs) | Accept missions, collect, deliver, get paid in cash the same day | Built (Rafiq text + voice, backend); avatars Built as prefabs |
| **Collaborator** | Web platform `dashboard/index.html` (FR / EN / AR, right-to-left) | Order material, pay the estimate, declare end of mission with photos, pay the worker in cash | Built |
| Supervisor (cooperative) | Admin endpoints + alerts list | Reviews contests, disputes, health alerts, callbacks | Built (API), no dedicated UI |

Equal treatment by design: the worker avatar choice is cosmetic. The price formula has no gender, age or speed input (missions are offered by availability, level and fewest missions today, never by speed).

## 3. Game scenes (S1–S7)

| Scene | Content | Status |
|---|---|---|
| S1 Choose role | Citizen (female / male avatar) or Worker (female / male avatar). Collaborators are redirected to the web platform. | Built: citizen avatar selection (`CharacterSelectionManager`, `CitizenCharacterId` Female/Male). Worker branch: In progress |
| S2 Intro animation | See §3.2 | In progress |
| S3 Neighbourhood + missions | See §3.3 | Built in `MedinaStreet.unity` (street, waste spawn, handover zones, shade zones, daily missions UI, on-device YOLO). Backend link: In progress |
| S4 Villain encounter | See §3.4 | Built: Pollueur prefabs (Plastikor, Canetor, Verrax, Kartonix, Organox) with `PollueurEnemy`, sorting UI. Exact rules: In progress |
| S5 Final boss (end of week) | See §3.5 | Built: boss Pollueur (`isBoss`, Plastic Monster), boss gear shop UI; backend weekly boss (kg target, `boss_win` demo step). Combat tuning: In progress |
| S6 Victory animation | See §3.6 | In progress |
| S7 Rewards | See §3.7 | Built: rewards/shop UI text; backend `boss_defeated` event with `collective_mobile_data`. Real partner rewards: Planned |

### 3.1 S1 — Choose role
One screen, two big cards: **Citizen** and **Worker**, each with a female and a male avatar. No text needed beyond the role names; icons and voice-over. Choosing Worker explains that real workers use Rafiq by phone and shows the worker's side of the story.

### 3.2 S2 — Intro animation (< 15 s, skippable)
- The medina is polluted: black smoke over the rooftops, litter in the alleys, dead fish at the lake shore, a grey sky.
- The citizen is at home, scrolling on the phone. An ad plays on the phone screen (< 15 s):
  > "You don't have to be a superhero to make a difference. Just an active, responsible citizen."
- Cut to the game: the phone becomes the scanner.

### 3.3 S3 — Neighbourhood and missions
- HUD: **player level** (individual points) and **neighbourhood collective level** (street progress %, from the backend `GET /neighbourhoods/{id}`).
- Mission **"Waste collection"**, a checklist:
  - **T1 Scan the waste with the phone camera.** YOLO11s classifies it on the device (Unity Inference Engine, `reloop_yolo11s.onnx`, 5 classes: PET, aluminium can, glass, cardboard, organic). The matching Pollueur appears. If the model is unsure, the game asks **"Cardboard or paper?"** with 2 buttons (cardboard is the weakest class of the model, see §5.4).
  - **T2 Take a photo with the waste + phone GPS.** The bag becomes a real **mission for workers** (`POST /bags` → grouped by dispatch into a collection mission with a deterministic price).
  - **T3 Walk to the virtual collection point** in the 3D medina (micro-point / handover zone).
  - **T4 Drop the item in the right bin.**
- Rewards: **individual points** (10 per correct sort, ×1.5 pickup / ×1.2 micro-point, +20 % quality, +50 for a 7-day streak, daily cap 300) and **collective points** (street progress +3 % per collected bag, boss kg). Points are pending until the worker confirms the bag (QR signed, valid 60 s).

### 3.4 S4 — Villain encounter
- Sort **3 items against a timer**.
- **Exactly 2 evil spirits** (Pollueurs) roam the scene. They **rarely attack**; the player **can attack them**.
- Failing the timer costs nothing real: no points are removed, the street simply does not revive.

### 3.5 S5 — End-of-week final boss
- Before the fight the player spends **individual + neighbourhood points** on a **sword, an ability or a shield** (the built shop also offers a water blaster, an eco-bomb, an energy boost and a collector tool).
- The boss is **harder to hit and attacks more** than S4 spirits.
- Boss health is tied to the **backend weekly boss**: real kg collected in the neighbourhood this week (`boss_current_kg` / `boss_target_kg`, WebSocket `boss_progress`, `boss_defeated`).

### 3.6 S6 — Victory animation (mirror of S2)
Same camera path as S2, restored: clean medina, blue sky, birds, people in the streets, colours back on doors and walls. Driven by `MedinaEnvironmentController` restoration progress 0 → 1.

### 3.7 S7 — Rewards
- Partner rewards, for example **5 GB of mobile data**, or **save** points for next week.
- Button **"New week"**: a new boss target, missions reset, street keeps its restored base.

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

### 5.5 Computer vision — YOLO used twice
1. **Citizen scan in the game** (on device, Unity Inference Engine, YOLO11s 5 classes). Built.
2. **Delivery counting on the platform** (backend `POST /vision/detect`, numpy + Pillow port of the team's ONNX inference, letterbox 640, conf 0.30, NMS 0.45). Built.
- **CLIP second opinion for cardboard:** the YOLO cardboard class is weak (val mAP50 0.04), so cardboard is never counted from the photo (weight only) and the game asks "cardboard or paper?". A CLIP zero-shot second opinion is **In progress** (final sprint, not in the main branch at the time of writing).

### 5.6 n8n orchestration (Built: 22 workflows exported, imported and published on the local n8n)
n8n decides *when*; the backend decides the numbers. Every tool call: n8n webhook → backend, 2 s timeout → direct backend fallback.
- **Agents / events:** `wf_agent_heat_guardian` (Open-Meteo + backend heat evaluation + Darija alert), `wf_agent_wellbeing` (severity, shade, emergency contact, supervisor), `wf_event_payment_check` (starts Rafiq's cash check call).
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

| Built and tested | In progress (final sprint) | Planned |
|---|---|---|
| Backend (FastAPI, prices, split, points, QR, heat, shade, fraud, audit; 300+ tests, `run_demo.py` 26/26) | Game ↔ backend REST/WebSocket link | Real payments via a licensed partner |
| Rafiq text + voice, fast/deliberate, fact check, 190 flow, payment check call | Intro / victory animations, worker branch in S1 | Real phone line, SMS provider |
| 22 n8n workflows published locally | CLIP cardboard second opinion | Remaining n8n agents (dispatch, contest, summaries, ESG) |
| Collaborator platform FR/EN/AR | Android APK and Windows build | Tunisian voice model |
| Unity medina scene, on-device YOLO scan, Pollueurs, boss gear shop UI | | Real partner rewards |

All prices, thresholds, places and companies are DEMO values (`backend/app/seed/config_demo.yaml`); Darija texts are marked TO REVIEW by a native speaker.
