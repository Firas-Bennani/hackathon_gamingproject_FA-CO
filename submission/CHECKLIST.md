# ReMedina — submission checklist

Tick each box on the demo laptop. Paths are from the backend repo root unless marked *game repo* (`C:/ReMedina/repo`).

## 1. Builds
- [ ] Android APK built from the game (Unity, branch `integration`) and saved as **`builds/ReMedina.apk`**. **Not in git** (check `git check-ignore builds/ReMedina.apk`; add `builds/` to `.gitignore` if it prints nothing). Share it by USB / Drive link.
- [ ] APK installs on the demo phone; camera permission granted; YOLO scan works on a real bottle.
- [ ] Windows build of the game (fallback) runs on the laptop and reaches `http://localhost:8000`.
- [ ] Product name in the builds, app icon and splash is **ReMedina** (not ReLoop).

## 2. Backend, n8n, Rafiq (laptop)
- [ ] `.env` present (keys: `ANTHROPIC_API_KEY`, `ANTHROPIC_N8N_KEY`, `GROQ_API_KEY`, `N8N_SHARED_SECRET`, `QR_SECRET`); `DEMO_CLOCK` set if the demo is not at 07:30.
- [ ] Tests: `.venv\Scripts\python -m pytest backend/tests rafiq/tests -q` all pass.
- [ ] Backend reachable from the phone: `.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`
- [ ] n8n: `powershell -ExecutionPolicy Bypass -File .\start_n8n.ps1` → http://localhost:5678; `.venv\Scripts\python scripts\check_n8n.py --prepare --agents` all green.
- [ ] Vision model installed: `.venv\Scripts\python scripts\install_vision_model.py` (the platform shows YOLO boxes on *Photo démo*).
- [ ] Rafiq voice: `.venv-voice\Scripts\python rafiq\bot.py` → http://localhost:7860, headset mic tested; `text_cli.py` tested as fallback.
- [ ] Demo dry run: `.venv\Scripts\python scripts\run_demo.py` → 26/26, then `POST /api/v1/admin/demo/reset` + `demo/step/morning`.

## 3. Network
- [ ] Windows firewall: allow inbound TCP **8000** (backend) for the private network — e.g. `New-NetFirewallRule -DisplayName "ReMedina 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private` (admin PowerShell). Remove it after the hackathon.
- [ ] Phone and laptop on the **same Wi-Fi or the same hotspot**; network profile set to *Private*.
- [ ] Laptop IP noted (`ipconfig`); **server URL in the game settings** = `http://<laptop-ip>:8000`; game shows live points / street %.
- [ ] Hotspot fallback tested once (new IP typed in the game settings).

## 4. Submission material
- [ ] `submission/GDD.md`, `submission/DEMO_SCRIPT.md`, `submission/CHECKLIST.md` reviewed by the team.
- [ ] Screenshots in **`submission/screenshots/`**: S1–S7 from the game, Rafiq call (captions), platform (AI card, end of mission with YOLO boxes, payments). Platform shots can be copied from `docs/screenshots/collab/`.
- [ ] **Video** (≤ 3 min, the demo script) recorded, uploaded, link added to the submission form; a local copy kept as the no-internet fallback.
- [ ] Repo: everything merged on branch **`integration`** (backend repo and game repo), tests green on that branch. No push without the team's go.
- [ ] Darija texts and recordings reviewed by a native speaker (fixed lines, knowledge base, pronunciation); DEMO data labelled as DEMO.

## 5. Secrets and after the hackathon
- [ ] Secrets check before any push / zip: `git ls-files | findstr /i ".env"` shows only `.env.example`; `git grep -n -I -E "sk-ant-|gsk_" ` returns nothing; `start_n8n.ps1` is not tracked; no keys in screenshots or the video.
- [ ] `.mcp.json` and local settings not committed.
- [ ] **After the hackathon: delete the Anthropic API key(s)** in the Anthropic Console (`ANTHROPIC_API_KEY` and `ANTHROPIC_N8N_KEY`), rotate the Groq key, delete the n8n Anthropic credential, regenerate `N8N_SHARED_SECRET` / `QR_SECRET`, remove the firewall rule.
