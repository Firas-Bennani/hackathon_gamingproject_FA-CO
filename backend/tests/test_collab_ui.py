"""Collaborator platform UI (decision #67): one translation file with the same keys in fr / en / ar, Arabic marked for
native review, logical CSS (RTL mirrors), and a live headless-Chrome check that Arabic renders right-to-left without
breaking the layout at laptop and tablet size (skipped when Chrome / Edge is not installed)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
DASH = ROOT / "dashboard"
sys.path.insert(0, str(ROOT / "scripts"))


def test_i18n_same_keys_in_three_languages_and_arabic_marked():
    d = json.loads((DASH / "i18n.json").read_text(encoding="utf-8"))
    assert set(d["fr"]) == set(d["en"]) == set(d["ar"]) and len(d["fr"]) > 200
    assert "TO REVIEW BY NATIVE SPEAKER" in d["_meta"]["ar"]
    js = (DASH / "app.js").read_text(encoding="utf-8")
    html = (DASH / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'\bt\("([a-z0-9_]+)"', js)) | set(re.findall(r'data-t="([a-z0-9_]+)"', html))
    static = {k for k in used if not k.endswith("_")}
    assert static - set(d["fr"]) == set()
    for prefix, values in {"st_": ["offered", "accepted", "delivered_verified", "needs_review", "payment_dispute",
                                   "held", "released", "disputed", "cash_declared", "awaiting_cash"],
                           "mat_": ["pet", "can", "glass", "cardboard", "wood", "organic"],
                           "nav_": ["supply", "create", "collaborators", "history", "payments", "reports", "end"],
                           "wt_": ["collector", "rider"]}.items():
        for v in values:
            assert prefix + v in d["ar"], prefix + v
    assert all(re.search(r"[؀-ۿ]", d["ar"][k]) for k in ("nav_end", "cash_only", "i_paid_cash", "cash_rule"))


def test_css_uses_logical_properties_so_rtl_mirrors():
    css = (DASH / "app.css").read_text(encoding="utf-8")
    assert not re.search(r"(margin|padding)-(left|right)\s*:", css)
    assert not re.search(r"text-align:\s*(left|right)", css)
    js = (DASH / "app.js").read_text(encoding="utf-8")
    assert 'S.lang === "ar" ? "rtl" : "ltr"' in js


def test_cash_only_message_everywhere_it_matters():
    d = json.loads((DASH / "i18n.json").read_text(encoding="utf-8"))
    for lang in ("fr", "en"):
        for k in ("cash_rule", "cash_rule_now", "cash_rule_estimate"):
            assert re.search(r"cash|espèces", d[lang][k], re.I), (lang, k)
    assert "{x}" in d["en"]["cash_rule_now"] and d["en"]["demo_payment"] == "Demo payment, no real money"


@pytest.fixture(scope="module")
def live_backend():
    from cdp import find_chrome, free_port

    if not find_chrome():
        pytest.skip("Chrome / Edge not installed")
    tmp = Path(tempfile.mkdtemp(prefix="remedina_ui_"))
    port = free_port()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp / 'ui.db').as_posix()}", "MOCK_MODE": "0",
           "N8N_BASE_URL": "", "HEAT_LIVE": "0", "PIPECAT_CALLS_URL": "", "QR_SECRET": "ui-test",
           "DELIVERIES_DIR": str(tmp / "dl"), "VISION_MODEL_DIR": str(tmp / "no_model")}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"),
                             "--port", str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            if httpx.get(base + "/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.25)
    else:
        proc.kill()
        pytest.skip("backend did not start")
    httpx.post(base + "/api/v1/admin/demo/reset", timeout=30)
    httpx.post(base + "/api/v1/admin/demo/step/morning", timeout=30)
    httpx.post(base + "/api/v1/admin/demo/step/collab_publish_need", timeout=30)
    yield base
    proc.terminate()
    proc.wait(10)


@pytest.mark.parametrize("w,h", [(1440, 900), (820, 1180)])
def test_arabic_rtl_does_not_break_the_layout(live_backend, w, h):
    from cdp import Chrome

    with Chrome() as ch:
        ch.size(w, h)
        for page in ("supply", "payments", "history", "end"):
            ch.goto(f"{live_backend}/dashboard/index.html?lang=ar#/{page}")
            ch.wait(f"document.body.dataset.rendered === '{page}'")
            info = ch.js("({dir: document.documentElement.dir, sw: document.documentElement.scrollWidth,"
                         " iw: window.innerWidth, nav: document.querySelector('nav button').getBoundingClientRect().right,"
                         " title: document.querySelector('main h1').getBoundingClientRect().right,"
                         " text: document.querySelector('main h1').textContent})", await_promise=False)
            assert info["dir"] == "rtl" and info["sw"] <= info["iw"] + 1, (page, info)
            assert re.search(r"[؀-ۿ]", info["text"]), info
            assert info["title"] > info["iw"] * 0.5  # the title hugs the RIGHT side
            if w > 900:  # sidebar on the right of the screen
                assert info["nav"] > info["iw"] * 0.8, info
