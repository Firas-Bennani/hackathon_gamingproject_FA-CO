"""Rafiq brain tests: tool execution via n8n, 2 s timeout, holding + retry, direct-backend fallback, tool loop.
Uses a fake LLM client and httpx MockTransport: no network, no Anthropic API call."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import httpx
import pytest

RAFIQ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAFIQ))

from brain import TOOLS, WEBHOOKS, RafiqBrain, RafiqConfig, ToolExecutor, validate_input  # noqa: E402
from tests.fake_llm import FakeClient, text, tool  # noqa: E402

N8N, BACK = "http://n8n.test", "http://backend.test/api/v1"


def cfg(n8n=N8N, timeout=2.0, via="n8n"):
    """via='n8n' = the spec's full fallback (timeout, holding, retry, direct); see test_tool_routes.py for auto."""
    return RafiqConfig(model="fake", n8n_base_url=n8n, n8n_secret="s3cret", tool_timeout_s=timeout, backend_url=BACK,
                       tools_via=via)


def run(coro):
    return asyncio.run(coro)


def make_http(n8n_behaviour, backend_reply=None, seen=None):
    """n8n_behaviour: list of 'ok' | 'timeout' | 'error' consumed per n8n call."""
    seq = list(n8n_behaviour)

    def handler(req: httpx.Request):
        if req.url.host == "n8n.test" and req.url.path == "/healthz":
            return httpx.Response(200, json={"status": "ok"})
        if seen is not None:
            seen.append((str(req.url), req.headers.get("x-reloop-key"), json.loads(req.content or b"{}")))
        if req.url.host == "n8n.test":
            b = seq.pop(0) if seq else "ok"
            if b == "timeout":
                raise httpx.ReadTimeout("slow", request=req)
            if b == "error":
                return httpx.Response(502, json={"ok": False, "error": "backend_unavailable"})
            return httpx.Response(200, json={"via": "n8n", "path": req.url.path})
        return httpx.Response(200, json=backend_reply or {"via": "backend", "path": req.url.path})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_every_tool_has_a_webhook_and_schema():
    names = {t["name"] for t in TOOLS}
    assert names == set(WEBHOOKS) and len(names) == 19  # + confirm_cash_received (decision #67)
    assert all(t["input_schema"]["type"] == "object" for t in TOOLS)


def test_n8n_first():
    seen = []
    ex = ToolExecutor(cfg(), http=make_http(["ok"], seen=seen))
    res, route = run(ex.execute("get_worker_profile", {}, worker_id="w-am-salah"))
    assert route == "n8n" and res["path"] == "/webhook/rafiq/profile"
    url, key, body = seen[0]
    assert key == "s3cret" and body == {"worker_id": "w-am-salah"}  # worker_id injected from call context


def test_timeout_then_retry_ok_says_holding_once():
    holds = []
    ex = ToolExecutor(cfg(), http=make_http(["timeout", "ok"]), on_holding=holds.append)
    res, route = run(ex.execute("get_heat_status", {"area": "bab-souika"}))
    assert route == "n8n_retry" and res["via"] == "n8n" and holds == ["holding"]
    assert ex.incidents[0]["error"] == "ReadTimeout"


def test_two_failures_fall_back_to_backend_same_tool():
    seen, holds = [], []
    ex = ToolExecutor(cfg(), http=make_http(["timeout", "error"], seen=seen), on_holding=holds.append)
    res, route = run(ex.execute("list_available_missions", {"worker_id": "w-am-salah"}))
    assert route == "direct" and res["path"] == "/api/v1/rafiq/tools/list_available_missions"
    assert len([s for s in seen if "n8n.test" in s[0]]) == 2 and len(holds) == 1
    assert {"tool": "list_available_missions", "fallback": "backend_direct"} in ex.incidents


def test_no_n8n_configured_goes_direct_without_holding():
    holds = []
    ex = ToolExecutor(cfg(n8n=""), http=make_http([]), on_holding=holds.append)
    res, route = run(ex.execute("find_shade", {"area_or_coords": "bab-souika"}))
    assert route == "direct" and holds == [] and ex.incidents == []


