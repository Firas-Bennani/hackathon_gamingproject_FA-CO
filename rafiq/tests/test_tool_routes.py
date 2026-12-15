"""Session tool route (decision #44): RAFIQ_TOOLS_VIA=auto|n8n|direct with a fake n8n that is down, slow, healthy,
or fails in the middle of a session. Fake HTTP only (httpx.MockTransport), no network.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from brain import RafiqConfig, ToolExecutor  # noqa: E402

N8N, BACK = "http://n8n.test", "http://backend.test/api/v1"


class FakeN8n:
    """health: 'up' | 'down' (connection refused) | 'slow' (sleeps) ; tools: list of 'ok' | 'timeout' | 'error'."""

    def __init__(self, health="up", tools=(), slow_s=3.0):
        self.health, self.tools, self.slow_s = health, list(tools), slow_s
        self.n8n_tool_calls = self.backend_calls = self.health_calls = 0

    async def handler(self, req: httpx.Request):
        if req.url.host == "n8n.test":
            if req.url.path == "/healthz":
                self.health_calls += 1
                if self.health == "down":
                    raise httpx.ConnectError("refused", request=req)
                if self.health == "slow":
                    await asyncio.sleep(self.slow_s)
                return httpx.Response(200, json={"status": "ok"})
            self.n8n_tool_calls += 1
            if self.health == "down":
                raise httpx.ConnectError("refused", request=req)
            b = self.tools.pop(0) if self.tools else "ok"
            if b == "timeout" or self.health == "slow":
                await asyncio.sleep(self.slow_s)
            if b == "error":
                return httpx.Response(502, json={"ok": False})
            return httpx.Response(200, json={"via": "n8n"})
        self.backend_calls += 1
        return httpx.Response(200, json={"via": "backend"})


def executor(fake: FakeN8n, via="auto", n8n=N8N, holds=None, timeout=0.3):
    cfg = RafiqConfig(model="fake", n8n_base_url=n8n, n8n_secret="s", tool_timeout_s=timeout, backend_url=BACK,
                      tools_via=via)
    cfg.health_timeout_s = 0.3
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    return ToolExecutor(cfg, http=http, on_holding=(holds.append if holds is not None else None))


async def calls(ex: ToolExecutor, n: int) -> list[str]:
    return [(await ex.execute("get_heat_status", {"area": "bab-souika"}))[1] for _ in range(n)]


def test_auto_n8n_down_goes_direct_for_the_whole_session(caplog):
    fake, holds = FakeN8n(health="down"), []
    ex = executor(fake, holds=holds)
    caplog.set_level(logging.INFO, logger="rafiq.brain")
    t0 = time.perf_counter()
    routes = asyncio.run(calls(ex, 5))
    assert routes == ["direct"] * 5
    assert fake.health_calls == 1 and fake.n8n_tool_calls == 0 and holds == []
    assert time.perf_counter() - t0 < 1.0
    assert [r.message for r in caplog.records].count("n8n unavailable, using direct backend") == 1
    assert ex.route == "direct" and "n8n_down" in ex.describe()


def test_auto_n8n_slow_health_check_times_out_fast():
    fake = FakeN8n(health="slow", slow_s=3.0)
    ex = executor(fake)
    t0 = time.perf_counter()
    assert asyncio.run(calls(ex, 3)) == ["direct"] * 3
    assert time.perf_counter() - t0 < 1.5 and fake.n8n_tool_calls == 0


def test_auto_n8n_healthy_uses_n8n():
    fake = FakeN8n(health="up")
    ex = executor(fake)
    assert asyncio.run(calls(ex, 3)) == ["n8n"] * 3
    assert fake.health_calls == 1 and fake.backend_calls == 0 and ex.incidents == []


def test_auto_first_failure_switches_to_direct_for_the_rest():
    """n8n healthy at start, then a tool times out: one wait, holding once, then direct with no more waits."""
    fake, holds = FakeN8n(health="up", tools=["ok", "timeout"], slow_s=2.0), []
    ex = executor(fake, holds=holds, timeout=0.3)

    async def go():
        t = []
        for _ in range(5):
            t0 = time.perf_counter()
            _, route = await ex.execute("get_heat_status", {"area": "x"})
            t.append((route, time.perf_counter() - t0))
        return t
    res = asyncio.run(go())
    assert [r for r, _ in res] == ["n8n", "direct", "direct", "direct", "direct"]
    assert fake.n8n_tool_calls == 2 and holds == ["holding"]            # no retry in auto, holding said once
    assert all(dt < 0.2 for _, dt in res[2:])                            # no more 2 s waits
    assert ex.route == "direct" and ex.route_reason == "n8n_failed"


def test_forced_direct_never_calls_n8n():
    fake = FakeN8n(health="up")
    ex = executor(fake, via="direct")
    assert asyncio.run(calls(ex, 2)) == ["direct", "direct"]
    assert fake.health_calls == 0 and fake.n8n_tool_calls == 0


def test_forced_n8n_keeps_spec_fallback_even_when_down():
    """RAFIQ_TOOLS_VIA=n8n: every tool tries n8n twice then direct (spec §10.3), even if the health check failed."""
    fake, holds = FakeN8n(health="down"), []
    ex = executor(fake, via="n8n", holds=holds)
    assert asyncio.run(calls(ex, 2)) == ["direct", "direct"]
    assert fake.n8n_tool_calls == 4 and holds == ["holding", "holding"] and ex.route == "n8n"


def test_empty_n8n_url_is_direct_and_unknown_mode_is_auto():
    fake = FakeN8n()
    ex = executor(fake, n8n="")
    assert asyncio.run(calls(ex, 1)) == ["direct"] and ex.route_reason == "no_n8n_url" and fake.health_calls == 0
    assert executor(FakeN8n(), via="banana").mode == "auto"


def test_env_variable_is_read(monkeypatch):
    monkeypatch.setenv("RAFIQ_TOOLS_VIA", "Direct")
    assert RafiqConfig().tools_via == "direct"
    monkeypatch.delenv("RAFIQ_TOOLS_VIA")
    assert RafiqConfig().tools_via == "auto"
