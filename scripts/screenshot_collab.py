"""Screenshot every page of the collaborator platform in FR / EN / AR at laptop and tablet size (headless Chrome)
and check the layout (no horizontal overflow, Arabic is right-to-left). RESETS the demo data first.

    .venv/Scripts/python scripts/screenshot_collab.py [--base http://127.0.0.1:8000] [--out docs/screenshots/collab]

Needs the backend running. Writes <out>/<lang>_<size>_<nn>_<page>.png and <out>/report.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx
from pathlib import Path as _P

import sys as _sys  # noqa: E402
_sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cdp import Chrome  # noqa: E402

SIZES = {"laptop": (1440, 900), "tablet": (820, 1180)}
LANGS = ["fr", "en", "ar"]
PAGES = ["supply", "create", "collaborators", "history", "payments", "reports", "end"]
PLAST = "collab-plastique-ben-arous"


def prepare(api: httpx.Client, missions_needed: int) -> None:
    """Demo story so every page has data: morning, need published + paid, one mission released (yes), one disputed
    (no), then enough missions accepted by Am Salah so each end-of-mission screenshot run has its own."""
    assert api.post("/admin/demo/reset").status_code == 200
    for step in ("morning", "collab_publish_need", "collab_end_of_mission", "payment_check_yes", "payment_check_no"):
        r = api.post(f"/admin/demo/step/{step}")
        assert r.status_code == 200, (step, r.text)
    order = api.get(f"/collab/{PLAST}/orders").json()[0]
    accepted = 0
    for m in order["missions"]:
        if accepted >= missions_needed:
            break
        if m["status"] == "offered":
            r = api.post(f"/missions/{m['mission_id']}/accept", json={"worker_id": "w-am-salah"})
            accepted += r.status_code == 200
    # a declared-waste order for the wood workshop (history / payments not empty for the second profile)
    dest = api.post("/collab/collab-bois-manouba/recommendations/demo-palettes-oued-ellil/use").json()["partner_id"]
    o = api.post("/collab/collab-bois-manouba/orders", json={"kind": "waste", "material": "wood", "quantity": 120,
                                                              "unit": "kg", "to_partner_id": dest,
                                                              "text": "120 kg de chutes de bois"}).json()
    api.post(f"/collab/orders/{o['order_id']}/pay", json={"card_last4": "4242"})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "collab"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    api = httpx.Client(base_url=a.base + "/api/v1", timeout=30)
    prepare(api, missions_needed=len(LANGS) * len(SIZES))
    report: list[dict] = []
    with Chrome() as ch:
        for lang in LANGS:
            for size, (w, h) in SIZES.items():
                ch.size(w, h)  # desktop-style viewport: window.innerWidth stays the real width
                for n, page in enumerate(PAGES, 1):
                    shots = [(f"{n:02d}_{page}", None)]
                    if page == "create":
                        shots = [(f"{n:02d}a_create_ai_card", "create_ai"), (f"{n:02d}b_create_checkout", "checkout")]
                    if page == "end":
                        shots = [(f"{n:02d}a_end_select", None), (f"{n:02d}b_end_photos", "end_photos"),
                                 (f"{n:02d}c_end_pay_cash", "end_submit"), (f"{n:02d}d_end_rafiq_call", "end_cash")]
                    ch.goto(f"{a.base}/dashboard/index.html?lang={lang}&profile={PLAST}&t={time.time()}#/{page}")
                    ch.wait(f"document.body.dataset.rendered === '{page}'")
                    for name, action in shots:
                        if action == "create_ai":
                            ch.js("ReMedina.setText(ReMedina.S.profile.example_text[ReMedina.S.lang]); ReMedina.aiRead()")
                            ch.wait("document.querySelector('.ai') && document.querySelector('#publish')")
                        elif action == "checkout":
                            ch.js("ReMedina.publish()")
                            ch.wait("!document.getElementById('modal').hidden")
                        elif action == "end_photos":
                            mid = ch.js("document.querySelector('[data-mid]') && document.querySelector('[data-mid]').dataset.mid")
                            if not mid:
                                raise RuntimeError("no arriving mission for the end-of-mission screenshots")
                            ch.js(f"ReMedina.selectMission('{mid}')")
                            ch.wait("document.querySelector('#phDemo')")
                            ch.js("ReMedina.addPhotoFromUrl('demo_delivery.jpg')")
                            ch.wait("ReMedina.S.end.photos.length && ReMedina.S.end.photos.every(p => p.det)"
                                    " && document.querySelector('.counted')")
                        elif action == "end_submit":
                            ch.js("ReMedina.submitEnd()")
                            ch.wait("document.querySelector('#cashPaid')")
                        elif action == "end_cash":
                            ch.js("ReMedina.cashPaid()")
                            ch.wait("document.querySelector('#simYes')")
                        time.sleep(0.5)  # images / canvases painted
                        info = ch.js("({overflow: document.documentElement.scrollWidth > window.innerWidth + 1,"
                                     " dir: document.documentElement.dir, scrollW: document.documentElement.scrollWidth,"
                                     " navRight: (() => { const n = document.querySelector('nav button'),"
                                     " m = document.querySelector('main'); return n && m ?"
                                     " n.getBoundingClientRect().left > m.getBoundingClientRect().left : null })()})",
                                     await_promise=False)
                        path = out / f"{lang}_{size}_{name}.png"
                        ch.shot(path)
                        report.append({"file": path.name, "lang": lang, "size": size, "page": page, **info})
                        print(f"{'OVERFLOW' if info['overflow'] else 'ok':8s} {path.name}", flush=True)
                    if page == "create":
                        ch.js("document.getElementById('modal').hidden = true")
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    bad = [r for r in report if r["overflow"]]
    rtl_bad = [r for r in report if r["lang"] == "ar" and r["dir"] != "rtl"]
    print(f"\n{len(report)} screenshots, {len(bad)} with horizontal overflow, {len(rtl_bad)} Arabic pages not RTL")
    api.post("/admin/demo/reset")
    return 1 if bad or rtl_bad else 0


if __name__ == "__main__":
    sys.exit(main())
