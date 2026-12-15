"""Create the n8n Anthropic credential from .env WITHOUT typing the key into n8n (decision #64), then publish the two
agent workflows that use it (heat guardian, wellbeing).

    # 1. stop n8n first (the CLI and a running n8n must not write the same SQLite database at the same time)
    .venv/Scripts/python scripts/setup_n8n_credential.py
    # 2. start n8n again: powershell -ExecutionPolicy Bypass -File .\\start_n8n.ps1

- Reads ANTHROPIC_N8N_KEY from .env (dedicated hackathon key; never printed, logged or committed).
- Writes a temporary credential JSON OUTSIDE the repo (id rmdnAnthropic0001, type anthropicApi), imports it with
  `n8n import:credentials` (n8n encrypts it with its own key), and deletes the file in all cases.
- The "Claude Haiku" nodes of wf_agent_heat_guardian / wf_agent_wellbeing already reference this credential id
  (scripts/gen_n8n_workflows.py ANTHROPIC_CREDENTIAL), so no node needs to be edited by hand.
- Delete the key "reloop-n8n-hackathon" in the Anthropic Console after the hackathon (by 30 Dec 2026).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
sys.path.insert(0, str(ROOT / "scripts"))
from envload import is_set, load_env  # noqa: E402

CRED_ID = "rmdnAnthropic0001"
CRED_NAME = "Anthropic (ReMedina n8n, delete after hackathon)"
AGENT_IDS = None  # filled from n8n/workflows at runtime


def n8n_cli(args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(ROOT / "start_n8n.ps1"), "-Cli", args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, timeout=300)


def n8n_running() -> bool:
    import httpx
    try:
        return httpx.get("http://127.0.0.1:5678/healthz", timeout=2).status_code == 200
    except Exception:  # noqa: BLE001
        return False


def agent_ids() -> list[str]:
    ids = []
    for f in ("wf_agent_heat_guardian.json", "wf_agent_wellbeing.json"):
        ids.append(json.loads((ROOT / "n8n" / "workflows" / f).read_text(encoding="utf-8"))["id"])
    return ids


def import_credential(key: str, cli=n8n_cli) -> bool:
    tmp_dir = Path(tempfile.mkdtemp(prefix="remedina_cred_"))
    path = tmp_dir / "anthropic_credential.json"
    try:
        path.write_text(json.dumps([{"id": CRED_ID, "name": CRED_NAME, "type": "anthropicApi",
                                     "data": {"apiKey": key}}]), encoding="utf-8")
        r = cli(f"import:credentials --input={path.as_posix()}")
        ok = r.returncode == 0 and "error" not in (r.stdout + r.stderr).lower()
        # never echo the CLI output verbatim (it could contain the file content on some errors)
        print("credential import:", "OK" if ok else f"FAILED (exit {r.returncode})")
        return ok
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)  # the temporary file never survives


def main() -> int:
    load_env()  # shared loader rafiq/envload.py (UTF-8 / BOM / UTF-16, quotes, empty shell var, duplicates)
    import os
    if not is_set("ANTHROPIC_N8N_KEY"):  # is_set takes the variable NAME (bug fixed: it was given the value)
        print("ERROR: ANTHROPIC_N8N_KEY is missing in .env. Add the dedicated n8n key (Anthropic Console, name it "
              "'reloop-n8n-hackathon'), then run this script again.", file=sys.stderr)
        return 2
    key = os.environ["ANTHROPIC_N8N_KEY"].strip()
    if n8n_running():
        print("ERROR: n8n is running on :5678. Stop it first (close its window / Ctrl+C), then run this again.",
              file=sys.stderr)
        return 3
    if not import_credential(key):
        return 1
    failed = []
    for wid in agent_ids():
        r = n8n_cli(f"publish:workflow --id={wid}")
        good = r.returncode == 0 and "cannot publish" not in (r.stdout + r.stderr).lower()
        print(f"publish {wid}:", "OK" if good else "FAILED")
        if not good:
            failed.append(wid)
    print("Done. Start n8n again: powershell -ExecutionPolicy Bypass -File .\\start_n8n.ps1")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
