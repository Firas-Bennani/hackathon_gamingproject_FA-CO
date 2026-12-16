> **Everything is submitted on GitHub:** https://github.com/Firas-Bennani/hackathon_gamingproject_FA-CO/tree/integration
> (branch `integration`: Unity game, backend, Rafiq, n8n, collaborator platform, docs and this submission folder).

# ReMedina — read this first (16 Dec, 09:50)
1. **Branch:** https://github.com/Firas-Bennani/hackathon_gamingproject_FA-CO/tree/integration (game + backend + rafiq + n8n + dashboard + unity_client + submission). In `C:\ReMedina\repo`, `git checkout integration`. Unity Hub > Add > `C:\ReMedina\repo\game` (6000.7.0f1). Open `Assets/ReMedina/Scenes/S1_RoleSelect.unity`, then Play. Every scene also starts alone.
2. **Start:**
   - Backend: `powershell -ExecutionPolicy Bypass -File scripts\start_backend.ps1` (0.0.0.0:8000, prints the LAN IP).
   - n8n: `start_n8n.ps1`.
   - Voice: `.venv-voice\Scripts\python rafiq\bot.py`.
   - Dashboard: http://localhost:8000/dashboard/
   - Before the demo: `POST /api/v1/admin/demo/reset` (done at 09:45: boss 820/1000 kg).
   - Backend (pid 4068) and n8n (pid 34024) are running now.
