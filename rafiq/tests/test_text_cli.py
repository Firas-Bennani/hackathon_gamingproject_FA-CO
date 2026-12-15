"""Startup check (route + 'run the morning step' hint) and the UTF-8 conversation log of text_cli.py. No network."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import httpx
import pytest

RAFIQ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAFIQ))
from brain import RafiqConfig, ToolExecutor, morning_hint, preflight  # noqa: E402

MORNING = "Run the morning demo step: curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/morning"


def ex_with(backend_reply=None, backend_down=False):
    def handler(req):
        if backend_down:
            raise httpx.ConnectError("refused", request=req)
        return httpx.Response(200, json=backend_reply)
    cfg = RafiqConfig(model="fake", n8n_base_url="", backend_url="http://localhost:8000/api/v1", tools_via="auto")
    return ToolExecutor(cfg, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def test_morning_hint_exact_text():
    assert morning_hint("http://localhost:8000/api/v1/") == MORNING


def test_preflight_no_mission_prints_morning_hint():
    info = asyncio.run(preflight(ex_with({"heat_level": "normal", "missions": []}), "w-am-salah"))
    assert info["backend_ok"] and info["missions"] == 0 and info["hints"][0].endswith(MORNING)
    assert "direct backend" in info["route"]


def test_preflight_extreme_heat_says_why():
    info = asyncio.run(preflight(ex_with({"heat_level": "extreme", "missions": []}), "w-am-salah"))
    assert "extreme" in info["hints"][0] and MORNING in info["hints"][0]


def test_preflight_mission_available_no_hint_and_backend_down_hint():
    ok = asyncio.run(preflight(ex_with({"heat_level": "normal", "missions": [{"mission_id": "m1"}]}), "w-am-salah"))
    assert ok["missions"] == 1 and ok["hints"] == []
    down = asyncio.run(preflight(ex_with(backend_down=True), "w-am-salah"))
    assert not down["backend_ok"] and "Backend not reachable" in down["hints"][0]


def test_preflight_against_real_backend_before_and_after_morning():
    pytest.importorskip("sqlalchemy", reason="needs the backend deps (.venv)")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{(Path(tempfile.mkdtemp()) / 'p.db').as_posix()}")
    sys.path.insert(0, str(RAFIQ.parent / "backend"))
    from fastapi.testclient import TestClient

    from app.main import app

    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http:
            cfg = RafiqConfig(model="fake", n8n_base_url="", backend_url="http://testserver/api/v1", tools_via="auto")
            return await preflight(ToolExecutor(cfg, http=http), "w-am-salah")

    with TestClient(app) as tc:
        tc.post("/api/v1/admin/demo/reset")
        before = asyncio.run(check())
        assert before["missions"] == 0 and "admin/demo/step/morning" in before["hints"][0]
        tc.post("/api/v1/admin/demo/step/morning")
        after = asyncio.run(check())
        assert after["missions"] == 1 and after["hints"] == []
        tc.post("/api/v1/admin/demo/reset")


def test_conversation_log_is_utf8_markdown(tmp_path):
    from text_cli import ConversationLog

    log = ConversationLog(tmp_path, now=datetime(2026, 12, 15, 19, 12, 0))
    log.header(worker="w-am-salah", tools="direct backend")
    log.note("HINT: " + MORNING)
    log.turn("chnowa fama?", "فما ميسيون في باب سويقة.", 1.23,
             [{"tool": "list_available_missions", "route": "direct", "ms": 41}],
             [{"status": "rewritten", "latin_words": ["mission"], "original": "فما mission"}], ["لحظة"])

    class Ex:
        calls = [{"route": "direct"}, {"route": "direct"}]
        incidents = []
    log.footer(Ex(), 12)
    assert log.path.name == "2026-12-15_19-12-00.md"
    md = log.path.read_text(encoding="utf-8")
    assert "**Rafiq:** فما ميسيون في باب سويقة." in md and "| list_available_missions | direct | 41 |" in md
    assert "script check: rewritten" in md and "holding line said: لحظة" in md and "{'direct': 2}" in md
    assert ConversationLog(tmp_path, now=datetime(2026, 12, 15, 19, 12, 0)).path.name.endswith("_2.md")


def test_text_cli_session_writes_log_and_prints_path(tmp_path):
    """Real entry point (--fake LLM, backend down): starts fast, prints the hint and the log path, log has turns."""
    env = {**os.environ, "RAFIQ_TOOLS_VIA": "auto", "N8N_BASE_URL": "http://127.0.0.1:9",
           "BACKEND_URL": "http://127.0.0.1:9/api/v1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(RAFIQ / "text_cli.py"), "--fake", "--log-dir", str(tmp_path)],
                       input="labes\n/quit\n", capture_output=True, text=True, encoding="utf-8", env=env,
                       timeout=60, cwd=tmp_path)
    assert r.returncode == 0, r.stderr[-800:]
    assert "n8n_down" in r.stdout and "Backend not reachable" in r.stdout
    logs = list(tmp_path.glob("*.md"))
    assert len(logs) == 1 and str(logs[0]) in r.stdout
    md = logs[0].read_text(encoding="utf-8")
    assert "## Turn 1" in md and "**Worker:** labes" in md and "صباح الخير" in md
