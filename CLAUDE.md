# ReMedina — project memory (backend + AI)

**Source of truth:** `docs/SPEC.md`. Deviations go in `docs/DECISIONS.md`. Game-facing API in `docs/API_CONTRACT.md` (keep stable; list changes in MORNING_REPORT.md).

## Goal
Hackathon (Tunis, 15–17 Dec 2026). Citizens sort real waste in a UE5 game → hand over to informal workers → workers get fair, explainable pay (80/5/3/12 split) and heat protection via **Rafiq**, a Tunisian Darija voice copilot.

## Stack / layers
- `backend/` FastAPI + SQLAlchemy 2 + Pydantic v2. PostgreSQL in docker, **SQLite fallback** (default `sqlite:///backend/data/reloop.db`). Source of truth for data and money (deterministic: price, split, points, QR, fraud).
- `n8n/` orchestrates ALL AI agents + tool workflows (JSON exports, must be verified in the editor). n8n never computes money/points.
- `rafiq/` Rafiq brain (`brain.py`, Anthropic Messages API, tools via n8n with 2 s timeout → direct backend fallback), `text_cli.py`, `bot.py` (Pipecat voice).
- `dashboard/` collaborator platform (`index.html` + `app.js` + `app.css` + `i18n.json`, FR/EN/AR, decision #67) + collector page.
  Screenshots/RTL check: `scripts/screenshot_collab.py` (headless Chrome via `scripts/cdp.py`). Vision model: `scripts/install_vision_model.py`.

## Commands (Windows, from repo root)
```
python -m venv .venv && .venv/Scripts/pip install -r backend/requirements.txt
.venv/Scripts/python -m pytest backend/tests rafiq/tests -q      # all tests
.venv/Scripts/python -m uvicorn app.main:app --app-dir backend --reload --port 8000
.venv/Scripts/python backend/app/seed/seed.py                    # reset + seed DB
.venv/Scripts/python scripts/run_demo.py                         # demo steps pass/fail
MOCK_MODE=1 → every endpoint returns fixtures from backend/app/mock/fixtures.json
docker compose up -d                                             # postgres + backend + n8n
```

## Conventions
- All DEMO values in `backend/app/seed/config_demo.yaml`; secrets only in `.env` (see `.env.example`).
- API prefix `/api/v1`; string ids (seed uses slugs like `w-am-salah`, `bab-souika`).
- Money: Decimal, rounded to 0.001 TND internally.
- Every price, payment, fund entry, override, contest decision → `audit_log`.
- External services (n8n, Open-Meteo, Groq, Azure, Anthropic) must fail gracefully.
- The LLM never invents prices/missions/places/heat: tools only.
- Local time = `services/clock.local_now()` (honours DEMO_CLOCK / the morning step's 07:30); never datetime.now() for schedules.
- Darija text for TTS is Arabic script only (`rafiq/script_guard.py`); Latin transcriptions only in HTML comments of prompts.
- Entry points load `.env` via `rafiq/envload.py` (`load_env()`, `require_keys()`); never print key values.
- Rafiq turns: `turn_router.py` -> fast path (Haiku) or deliberate path (RAFIQ_THINK_MODEL, structured answer checked by
  `fact_check.py` before speaking). Voice (`voice_brain.BrainProcessor`) and text use the SAME `RafiqBrain`.
- Amounts Rafiq says in code-built sentences use `rafiq/darija_numbers.py`; TTS respellings only in `prompts/pronunciation.yaml`.
- Money: the worker share is DUE at delivery verification and paid by partner/micro-point (`/payout`); ReMedina never holds it.
- Commit small, run tests first. No pushes.

## Current milestone
Overnight build done (M0–M2 tested, M3 text mode tested with a fake LLM, voice skeleton, n8n drafts, dashboard).
Next: keys in .env, docker compose, n8n import/verify, Darija review, recordings, voice tests — see MORNING_REPORT.md.
Voice venv: `.venv-voice` (pipecat-ai 1.18.0, `rafiq/requirements-voice.txt`); run `.venv-voice/Scripts/python rafiq/bot.py`.
TTS: `TTS_PROVIDER=edge` (edge-tts, unofficial, prototype only) or `azure`. Fixed sentences ONLY in `rafiq/prompts/fixed_lines.yaml`,
referenced by id via `rafiq/voice_lines.py` (recording > cache > edge live > holding + caption). Scripts (.venv-voice):
`scripts/pregenerate_audio.py`, `scripts/convert_recordings.py`, `scripts/play_line.py <id>`.
Regenerate after API changes: `scripts/gen_fixtures.py` then `scripts/gen_api_contract.py`.
