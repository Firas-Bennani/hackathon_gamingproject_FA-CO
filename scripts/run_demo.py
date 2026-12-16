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

    # Part D: delivery + daily payment
    # accept -> mission_assigned (WS) + admin list; deliver (verified at the partner, cash payout recorded);
    # confirmation_call (Rafiq summary, n8n or direct Pipecat); weekly invoice; micro-point end-of-day payouts.
    # Ends with reset + morning so heat_extreme below still has an accepted mission to pause.
    r = c.post(f"/missions/{mid}/accept", json={"worker_id": "w-am-salah"})
    admin = c.get("/admin/missions", params={"status": "accepted"}).json()
    row = next((x for x in admin if x.get("mission_id") == mid), {})
    time.sleep(0.5 if ws else 0)
    ws_ok = ws is None or not ws.ok or "mission_assigned" in ws.types()
    check("accept: mission_assigned + admin missions list",
          r.status_code == 200 and row.get("worker_display") == "Am Salah" and ws_ok,
          f"status={row.get('status')} ws={'ok' if ws_ok else 'missing mission_assigned'}")
    d = c.post("/admin/demo/step/deliver").json()
    earn = c.get("/workers/w-am-salah/earnings").json()
    check("deliver: delivered_verified + cash payout recorded + paid today",
          d.get("status") == "delivered_verified" and d.get("payout", {}).get("ok") is True
          and earn.get("paid_today", 0) > 0 and earn.get("due_unpaid") == 0,
          f"pay={d.get('amount_to_pay')} TND vision={d.get('verification', {}).get('vision_status')}")
    cc = c.post("/admin/demo/step/confirmation_call").json()
    sm = cc.get("summary", {})
    parts = sum(round(x["subtotal"] * 1000) for x in sm.get("lines", [])) + \
        sum(round(x["amount"] * 1000) for x in sm.get("extras", []))
    check("confirmation_call: summary lines + extras == total, call queued",
          bool(sm.get("lines")) and parts == round(sm.get("total", -1) * 1000) and sm.get("paid") is True
          and bool(cc.get("call")), f"via={cc.get('call', {}).get('via')} status={cc.get('call', {}).get('status')}")
    inv = c.get("/collab/partner-recycler-todo/invoice").json()
    t = inv.get("totals", {})
    check("weekly invoice: 5% + 3% + 12% of the week's verified missions",
          any(x.get("mission_id") == mid for x in inv.get("lines", [])) and round(
              (t.get("protection", 0) + t.get("equipment", 0) + t.get("platform", 0)) * 1000) == round(
              t.get("invoiced", -1) * 1000), f"week={inv.get('week')} invoiced={t.get('invoiced')} TND")
    mp = c.get("/micropoints/mp-bab-souika/daily-payouts").json()
    due = mp.get("totals", {}).get("due", 0)
    pay = c.post("/micropoints/mp-bab-souika/payout", json={"worker_id": "w-moussa"}).json()
    check("micro-point: end-of-day payout from the cash float",
          due > 0 and pay.get("total_paid") == due, f"due={due} paid={pay.get('total_paid')}")

    # Collaborator platform (decision #67): need -> DEMO deposit (20% kept, 80% held) -> missions -> end of mission
    # with photo + AI count -> cash -> Rafiq payment check: yes releases the hold, no opens a dispute paid by the hold
    co = "collab-plastique-ben-arous"
    r = c.post("/admin/demo/step/collab_publish_need").json()
    t = c.get(f"/collab/{co}/payments").json().get("totals", {})
    check("collab_publish_need: AI read the text, deposit paid, 80% held, missions offered",
          r.get("parsed", {}).get("material") == "pet" and r.get("missions", 0) >= 1
          and round((t.get("held_now", 0) + t.get("remedina_20", 0)) * 1000) == round(t.get("deposits_paid", -1) * 1000),
          f"missions={r.get('missions')} deposit={r.get('deposit')} held={t.get('held_now')} TND")
    r = c.post("/admin/demo/step/collab_end_of_mission").json()
    check("collab_end_of_mission: verified, AI count, pay in CASH, payment_check call queued",
          r.get("status") == "delivered_verified" and r.get("cash_only") is True
          and r.get("escrow", {}).get("status") == "cash_declared" and bool(r.get("call")),
          f"cash={r.get('amount_to_pay_cash')} TND ai={r.get('ai_counted')} vision={r.get('vision_status')} "
          f"call={r.get('call', {}).get('via')}")
    r = c.post("/admin/demo/step/payment_check_yes").json()
    check("payment_check_yes: worker confirmed -> hold released to the collaborator",
          r.get("answer") == "yes" and r.get("escrow", {}).get("status") == "released",
          f"released={r.get('released')} TND")
    r = c.post("/admin/demo/step/payment_check_no").json()
    alerts = c.get("/admin/alerts", params={"kind": "payment_dispute"}).json()
    check("payment_check_no: payment_dispute, hold pays the worker via the micro-point, supervisor alert",
          r.get("answer") == "no" and r.get("mission_status") == "payment_dispute" and bool(alerts)
          and r.get("payments", {}).get("disputes") == 1, f"{r.get('amount')} TND via {r.get('micropoint_name')}")
    c.post("/admin/demo/reset")
    mid = c.post("/admin/demo/step/morning").json().get("mission", {}).get("mission_id")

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

    # Part F: nearby missions (no work in Bab Souika -> Rafiq suggests the nearest areas that have work)
    r = c.post("/admin/demo/step/no_mission_here").json()
    nb = (r.get("nearby") or {}).get("suggestions") or []
    dists = [s.get("distance_km", 99) for s in nb]
    check("no_mission_here: 0 missions in Bab Souika", r.get("bab_souika_missions") == 0,
          f"heat={r.get('heat_level')} clock={r.get('demo_clock')}")
    check("no_mission_here: 1-2 nearby suggestions, nearest first, within 2.5 km",
          1 <= len(nb) <= 2 and dists == sorted(dists) and all(d <= 2.5 for d in dists),
          ", ".join(f"{s.get('area_label')} {s.get('distance_km')} km {s.get('minutes')} min" for s in nb)
          or f"reason={(r.get('nearby') or {}).get('reason')}")
    tl = c.post("/rafiq/tools/find_missions_nearby", json={"worker_id": "w-am-salah"}).json()
    check("no_mission_here: Rafiq tool find_missions_nearby agrees",
          [s.get("mission_id") for s in tl.get("suggestions", [])] == [s.get("mission_id") for s in nb])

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