3. **Works and tested in editor play mode, with no console errors:**
   - S1 roles: Citizen, Worker (male or female), Collaborator (opens /dashboard/).
   - S2 intro with the ad; S3 tasks T1–T4 (camera → YOLO+CLIP classify, unsure gives 2 buttons, selfie+GPS → bag, walk, bin); S4 with 2 spirits; S5 shop + boss weakened by backend kg; S6 victory; S7 rewards (1 GB redeemed online) → New week.
   - Worker mode. Music + mute button, settings gear (server URL).
   - 334 backend/rafiq tests pass. n8n receives `bag_created` (execution #636).
4. **No APK and no Windows build:** the Android module is missing, and Unity crashed (GPU reset) after the Windows build was cancelled. To build: Unity Hub > Installs > 6000.7.0f1 > Add modules > Android Build Support + OpenJDK + Android SDK & NDK Tools, then menu **ReMedina > Build Android APK** (gives `builds/ReMedina.apk`, git-ignored). Phone: same Wi-Fi as the laptop; in the game's gear set `http://<LAN IP>:8000`. Firewall rule command: see Workstream A below.
5. **Known issues:**
   - Only the player and worker avatars swing their limbs. The static GLB NPCs and Pollueurs bob and breathe procedurally.
   - The female headscarf is a primitive. The S1 artwork says "ReMadina".
   - Game task points (+10) are local; points the backend credited are added to the wallet on each scene load.
   - Not tested on a real phone: camera, GPS and permissions.
   - "New week" resets the boss, so run `demo/reset` after rehearsals.
6. **Amal:** your scenes and scripts are untouched. Ours are copies under `Assets/ReMedina` (comments say "ReMedina"). Unity re-serialised some of your materials locally; that is not committed.
   **Oussema:** please review the Darija lines and record the `payment_check` lines.
   **Chaima:** your YOLO runs in `/vision/classify` and on the platform. CLIP now gives a second opinion for cardboard (unsure gives 2 guesses), see decision #69.

---

# Morning report — overnight build (15 Dec 2026)

All 8 overnight tasks were done. 7 local commits (nothing pushed). **68 tests pass. `scripts/run_demo.py` passes 14/14 against a running server.**
No paid API was called and no secret is in the repo. Every deviation from the spec is in `docs/DECISIONS.md` (36 entries).

Setup (Windows, from the repo root):

```powershell
python -m venv .venv; .venv\Scripts\pip install -r backend\requirements.txt -r rafiq\requirements.txt
copy .env.example .env        # then fill in (see "Tasks that need you")
```

## FINAL SPRINT (16 Dec night) — status (lead)

In progress. Workstreams run in parallel: backend-repo worktrees in `C:\ReMedina\wt\{backend,vision,submission,unityclient}`
(branches `ws-*`); game in `C:\ReMedina\repo` branch `game-integration` (from Amal's `6afa97f`), coordination in
`C:\ReMedina\GAME_COORDINATION.md`, progress in `C:\ReMedina\GAME_LOG.md`.
- Android Build Support is **not installed** in Unity 6000.7.0f1 (only Windows + WebGL). Steps: see "Android APK" below once written.
- Soundtrack: only `Soundtrack/Track 39ab el lyeli 51.mp3` exists (no other Soundtrack folder in your user folders or the repos).

---

## Workstream E — submission (16 Dec night)
Added `submission/GDD.md` (scenes S1–S7, Rafiq, pay, SDGs, art, continuity; built vs in progress vs planned), `submission/DEMO_SCRIPT.md` (3-minute timed script + fallbacks) and `submission/CHECKLIST.md`.
Updated after the game build: S1–S7 + W_WorkerMode marked Built (play-tested), demo uses the real game flow (S5–S7 on the Windows build), 21 game screenshots in `submission/screenshots/game/`. To do: Android Build Support → APK; rehearse the accept one-liner.
## Workstream D — vision (16 Dec, decision #69)

- `POST /api/v1/vision/classify` uses **Chaima's YOLO11s** unchanged (`pet_plastic -> pet`), checked on the 9 Unity `YoloSamples` photos (same labels as her renders), plus a **local CLIP second opinion** (int8 ONNX, CPU, no torch, no paid API, no new dependency).
- New answer fields (additions only, see `docs/API_CONTRACT.md` §7): `status` `sure` | `unsure` | `none`, `guesses` (2 when unsure: the game shows 2 buttons), `unsure_reasons`, `count_mode` (`weight_only` for cardboard and every unsure answer), `model_label`, `detections`, `second_opinion`, `elapsed_ms`. New `GET /api/v1/vision/status`.
- Cardboard is never `sure` (YOLO mAP50 0.04); paper counts as cardboard. YOLO is confidently wrong on some photos (crushed cardboard -> `can` 0.81), so CLIP looks at every photo (~0.15 s).
- Timings on this laptop: 0.4-1.1 s per request, a 12 MP phone JPEG ~1.5 s (budget < 3 s). CLIP over 2 s -> disabled by itself, YOLO-only answers.
- **To do on each machine** (model files are git-ignored): `.venv/Scripts/python scripts/install_vision_model.py` (YOLO) and `.venv/Scripts/python scripts/install_clip_model.py` (CLIP, 89 MB download, no key). Check: `curl http://localhost:8000/api/v1/vision/status` -> `"yolo": "ok"`, `"clip": {"status": "ready"}`. Turn CLIP off: `VISION_CLIP_FALLBACK=0` in `.env`.
- **For the game (Amal / Oussema):** when `status == "unsure"`, show `guesses[0].material` and `guesses[1].material` as 2 buttons and send the chosen one to `POST /scans`; when `none`, ask for another photo.
- Tests: `backend/tests/test_vision_classify.py` (19: mapping, rule, unsure path, CLIP disabled / not installed / slow warm-up / timeout, real models if installed).
## Workstream A — backend (16 Dec, final sprint; decisions #70–#72)

**Phone → laptop.** Start the backend with `powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1`
(uvicorn on **0.0.0.0:8000**; it prints the LAN IPs). On the phone (same Wi-Fi): **http://192.168.100.3:8000/dashboard/**
(Ethernet: 192.168.1.29). Game settings → server URL `http://192.168.100.3:8000`; the game can check it with
`GET /api/v1/server-info`. The startup log also prints these URLs. If the phone cannot connect, run ONCE in an
**admin** PowerShell (not run by us) and make the Wi-Fi profile "Private":

```powershell
New-NetFirewallRule -DisplayName "ReMedina backend 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

- `/dashboard/`, `/dashboard`, `/dashboard/index.html` and `/collector` all open (before, `/dashboard/` was a 404). The
  assets are relative and resolved from an absolute path (CWD does not matter); checked via `192.168.100.3`, `127.0.0.1`, `localhost`.
- CORS: all origins (demo).
- **Game endpoints (additions only, contract regenerated):** `GET /citizens/{id}/progress` (individual + collective),
  `GET /neighbourhoods/{id}/progress`, `GET /rewards`, `POST /citizens/{id}/redeem` (e.g. `data-5gb` for 400 points;
  collective 5 GB after the boss), `POST /neighbourhoods/{id}/new-week`, `GET /server-info`; `boss.progress_pct` in
  `GET /neighbourhoods/{id}`; WebSocket `new_week`. Full list for the game team: **`docs/GAME_ENDPOINTS.md`**.
- **n8n really receives backend events (proof, 16 Dec 07:13 local):** n8n started with `start_n8n.ps1`; new workflow
  `wf_event_bag_created` (`events/bag_created`, secret check, 200 ack) imported and published (id `rmdn6eddc053df16`).
  A game bag created on the branch backend (`bag_fe56f837b1`) → `GET /api/v1/admin/n8n-events` shows `bag_created`
  **`http 200`** (the bag before the workflow existed shows `http 404`) → n8n execution **#636**, `success`, mode `webhook`,
  and its data contains `bag_fe56f837b1`. 3 executions of this workflow in total (2 manual probes: with the secret 200,
  without 401). The backend reads `N8N_BASE_URL` / `N8N_SHARED_SECRET` from `.env` (shared loader); `/health` says `"n8n": true`.
- A pickup bag becomes a worker mission at the next `POST /dispatch/run` (checked: 15 stops, Am Salah).
- Tests: **314 passed, 10 skipped** (8 new in `backend/tests/test_game_server.py`) (`.venv`, backend + rafiq). `run_demo.py` against the branch on port 8001: **26/26**.

## 0000000. Update (16 Dec): the collaborator platform (decisions #67–#68)

**Open it:** start the backend (`.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --port 8000`), then go to
**http://localhost:8000/dashboard/index.html**. Language switch FR / EN / عربي at the top right, profile switch at the top
(default: Recyclage Plastique Ben Arous). Before a demo: `POST /api/v1/admin/demo/reset`, then the `morning` step (or run
`scripts/run_demo.py`, which ends with a reset). Vision: `.venv\Scripts\pip install onnxruntime numpy pillow` then
`.venv\Scripts\python scripts\install_vision_model.py` (copies Chaima's model from the team repo; without it the platform
decides by weight and says so).

**2-minute demo path (plastic recycler, French):**
1. *Approvisionnement* (15 s): PET available by neighbourhood, from the bags citizens sorted in the game.
2. *Créer une mission* (30 s): click *Exemple* ("J'ai besoin de 500 kg de bouteilles PET avant vendredi"), then *ReMedina AI lit*. The card shows PET, 500 kg, Friday, barbechas, 10 missions, the deposit, 80 % held, 20 % ReMedina and "vous paierez … en ESPÈCES". *Publier et payer* opens the demo checkout ("Paiement démo, aucun argent réel"): pay.
3. *Collaborateurs* (15 s, optional): switch the profile to Menuiserie Bois Manouba: the top 3 buyers of wood, each with its reason; *Utiliser comme destination*.
4. Worker side (15 s): Am Salah accepts one of the new missions (Rafiq or `POST /missions/{id}/accept`; `run_demo.py` / the `collab_end_of_mission` step do it).
5. *Déclarer fin de mission* (45 s): pick Am Salah's mission (or type CARD-0001), add photos (*Photo démo* or the camera): Chaima's model draws the boxes, "L'IA a compté : …". Confirm the weight, then *Vérifier*. The big screen says "Payez … maintenant, ESPÈCES UNIQUEMENT". Click *J'ai payé le travailleur en espèces*: Rafiq calls Am Salah (needs `bot.py` running; otherwise use the demo buttons 1 / 2).
6. *Paiements* (15 s): the hold is released (yes) or the dispute is shown, with the guarantee paying the worker (no).
7. *Rapports*: CSV downloads and *Imprimer / PDF*.

Rafiq's side of step 5, in text: `.venv\Scripts\python rafiq\text_cli.py --call-reason payment_check --mission <id>`
(type `ey` / `la`, or `1` / `2`). Voice: `bot.py` gets `reason=payment_check` from the backend / n8n.

**Status:** 307 tests pass in `.venv` and 179 in `.venv-voice`; `run_demo.py` passes **26/26** (4 new steps:
`collab_publish_need`, `collab_end_of_mission`, `payment_check_yes`, `payment_check_no`). 66 screenshots in
`docs/screenshots/collab/` (FR/EN/AR × laptop/tablet; 0 overflow, Arabic RTL). The 2 new n8n workflows were imported and published.
No paid API was used: "ReMedina AI" is a dataset parser.

**API contract changes (additions only):** section 7b in `docs/API_CONTRACT.md`, `POST /vision/detect`, Rafiq tool
`confirm_cash_received`, mission status `payment_dispute`, field `collab_order_id` in mission objects. Game endpoints are
unchanged.

**Needs you:**
- Native review of the Arabic UI (`dashboard/i18n.json`), the 4 `payment_check_*` lines, the payment-check sentences in `rafiq/confirmation.py` and the AR/Darija synonyms in `backend/app/seed/ai_demo/materials.yaml`.
- The 4 new lines are in the audio cache (edge-tts, Darija + French). Record them for real when the Darija is reviewed.
- Use real photos for the jury: on our synthetic `demo_delivery.jpg`, Chaima's model puts one box around 8 bottles. Cardboard is never counted (mAP50 0.04).
- The 12 companies and 2 profiles are fictional (marked DEMO). Prices, CO2 factors and the wood price are DEMO values.

---

## 000000. Update (15 Dec, ~23:15): scripted flow, ReMedina, scenario re-run, n8n without Docker (decisions #62–#65)

- **Scripted flow:** the wellbeing question is asked once per call and never instead of an answer; requests are answered in the same turn.
- **Rename:** user-facing name is now **ReMedina**. Technical identifiers are unchanged (`X-ReLoop-Key`, `RELOOP_*`, `reloop.db`).
- **Scenarios (real Claude, one run):** 215/240, up from 199. Report: `rafiq/eval/report_2026-12-15_22-30.md`.
- **n8n (no Docker):** `start_n8n.ps1` runs n8n@2.50.7 on your existing `~/.n8n`, backed up first. The 18 tool workflows are imported and published, and `check_n8n.py --prepare` passes **18/18** (avg 186 ms). `text_cli.py` uses tools via n8n.
- **Blocked:** `ANTHROPIC_N8N_KEY` is missing from `.env`, so there is no n8n Anthropic credential yet. The 2 agent workflows (heat guardian, wellbeing) are imported but not published, and `check_n8n.py --agents` was not run.
- **Delete the Anthropic key reloop-n8n-hackathon in the Console after the hackathon (by 30 Dec 2026).**
- The backend on :8000 was restarted with the new code (it was still running the old one).

## 00000. Update (15 Dec, ~22:30): fixes from the first scenario report (decisions #58–#61)

- **Diagnosis:** 7 of 17 deliberate turns hit the 8 s timeout. That explains the identical health replies and most of the "I'm not sure" answers. Two fact-check false positives and missing knowledge made it worse.
- **Knowledge base:** `rafiq/prompts/knowledge_base.yaml` (TO REVIEW BY TEAM): daily cash pay, advances, CNSS help (no eligibility promise), protection fund, guaranteed price vs middleman, right to refuse, heat rules, age 18, partner refusing to pay, police, insults, broken cart, pregnancy, no water. "Not sure" is left only for questions it does not cover.
- **Heat:** in dangerous or extreme heat, a work request gets the heat rule (no missions now, no penalty, work resumes when the heat drops), never "not sure".
- **Timeouts:** 15 s for health topics and 12 s for the others, with a "still with you" line after 6 s. Fallbacks depend on the situation (pregnancy / no water / dizzy) and name the real shade or water point. "Mission paused" is said only if one was paused.
- **Severe:** a complete answer is enforced (190, don't walk, stay where you are, contact alerted, stay on the line), and a cut rewrite can no longer be spoken.
- **Broken cart:** the mission is paused with no penalty, plus a callback for repair support.
- **API:** additive only: `report_unwell` gains `water_point` and `name_ar`, `find_shade` gains `name_ar`, and there is a new Rafiq tool `pause_my_mission`. Import the new n8n workflow `wf_tool_pause`.
- **Tests:** 223 passed in `.venv` and 132 in `.venv-voice`. The scenarios have **not** been re-run against real Claude yet (paid: waiting for your OK).

## 0000. Update (15 Dec, ~21:30): a thinking Rafiq, the full mission lifecycle, daily pay, nearby work (decisions #49–#57)

- **Safety (A):**
  - The severe line now says "اطلب مية وتسعين", stop where you are, don't walk, "we alerted your contact" (an alert, never an arrival time), and stay on the line.
  - The mild line says shade, water, rest, mission paused with no penalty.
  - The supervisor alert is stored in the backend (`GET /admin/alerts`) and sent by SMS, so it works without n8n.
- **Two-speed mind (B):**
  - A router decides fast or deliberate for each turn, and the log shows it.
  - The deliberate path runs `RAFIQ_THINK_MODEL` with adaptive thinking and effort high, using the full worker context. It returns a structured answer that is fact-checked before it is spoken, rewritten once if needed, and otherwise falls back to an honest "I'll ask and call you back" with a callback.
  - The thinking line is said at once. On an 8 s timeout, a safety topic gets the safe fixed line.
  - Call summaries in Darija and English are kept as memory for the next call.
- **Scenarios (C):** `rafiq/eval/scenarios.yaml` (24) + `run_scenarios.py`, with a separate judge scoring 0–2 on 5 criteria. Not run automatically; it needs keys.
- **Lifecycle + daily pay (D):**
  - Accept shows up in the admin list, the dashboard and the collector page, with a `mission_assigned` WebSocket event. A decline is re-offered to the next worker, then Rafiq asks "another mission or rest?".
  - After accepting, Rafiq says the protection reminder and the delivery instructions.
  - The partner verifies the delivery on `collector.html` (QR, photo, weights). The status becomes `delivered_verified` or `needs_review`, and the exact cash amount is shown to pay.
  - Micro-points pay at the end of the day. Partners get a weekly invoice for the 20%. Worker earnings: `GET /workers/{id}/earnings`.
  - A confirmation call follows, with every number from the backend.
- **Voice (E):** `bot.py` now runs the SAME brain as text mode, so all of the above works by voice. There is also a pronunciation dictionary and the scripts `say.py`, `pronunciation_check.py` and `voice_smoke.py`, and a manual test in `docs/VOICE_TEST.md`.
- **Nearby work (F):** `find_missions_nearby` (max 2, nearest first, 2.5 km on foot / 8 km riding, never in dangerous heat) and `notify_when_available`. Demo step `no_mission_here`.
- **API contract changes (additive), regenerated in `docs/API_CONTRACT.md`:**
  - 19 new endpoints, 6 new Rafiq tools, and 6 new n8n tool workflows to import and verify.
  - **Changed values:** `payment.status` is now `"due"` instead of `"simulated"` until a payout is recorded. Mission statuses gain `delivered_verified` and `needs_review`. `list_available_missions` now returns only the worker's own area. Seed counts grew (nearby areas, micro-point).
- **Tests:** 210 passed in `.venv`, 119 in `.venv-voice`. `run_demo.py` passed 22/22 on a fresh server (port 8010).
- **To do (you):**
  - Native review of the new fixed lines, the pronunciation entries and the router keywords.
  - Run `run_scenarios.py` and `voice_smoke.py` (paid, a few cents) and the `docs/VOICE_TEST.md` checklist.
  - Import the 6 new n8n workflows.
  - Restart the backend (new tables and columns are added automatically).

## 000. Update (15 Dec, ~20:00): price promise + Tunisian numbers (decisions #47–#48)

- **"Small correction" after acceptance:** the backend never changed the price. Rafiq added up 4 separate material lines itself, got one wrong and corrected it after the worker said yes. Fixes:
  - Breakdown lines now come pre-summed, one per key, and the totals come as `{dinars, millimes}`.
  - `accept` never re-prices. The warm-weather bonus is now included in the offer itself.
  - **The accepted estimate is a guaranteed minimum**: if the real weighing gives less, an `estimate_guarantee` line tops it up. A contest the worker wins never lowers it.
  - The prompt now makes Rafiq say "estimate, can only go up after weighing, never below X" before acceptance, and never announce a new price after it.
  - Test: `backend/tests/test_price_promise.py`.
- **MSA numbers ("إحدى عشر"):** the prompt now has a Tunisian numbers and money list, with MSA forms forbidden. **TO REVIEW BY NATIVE SPEAKER**, especially how money is said.
- Rafiq tool answers have new fields (additive). The fixtures and `docs/API_CONTRACT.md` were regenerated. Tests: 132 passed in `.venv` and 71 in `.venv-voice`.
- Restart the backend to pick this up.

## 00. Update (15 Dec, ~19:30): fixes from the first real Rafiq test

Decisions #43–#46. Tests: **125 passed** in `.venv` and **70 passed** in `.venv-voice`. `scripts/run_demo.py` gave **14/14** against a fresh server at ~19:30 real time; the mission window was **07:30–09:00**.

1. **No mission at 19:12.**
   - New `DEMO_CLOCK=HH:MM` in `.env`: dispatch, heat rules and mission windows behave as if it were that time.
   - The `morning` step sets **07:30** by itself, runs dispatch and checks that the 14-home Bab Souika mission is offered to Am Salah. The demo works at any hour (tests at 19:12 and 13:00).
   - `text_cli.py` / `bot.py` print the exact `curl.exe ... /admin/demo/step/morning` command when there is no mission.
2. **12 s per turn with n8n down.**
   - New `RAFIQ_TOOLS_VIA=auto|n8n|direct` (default auto). n8n health is checked once (1 s); if it is down, every tool goes direct for the whole session (measured: 16–22 ms per tool).
   - If n8n fails during a session, it switches to direct after the first failure.
3. **Latin letters in Darija replies.**
   - Stronger prompt: Arabic script for everything, only "ReMedina" may stay Latin. The Latin transcriptions are hidden from the model.
   - Check before output and TTS: one rewrite, then the "holding" line if it still fails. French and English calls are not checked.
   - Still to see with the real model: how often a rewrite is needed, and its latency (one extra short call, only for bad replies).
4. **Logs.** Each `text_cli` session is saved in UTF-8 to `rafiq/logs/<date-time>.md` (open it in VS Code), and the path is printed at the end.

**Restart your backend**: the server already running on port 8000 (PID 12608 at 19:30) still runs the old code. Its `/health` has no `demo_clock` field.

**Contract (additive only):** `demo_clock` in `GET /health` and in the `morning` step response. The fixtures and `docs/API_CONTRACT.md` were regenerated; the seed mission window there is now 07:30–09:00.

## 0. Update (15 Dec, evening): Rafiq's voice without Azure

Azure is not available, so Rafiq now speaks with **edge-tts** (`TTS_PROVIDER=edge`, the default; Azure is still there with `TTS_PROVIDER=azure`). Decisions #37–#41.

- **Fixed sentences** live only in `rafiq/prompts/fixed_lines.yaml` (10 ids: greeting, ask_work, safety_reminder, heat_dangerous, heat_extreme, unwell_first_aid, unwell_severe_190, holding, closing, dtmf_language_menu). Each has Darija in Arabic script, a Latin transcription, the English meaning and a French version. All are marked **TO REVIEW BY NATIVE SPEAKER**. The code uses ids only; a test fails if a sentence is retyped in code.
- **Audio order:** recording `rafiq/audio/recorded/<id>.wav` > cache `rafiq/audio/cache/` > edge-tts live (then cached) > "holding" line + text on screen.
- **Done and tested:**
  - All 20 line/voice pairs (Darija `ar-TN-HediNeural` + French) are already generated in the cache, so the fixed lines now play **without internet**.
  - Live sentences are cached too, so anything said once replays offline.
  - `scripts/convert_recordings.py` was checked on MP3, OGG/Opus and M4A/AAC.
  - **ffmpeg is NOT needed**: PyAV from the voice venv decodes everything. ffmpeg is used only if it is on PATH, and only `--trim` requires it.
  - Tests: **78 passed** in `.venv`. `rafiq/tests/test_voice_lines.py` gives **13 passed** in `.venv-voice`, including the custom Pipecat `EdgeTTSService` and the bot helpers.
- **Measured:** live edge-tts needs **1–2.5 s before the first audio**, so live LLM sentences are slower than the < 2 s target. Fixed lines are instant (~10 ms from the cache). Without internet the LLM and STT don't work anyway; only the fixed lines and cached sentences are offline.
- **Not tested:** a real call through the browser with edge-tts (needs the Anthropic and Groq keys); whether the RTVI `rafiq_caption` text appears in the prebuilt page (fallback: `GET http://localhost:7860/calls/captions` or the console).

```powershell
.venv-voice\Scripts\pip install -r rafiq\requirements-voice.txt     # adds edge-tts==7.4.2
.venv-voice\Scripts\python scripts\pregenerate_audio.py              # cache all lines + table "recording vs TTS"
.venv-voice\Scripts\python scripts\pregenerate_audio.py --status     # table only, offline
.venv-voice\Scripts\python scripts\play_line.py greeting             # listen (--tts skips the recording, --voice ar-TN-ReemNeural)
# recordings: put greeting.m4a, safety_reminder.ogg ... (French: greeting.fr.m4a) in rafiq\audio\recorded_raw\ then
.venv-voice\Scripts\python scripts\convert_recordings.py
.venv-voice\Scripts\python -m pytest rafiq\tests\test_voice_lines.py -q
```

**For the teammate who records:** read the `latin` line from `fixed_lines.yaml` (fix the Darija first if it sounds wrong, then update the yaml). Record in a quiet room, phone 20 cm away, one file per id, named `<id>.m4a`. Recordings are committed to git; the raw files and the cache are not.

**`.env` loading fixed (decision #42):** `text_cli.py` / `bot.py` failed with "Could not resolve authentication method". Every entry point now loads `<repo>/.env` with python-dotenv at startup, from any folder. An **empty** `ANTHROPIC_API_KEY` set in the terminal or IDE no longer hides the `.env` value. A missing key gives a clear message (key name and file, never the value) and exit code 2. Pipecat's own `.env` loading (`override=True` on import) no longer bypasses the check. Tests: `rafiq/tests/test_envload.py`.

**Contract:** the game API is unchanged. On the voice runner (port 7860), `POST /calls/start` now also reads `level` (to pick heat_dangerous or heat_extreme), and `GET /calls/captions` was added.

---

## 1. Done and tested (with the command to check it)

| What | How to check |
|---|---|
| **Backend M0–M2**: FastAPI, every endpoint in §8 (+ a few additions), SQLAlchemy models (§7), SQLite fallback with automatic seeding | `.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`, then open http://localhost:8000/docs |
| Unit tests: pricing, split 80/5/3/12, floor, millime rounding, points, cap, streak, QR expiry (60 s) and tampering, heat levels, override, pause/move, fraud caps and flags, dispatch (clustering, windows, fair order), flows end to end, WebSocket events, mock mode, Rafiq tools | `.venv\Scripts\python -m pytest backend\tests rafiq\tests -q` → 68 passed |
| **MOCK_MODE=1**: fixtures for 48 endpoints, recorded from the real API (`scripts/gen_fixtures.py`); POSTs also broadcast sample WS events | `$env:MOCK_MODE="1"` then start uvicorn; responses carry `X-ReMedina-Mock: 1` |
| **docs/API_CONTRACT.md** for the game team: curl + JSON for every endpoint and every WS event, generated from real responses | `scripts/gen_api_contract.py` regenerates it |
| Seed + demo steps `morning / scan_live / collect / heat_extreme / unwell / boss_win / reset` | `.venv\Scripts\python backend\app\seed\seed.py` · `.venv\Scripts\python scripts\run_demo.py` (server running) |
| Events to n8n (§10.4) with `X-ReLoop-Key`; no-op when `N8N_BASE_URL` is empty; every attempt is visible | `GET /api/v1/admin/n8n-events` |
| Audit log, SMS stub, fraud flags for human review | `GET /api/v1/admin/audit`, `/admin/sms-outbox`, `/admin/fraud-flags` |
| **Rafiq text mode** (`brain.py`): streaming Messages API, tool loop, n8n with a 2 s timeout → holding sentence → retry → direct backend. Tested with a fake LLM, both on mocked HTTP and on the real backend app | `.venv\Scripts\python rafiq\text_cli.py --worker w-am-salah --fake` (no API call; the prices shown come from real tools) |
| **Dashboard + collector page**, checked in headless Chrome against the live API | http://localhost:8000/dashboard/index.html · http://localhost:8000/dashboard/collector.html?worker=w-am-salah |
| `bot.py` (Pipecat 1.18.0): the pipeline builds with no deprecated API. The runner starts, `POST /calls/start` works (401 without the key) and the prebuilt WebRTC page loads | `.venv-voice\Scripts\python rafiq\bot.py` (needs the Anthropic and Groq keys; TTS is edge-tts, no key) |
| `rafiq/eval/run_eval.py`: WER (Arabic-normalised), intent accuracy, latency, dry-run mode | `.venv\Scripts\python rafiq\eval\run_eval.py --manifest rafiq\eval\utterances\manifest.example.yaml --dry-run` |

## 2. Done but untested

- **docker-compose** (postgres + backend + n8n): written, never run, because Docker Desktop was not running. **The backend has never run on PostgreSQL**; only SQLite was tested. `psycopg` is installed, and the code avoids SQLite-only features.
- **n8n workflows** (11 tool workflows plus drafts of `wf_agent_heat_guardian` and `wf_agent_wellbeing`). The JSON was generated without an n8n instance and is marked *TO VERIFY IN EDITOR*. I checked only that the connections are consistent. `scripts/check_n8n.py` was run without n8n, so every call failed, as expected.
- **Real Claude call** in `brain.py`: the code follows the documented SDK pattern, but no request went out tonight (no key, and your instructions).
- **Open-Meteo**: implemented behind `HEAT_LIVE=1` (cached 30 min, 3 s timeout, offline fallback), but never called live.
- **Voice**: no live call test (no keys). Groq, VAD tuning, barge-in and DTMF from a real phone are untested. edge-tts itself was tested (section 0); Azure TTS was never tested and is not available.
- **`POST /vision/classify`**: returns `503 vision_model_missing` until Chaima's files arrive. The dHash image fingerprint (`image_phash`) works. The generic ONNX path is a guess until it is checked against her preprocessing spec.

## 3. Failed or skipped, and why

- Nothing failed 3 times.
- **Skipped (out of tonight's scope or needs a human):** `wf_events_router`, `wf_agent_morning_dispatch`, `wf_agent_contest`, `wf_agent_call_summary`, `wf_agent_price_explainer`, `wf_agent_esg_report`, Option B `rafiq/chat`. Backend events with no listener get a 404 from n8n, which is logged and ignored.
- **Contract change after `API_CONTRACT.md` was first written:** one endpoint was **added**, `GET /workers/{id}/missions` (for the collector page). Nothing was changed or removed. The full list of additions is in DECISIONS #6 and #30.
- Mission windows are real local times (06:00–09:00 and 16:30–19:00, DEMO). If you run `morning` at 10:00, the mission is offered for 16:30.

## 4. Tasks that need you, in priority order

1. **Send the two messages below** (game team and Chaima): the contract and the mock server are ready.
2. **`.env`** (copy `.env.example`):
   - `QR_SECRET`, `N8N_SHARED_SECRET`: any long random strings.
   - `ANTHROPIC_API_KEY` for Rafiq, and the n8n credential too.
   - `GROQ_API_KEY` (Whisper). TTS needs no key (`TTS_PROVIDER=edge`); pick the voice with `RAFIQ_VOICE_AR` (Hedi or Reem: compare with `play_line.py --voice`).
   - Optional: `HEAT_LIVE=1` (Open-Meteo, free), `REQUIRE_SERVICE_KEY=1` once n8n works.
3. **Start Docker Desktop → `docker compose up -d`**: check the backend on Postgres (`/health` shows `"db": "postgresql+psycopg"`) and that the demo passes: `python scripts\run_demo.py`.
4. **n8n** (http://localhost:5678), following `n8n/README.md`:
   - Import the 13 workflows and activate them.
   - Create the Anthropic credential (select it in the two `Claude Haiku` nodes) and SMTP (or replace it with Telegram).
   - Add `RELOOP_SUPERVISOR_EMAIL`.
   - Run `.venv\Scripts\python scripts\check_n8n.py --prepare` (target < 300 ms per tool).
   - Fix the nodes the editor complains about (IF v2, HTTP Request 4.2, Respond to Webhook 1.1, LangChain nodes), then **re-export over the files** and commit.
5. **Rafiq in text with the real API**: `.venv\Scripts\python rafiq\text_cli.py --worker w-am-salah`. Run the call flow (offer → why this price → accept → "ma nhessech rou7i labes"). Check that every number comes from a tool, and adjust effort or `max_tokens` in `RafiqConfig` if needed.
6. **Darija review by a native speaker.** Everything marked `TO REVIEW BY NATIVE SPEAKER` / `status: draft`:
   - `rafiq/prompts/system_rafiq.md` (price-line phrases), `glossary.yaml`, `stt_hint.txt`.
   - `fewshot_darija.yaml`: write the 30 dialogues (§11.6).
   - `rafiq/prompts/fixed_lines.yaml` (10 fixed lines: Darija + Latin). After editing, re-run `pregenerate_audio.py`.
   - The fallback heat messages in `scripts/gen_n8n_workflows.py` (re-run it).
   - The Arabic labels in `dashboard/collector.html`.
   - The intent keywords in `rafiq/eval/run_eval.py`.
7. **Recordings:**
   - A Tunisian teammate records the 10 ids of `fixed_lines.yaml` → `rafiq/audio/recorded_raw/<id>.m4a` → `scripts/convert_recordings.py` → check with `pregenerate_audio.py --status` and `play_line.py <id>`. Commit `rafiq/audio/recorded/*.wav`.
   - On the demo laptop, run `pregenerate_audio.py` once with internet before the demo.
   - 30 eval utterances in `rafiq/eval/utterances/` + `manifest.yaml` (copy the example), then `run_eval.py`.
8. **Real data:**
   - `backend/app/seed/partners.json`: pick 3 partners from the n8n list (now `TODO`).
   - Verify the 15 places in `shade_zones.json` and set `verified: true`.
   - Real prices and middleman prices, heat thresholds (health expert) and CO2 factors in `config_demo.yaml`.
   - Phone numbers are fake (`+21600000…`) and must stay fake for the demo.
9. **Voice tests** (§11.7): `.venv-voice\Scripts\python rafiq\bot.py` → http://localhost:7860.
   - Try both ar-TN voices, street noise, a cheap microphone and barge-in. Tune `VADParams(stop_secs)`.
   - Cut the network during a call: fixed lines must still play; live sentences give "holding" + caption.
   - Measure end of speech → first audio (< 2 s).
10. Day 2 agents (section 3 list) + `wf_events_router`.

## 5. Message for Amal and Oussema

> Salut ! The ReMedina API is ready for you to integrate now.
> **Contract:** `docs/API_CONTRACT.md` in the repo (curl + JSON for every endpoint and every WebSocket event). Interactive docs: `http://<my-laptop-ip>:8000/docs`.
> **Run it yourselves** (no Docker needed): `python -m venv .venv` → `.venv\Scripts\pip install -r backend\requirements.txt` → `.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`. It creates and seeds a SQLite DB by itself.
> **Mock mode** (fixed answers, whatever you send): set `MOCK_MODE=1` before starting.
> Base URL `http://<ip>:8000/api/v1`. WebSocket `ws://<ip>:8000/api/v1/ws/neighbourhood/bab-souika`.
> Flow:
> 1. `POST /citizens`
> 2. `POST /scans` (with the YOLO material) → Pollueur (`plastikor`, `canetor`, `verrax`, `kartonix`, `organox`)
> 3. `POST /scans/{id}/sort`
> 4. `POST /bags` → show `qr_token` as a QR code (valid 60 s; refresh with `POST /qr/issue`)
> 5. Listen to the socket for `bag_collected`, `street_progress`, `boss_progress`, `worker_hero`, `heat_alert` and `boss_defeated`.
> To trigger the street events without a worker: `curl -X POST http://<ip>:8000/api/v1/admin/demo/step/collect` (also `heat_extreme`, `boss_win`, `reset`).
> For `image_phash`, send any stable fingerprint of the photo (e.g. a 64-bit hash as a hex string). The same value twice on the same day counts as a duplicate.
> Tell me what events or fields you're missing; I'll add without breaking anything.

## 6. Message for Chaima

> Hi Chaima! For the server-side fallback (`POST /api/v1/vision/classify`, spec §8.6), please put these files in `backend/vision_model/` in the repo:
> 1. **`model.onnx`**: your exported model (say whether it's YOLOv8 detection or classification, and the opset).
> 2. **`labels.json`**: class index → one of exactly `pet`, `can`, `cardboard`, `glass`, `organic` (e.g. `{"0":"pet","1":"can",...}`).
> 3. **`preprocess.json`**:
>    - `input_size` (e.g. 640) and resize mode (letterbox or stretch)
>    - colour order (RGB/BGR)
>    - `scale` (255?), `mean`, `std`
>    - output layout
>    - NMS thresholds `conf` and `iou`
> 4. **`predict.py`** with `predict(image: PIL.Image.Image) -> list[dict]`, where each dict is `{"label": "pet", "confidence": 0.93, "bbox": [x1,y1,x2,y2]}`. This is the reference implementation the backend will call as-is, with `onnxruntime` and `numpy` only.
> 5. A few test images with the expected label, so I can check the server gives the same answer as the phone.
>
> The game sends your on-device result to `POST /scans` as `{material, confidence, image_phash}`. The server is only a fallback if on-device inference fails during the demo.

---

### Where things are

- `backend/`: API (`app/`), tests, seed and `config_demo.yaml` (all DEMO values).
- `n8n/`: workflows, payloads, README.
- `rafiq/`: brain, text CLI, Pipecat bot, prompts, eval.
- `dashboard/`: the two pages.
- `scripts/`: demo runner, fixtures/contract/workflow generators, n8n checker.
- `docs/`: SPEC, DECISIONS, API_CONTRACT.

Venvs: `.venv` (backend, text mode, tests) and `.venv-voice` (Pipecat only).