def test_everything_down_returns_safe_error():
    def handler(req):
        raise httpx.ConnectError("down", request=req)
    ex = ToolExecutor(cfg(), http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    res, route = run(ex.execute("get_heat_status", {"area": "x"}))
    assert route == "error" and res == {"ok": False, "error": "service_unavailable"}


def test_real_timeout_value_is_used():
    """A slow n8n (> timeout) must not block: with a 0.2 s timeout the call falls back quickly."""
    async def slow_handler(req):
        if req.url.host == "n8n.test" and req.url.path != "/healthz":
            await asyncio.sleep(1.0)
        return httpx.Response(200, json={"ok": True, "host": req.url.host})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow_handler)) as http:
            ex = ToolExecutor(cfg(timeout=0.2), http=http)
            return await ex.execute("get_heat_status", {"area": "x"})
    import time
    t0 = time.perf_counter()
    res, route = run(go())
    elapsed = time.perf_counter() - t0
    assert route == "direct" and res["host"] == "backend.test"
    assert elapsed < 0.9  # 2 x 0.2 s budget + backend, never the 2 x 1 s of the slow n8n


def test_validate_input():
    assert validate_input("accept_mission", {"mission_id": "m1"}) is None
    assert validate_input("accept_mission", {}) == "missing mission_id"
    assert validate_input("report_unwell", {"worker_id": "w", "severity": "very"}).startswith("severity")
    assert validate_input("set_availability", {"worker_id": "w", "available": "yes"}) == "available must be a boolean"
    assert validate_input("nope", {}) == "unknown tool nope"


def test_brain_tool_loop_streams_text_and_returns_all_results_in_one_message():
    client = FakeClient([
        [text("نشوف"), tool("get_heat_status", {"area": "bab-souika"}, "a"),
         tool("list_available_missions", {"worker_id": "w-am-salah"}, "b")],
        [text("فما ميسيون.")],
    ])
    ex = ToolExecutor(cfg(), http=make_http(["ok", "ok"]))
    brain = RafiqBrain(client=client, executor=ex, cfg=cfg(), worker_id="w-am-salah")
    chunks = []
    out = run(brain.turn("theb nekhdem", on_text=chunks.append))
    assert "فما ميسيون." in out and chunks
    tool_msg = brain.messages[2]
    assert tool_msg["role"] == "user" and [r["tool_use_id"] for r in tool_msg["content"]] == ["a", "b"]
    assert all(r["type"] == "tool_result" for r in tool_msg["content"])
    # the system prompt is cached and carries the call context
    req = client.requests[0]
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"} and "w-am-salah" in req["system"][1]["text"]
    assert req["tools"][0]["name"] == "get_worker_profile" and req["output_config"] == {"effort": "low"}


def test_brain_invalid_tool_input_is_not_executed():
    client = FakeClient([[tool("accept_mission", {}, "x")], [text("عاود قلّي")]])
    seen = []
    ex = ToolExecutor(cfg(), http=make_http([], seen=seen))
    brain = RafiqBrain(client=client, executor=ex, cfg=cfg(), worker_id="w-am-salah")
    run(brain.turn("ey"))
    res = brain.messages[2]["content"][0]
    executed = [x for x in seen if not x[0].endswith(("/context", "/get_worker_context"))]  # call memory load
    assert res["is_error"] is True and "missing mission_id" in res["content"] and executed == []


def test_brain_end_call_marks_ended_and_sends_duration():
    client = FakeClient([[tool("end_call", {"summary": "ok"}, "e")], [text("بالسلامة")]])
    seen = []
    ex = ToolExecutor(cfg(n8n=""), http=make_http([], seen=seen))
    brain = RafiqBrain(client=client, executor=ex, cfg=cfg(n8n=""), worker_id="w-am-salah")
    run(brain.turn("yezzi"))
    end = [x for x in seen if x[0].endswith("end_call")][0]
    assert brain.ended and end[2]["worker_id"] == "w-am-salah" and "duration_s" in end[2]


