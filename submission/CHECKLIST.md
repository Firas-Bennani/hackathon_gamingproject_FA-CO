> **Everything is submitted on GitHub:** https://github.com/Firas-Bennani/hackathon_gamingproject_FA-CO/tree/integration
> (branch `integration`: Unity game, backend, Rafiq, n8n, collaborator platform, docs and this submission folder).

# ReMedina — submission checklist

Tick each box on the demo laptop. Paths are from the backend repo root unless marked *game repo* (`C:/ReMedina/repo`).

## 1. Builds
- [ ] **Install the Android Build Support module** (Unity Hub → Unity 6000.7.0f1 → Add modules → Android Build Support + OpenJDK + SDK/NDK). It is missing, so no APK has been built yet.
- [ ] Android APK built from the game repo (`game/`, branch `game-integration`, scenes S1–S7 + `W_WorkerMode` in the build list; player settings already set: `com.remedina.game`, IL2CPP ARM64, minSdk 26, HTTP allowed) and saved as **`builds/ReMedina.apk`**. `builds/` is **git-ignored** (`.gitignore`), never commit it; share it by USB or a Drive link.
- [ ] APK installs on the demo phone; camera and location permissions granted; T1 scan of a real bottle gives Plastikor.
- [ ] **Windows build** of the game (the demo fallback, and the S5–S7 device in the demo script) saved under `builds/`, runs on the laptop with server URL `http://localhost:8000`.
- [ ] Product name in the builds, app icon and splash is **ReMedina** (not ReLoop).

## 2. Backend, n8n, Rafiq (laptop)
- [ ] `.env` present (keys: `ANTHROPIC_API_KEY`, `ANTHROPIC_N8N_KEY`, `GROQ_API_KEY`, `N8N_SHARED_SECRET`, `QR_SECRET`); `DEMO_CLOCK` set if the demo is not at 07:30.
- [ ] Tests: `.venv\Scripts\python -m pytest backend/tests rafiq/tests -q` all pass.
- [ ] Backend reachable from the phone: `powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1` (uvicorn on 0.0.0.0:8000, prints the LAN URLs; also `GET /api/v1/server-info`).
- [ ] n8n: `powershell -ExecutionPolicy Bypass -File .\start_n8n.ps1` → http://localhost:5678; `.venv\Scripts\python scripts\check_n8n.py --prepare --agents` all green.
- [ ] Vision models installed: `.venv\Scripts\python scripts\install_vision_model.py` (YOLO) and `.venv\Scripts\python scripts\install_clip_model.py` (CLIP, 89 MB). Check `curl http://localhost:8000/api/v1/vision/status` → `"yolo": "ok"`, CLIP `ready`.
- [ ] Rafiq voice: `.venv-voice\Scripts\python rafiq\bot.py` → http://localhost:7860, headset mic tested; `text_cli.py` tested as fallback.
- [ ] Before the demo: `demo/reset` (boss back to 820/1000 kg); never press *New week* in rehearsal.
- [ ] Demo dry run: `.venv\Scripts\python scripts\run_demo.py` → 26/26, then `POST /api/v1/admin/demo/reset` + `demo/step/morning`.

## 3. Network
- [ ] Windows firewall: allow inbound TCP **8000** (backend) for the private network — e.g. `New-NetFirewallRule -DisplayName "ReMedina 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private` (admin PowerShell). Remove it after the hackathon.
- [ ] Phone and laptop on the **same Wi-Fi or the same hotspot**; network profile set to *Private*.
- [ ] Laptop IP noted (`ipconfig` or `/api/v1/server-info`); in the game, **⚙ settings gear → server URL** = `http://<laptop-ip>:8000` → *Test connection* OK → *Save*. No "Offline — saved locally" toast in S3.
- [ ] Hotspot fallback tested once (new IP typed in the game settings).

## 4. Submission material
- [ ] `submission/GDD.md`, `submission/DEMO_SCRIPT.md`, `submission/CHECKLIST.md` reviewed by the team.
- [x] Game play-test screenshots in **`submission/screenshots/game/`** (21: S1–S7 + worker mode, from the editor).
- [ ] Add: the same from the phone build, the Rafiq call (captions) and the platform (AI card, end of mission with YOLO boxes, payments; copy from `docs/screenshots/collab/`).
- [ ] **Video** (≤ 3 min, the demo script) recorded, uploaded, link added to the submission form; a local copy kept as the no-internet fallback.
- [ ] Repo: everything merged on branch **`integration`** (backend repo: `master` today; game repo: `game-integration` today; that branch does not exist yet in either repo), tests green on that branch. No push without the team's go.
- [ ] Darija texts and recordings reviewed by a native speaker (fixed lines, knowledge base, pronunciation); DEMO data labelled as DEMO.

## 5. Secrets and after the hackathon
- [ ] Secrets check before any push / zip: `git ls-files | findstr /i ".env"` shows only `.env.example`; `git grep -n -I -E "sk-ant-|gsk_" ` returns nothing; `start_n8n.ps1` is not tracked; no keys in screenshots or the video.
- [ ] `.mcp.json` and local settings not committed.
- [ ] **After the hackathon: delete the Anthropic API key(s)** in the Anthropic Console (`ANTHROPIC_API_KEY` and `ANTHROPIC_N8N_KEY`), rotate the Groq key, delete the n8n Anthropic credential, regenerate `N8N_SHARED_SECRET` / `QR_SECRET`, remove the firewall rule.
