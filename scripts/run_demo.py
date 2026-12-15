"""Run the whole demo (spec §13 + §16) against a running API and print one PASS/FAIL line per step.

  .venv/Scripts/python scripts/run_demo.py [--base http://localhost:8000/api/v1] [--no-ws]

Needs the backend running (uvicorn). Resets the demo data first and again at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import time

import httpx
from pathlib import Path

import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  - ' + detail) if detail else ''}", flush=True)


class WSListener:
    """Collects WebSocket events in a background thread (optional)."""

    def __init__(self, url: str):
        self.url, self.events, self.ok = url, [], False
        self._stop = False
        self.t = threading.Thread(target=lambda: asyncio.run(self._run()), daemon=True)

    async def _run(self):
        try:
            import websockets
            async with websockets.connect(self.url) as ws:
                self.ok = True
                while not self._stop:
                    try:
                        self.events.append(json.loads(await asyncio.wait_for(ws.recv(), 0.5)))
                    except asyncio.TimeoutError:
                        continue
        except Exception as e:  # noqa: BLE001
            self.error = repr(e)

    def start(self):
        self.t.start()
        deadline = time.time() + 6  # Windows 'localhost' may try IPv6 first (slow)
        while time.time() < deadline and not self.ok and not hasattr(self, "error"):
            time.sleep(0.1)
        time.sleep(0.3)

    def types(self):
        return [e.get("type") for e in self.events]

    def stop(self):
        self._stop = True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.environ.get("BACKEND_URL", "http://localhost:8000/api/v1"))
    ap.add_argument("--no-ws", action="store_true")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    c = httpx.Client(base_url=base, timeout=10)
    try:
        r = c.post("/admin/demo/reset")
        check("reset", r.status_code == 200, f"HTTP {r.status_code}")
    except httpx.HTTPError as e:
        check("backend reachable", False, f"{e!r} - start it: uvicorn app.main:app --app-dir backend")
        return 1

    ws = None
    if not a.no_ws:
        ws_url = base.replace("http", "ws", 1) + "/ws/neighbourhood/bab-souika"
        ws = WSListener(ws_url)
        ws.start()
        check("websocket connected", ws.ok, ws_url if ws.ok else getattr(ws, "error", ""))

    r = c.post("/admin/demo/step/morning").json()
    m = r.get("mission", {})
    check("morning: heat normal + 14-home mission for Am Salah",
          r.get("heat_level") == "normal" and m.get("homes") == 14 and m.get("worker_id") == "w-am-salah",
          f"mission={m.get('mission_id')} window={m.get('window')} total={m.get('total_tnd')} TND")
    mid = m.get("mission_id")

    # Rafiq tool path (what the voice agent will call)
    tools = c.post("/rafiq/tools/list_available_missions", json={"worker_id": "w-am-salah"}).json()
    price = c.post("/rafiq/tools/get_price_breakdown", json={"mission_id": mid}).json()
    check("rafiq tools: missions + price breakdown",
          bool(tools.get("missions")) and price.get("total") == tools["missions"][0]["total_tnd"],
          f"lines={[ln['key'] for ln in price.get('lines', [])]}")

    # scan_live: simulate the game scanning a real bottle
    s = c.post("/scans", json={"citizen_id": "cit-yasmine", "material": "pet", "confidence": 0.95,
                               "image_phash": f"demo-{int(time.time())}"}).json()
    check("scan_live: Pollueur appears", s.get("pollueur", {}).get("type") == "plastikor", f"scan={s.get('scan_id')}")
    srt = c.post(f"/scans/{s['scan_id']}/sort", json={"chosen_bin": "pet", "time_ms": 1700}).json()
    check("scan_live: sorted correctly", srt.get("correct") is True)

    r = c.post("/admin/demo/step/collect").json()
    check("collect: QR validated, points credited, street 34 -> 37",
          r.get("qr_validated") and r.get("points_credited", 0) > 0 and r.get("progress_before") == 34
          and r.get("progress_pct") == 37, f"points={r.get('points_credited')}")

    c.post(f"/missions/{mid}/accept", json={"worker_id": "w-am-salah"})
    r = c.post("/admin/demo/step/heat_extreme").json()
    check("heat_extreme: missions paused", r.get("level") == "extreme" and mid in r.get("affected_missions", []),
          f"affected={r.get('affected_missions')}")
    avail = c.get("/workers/w-am-salah/missions/available").json()
    check("heat_extreme: no missions offered", avail.get("missions") == [])

    r = c.post("/admin/demo/step/unwell").json()
    shade = (r.get("shade") or [{}])[0]
    check("unwell: nearest shade + contact alerted", r.get("contact_alerted") is True and bool(shade),
          f"{shade.get('name')} ({shade.get('minutes')} min)")

    r = c.post("/admin/demo/step/boss_win").json()
    check("boss_win: boss defeated", r.get("defeated") is True)

    sup = c.get("/collab/partner-recycler-todo/supply").json()
    check("dashboard: supply + split", sup.get("total_kg", 0) > 0 and sup.get("split", {}).get("worker") == 0.8)

    if ws:
        time.sleep(1.0)
        ws.stop()
        need = ["pollueur_spawned", "bag_collected", "street_progress", "worker_hero", "heat_alert", "boss_defeated"]
        missing = [t for t in need if t not in ws.types()]
        check("websocket events received", not missing, f"missing={missing}" if missing else f"{len(ws.events)} events")

    r = c.post("/admin/demo/step/reset")
    check("reset (replayable)", r.status_code == 200 and
          c.get("/neighbourhoods/bab-souika").json().get("progress_pct") == 34)

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} steps passed" + (f"; FAILED: {failed}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