def test_brain_tool_error_flagged():
    client = FakeClient([[tool("accept_mission", {"mission_id": "m"}, "x")], [text("...")]])
    ex = ToolExecutor(cfg(n8n=""), http=make_http([], backend_reply={"ok": False, "error": "cannot_accept_paused"}))
    brain = RafiqBrain(client=client, executor=ex, cfg=cfg(n8n=""), worker_id="w")
    run(brain.turn("ey"))
    assert brain.messages[2]["content"][0]["is_error"] is True


def test_fallback_against_real_backend_app():
    """Direct-backend fallback hits the real FastAPI app (ASGI, in-process) and gets the small JSON."""
    pytest.importorskip("sqlalchemy", reason="needs the backend deps (.venv), not the voice venv")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{(Path(tempfile.mkdtemp()) / 'r.db').as_posix()}")
    os.environ.setdefault("N8N_BASE_URL", "")
    sys.path.insert(0, str(RAFIQ.parent / "backend"))
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as tc:  # runs startup (create tables + seed)
        tc.post("/api/v1/admin/demo/reset")
        tc.post("/api/v1/admin/demo/step/morning")

    async def go():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport) as http:
            c = RafiqConfig(model="fake", n8n_base_url="http://127.0.0.1:9", tool_timeout_s=0.3,
                            backend_url="http://testserver/api/v1")

            class Ex(ToolExecutor):  # n8n unreachable: the ASGI transport cannot reach it either
                async def _n8n(self, tool, args):
                    raise httpx.ConnectError("n8n down")
            ex = Ex(c, http=http)
            res, route = await ex.execute("list_available_missions", {}, worker_id="w-am-salah")
            price, _ = await ex.execute("get_price_breakdown", {"mission_id": res["missions"][0]["mission_id"]})
            return res, route, price
    res, route, price = run(go())
    assert route == "direct" and res["missions"][0]["homes"] == 14
    assert price["total"] == res["missions"][0]["total_tnd"]


def test_prompt_has_tunisian_numbers_and_price_promise():
    from brain import load_system_prompt
    raw = (RAFIQ / "prompts" / "system_rafiq.md").read_text(encoding="utf-8")
    assert "NUMBERS AND MONEY (TO REVIEW BY NATIVE SPEAKER)" in raw
    p = load_system_prompt()
    for w in ["واحد", "زوز", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمنية", "تسعة", "عشرة", "حداش", "طناش",
              "ثلطاش", "أربعطاش", "خمسطاش", "سطاش", "سبعطاش", "ثمنطاش", "تسعطاش", "عشرين", "دينار", "مليم"]:
        assert w in p, w
    assert 'never "إحدى عشر"' in p and '"اثنا عشر"' in p                  # MSA forms named as forbidden
    assert "can only go up after weighing" in p and "Never announce a new" in p
    assert "estimate_guarantee" in p


def test_every_tool_has_an_n8n_workflow_named_remedina():
    """Each Rafiq tool has n8n/workflows/wf_tool_*.json with the same webhook path as brain.WEBHOOKS (decision #64)."""
    import json as _json
    wf_dir = Path(__file__).resolve().parents[2] / "n8n" / "workflows"
    paths = {}
    for f in wf_dir.glob("wf_tool_*.json"):
        wf = _json.loads(f.read_text(encoding="utf-8"))
        assert wf["name"].startswith("ReMedina - ") and wf["id"]
        hook = next(n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.webhook")
        paths[hook["parameters"]["path"]] = f.stem
    assert set(WEBHOOKS.values()) <= set(paths), set(WEBHOOKS.values()) - set(paths)
    wb = _json.loads((wf_dir / "wf_agent_wellbeing.json").read_text(encoding="utf-8"))
    assert all(n.get("disabled") for n in wb["nodes"] if n["type"] == "n8n-nodes-base.emailSend")
