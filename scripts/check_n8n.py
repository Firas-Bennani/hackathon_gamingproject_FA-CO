"""Call every n8n webhook with its test payload and report status + response time (target < 300 ms).

  .venv/Scripts/python scripts/check_n8n.py [--n8n http://localhost:5678] [--backend http://localhost:8000/api/v1]
                                            [--secret change-me] [--prepare] [--agents]

--prepare : reset the demo and run the 'morning' step first so a real mission id exists (MODIFIES demo data).
--agents  : also call the agent webhooks (heat guardian, wellbeing) - they may call Claude (costs tokens).
Reads N8N_BASE_URL / N8N_SHARED_SECRET / BACKEND_URL from the environment or .env when flags are omitted.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PAYLOADS = ROOT / "n8n" / "test_payloads"
ORDER = ["wf_tool_profile", "wf_tool_availability", "wf_tool_heat", "wf_tool_missions", "wf_tool_price",
         "wf_tool_contest", "wf_tool_accept", "wf_tool_decline", "wf_tool_shade", "wf_tool_unwell", "wf_tool_end"]
AGENTS = ["wf_agent_heat_guardian", "wf_agent_heat_guardian_override", "wf_agent_wellbeing"]


def dotenv() -> dict[str, str]:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.split("#", 1)[0].strip()
    return env


def main() -> int:
    env = {**dotenv(), **os.environ}
    ap = argparse.ArgumentParser()
    ap.add_argument("--n8n", default=env.get("N8N_BASE_URL") or "http://localhost:5678")
    ap.add_argument("--backend", default=env.get("BACKEND_URL") or "http://localhost:8000/api/v1")
    ap.add_argument("--secret", default=env.get("N8N_SHARED_SECRET") or "change-me")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--agents", action="store_true")
    a = ap.parse_args()

    mission_id = None
    with httpx.Client(timeout=10) as c:
        try:
            if a.prepare:
                c.post(f"{a.backend}/admin/demo/reset")
                mission_id = c.post(f"{a.backend}/admin/demo/step/morning").json()["mission"]["mission_id"]
            else:
                ms = c.get(f"{a.backend}/workers/w-am-salah/missions/available").json().get("missions", [])
                mission_id = ms[0]["mission_id"] if ms else None
        except Exception as e:  # noqa: BLE001
            print(f"WARN backend not reachable ({e!r}); mission tools will fail")
    if not mission_id:
        print("WARN no offered mission for w-am-salah; run with --prepare")

    rows, failures = [], 0
    names = ORDER + (AGENTS if a.agents else [])
    with httpx.Client(timeout=5) as c:
        for name in names:
            spec = json.loads((PAYLOADS / f"{name}.json").read_text(encoding="utf-8"))
            body = json.loads(json.dumps(spec["body"]).replace("REPLACE_WITH_MISSION_ID", mission_id or "none"))
            url = a.n8n.rstrip("/") + spec["path"]
            t0 = time.perf_counter()
            try:
                r = c.post(url, json=body, headers={"X-ReLoop-Key": a.secret})
                ms = (time.perf_counter() - t0) * 1000
                ok = r.status_code == 200
                snippet = r.text[:90].replace("\n", " ")
                status = r.status_code
            except httpx.HTTPError as e:
                ms, ok, status, snippet = (time.perf_counter() - t0) * 1000, False, "ERR", repr(e)[:90]
            slow = ok and ms > 300 and name.startswith("wf_tool")
            failures += (not ok)
            rows.append((name, status, ms, ok, slow, snippet))
            print(f"{'OK  ' if ok else 'FAIL'} {'SLOW' if slow else '    '} {name:34s} {status!s:4s} {ms:7.0f} ms  {snippet}")
        # secret check: a call without the header must be rejected
        spec = json.loads((PAYLOADS / "wf_tool_profile.json").read_text(encoding="utf-8"))
        try:
            r = c.post(a.n8n.rstrip("/") + spec["path"], json=spec["body"])
            rejected = r.status_code == 401
        except httpx.HTTPError:
            rejected = False
        print(f"{'OK  ' if rejected else 'FAIL'}      secret check (no X-ReLoop-Key -> 401)")
        failures += (not rejected)
    tool_ms = [r[2] for r in rows if r[0].startswith("wf_tool") and r[3]]
    if tool_ms:
        print(f"\ntool latency: avg {sum(tool_ms)/len(tool_ms):.0f} ms, max {max(tool_ms):.0f} ms (target < 300 ms)")
    print(f"{len(rows) + 1 - failures}/{len(rows) + 1} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
