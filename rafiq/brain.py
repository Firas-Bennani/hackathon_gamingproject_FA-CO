"""Rafiq's brain: system prompt assembly, tool schemas, tool execution (n8n first, direct backend fallback),
and a streaming tool-use loop on the Anthropic Messages API.

Used by text_cli.py (text mode) and bot.py (Pipecat voice). No business logic here: every fact comes from tools.

Fallback rule (spec §10.3): n8n webhook with a 2 s timeout -> on failure/timeout say a short holding sentence,
retry n8n once -> then call the backend directly (POST {BACKEND_URL}/rafiq/tools/<tool>, same JSON) and log it.

Session route (decision #44), RAFIQ_TOOLS_VIA=auto|n8n|direct (default auto):
  auto   : n8n health checked once at start (~1 s). Down -> direct backend for the whole session ("n8n unavailable,
           using direct backend", logged once). Up -> n8n; after the FIRST failure during the session: holding
           sentence, direct backend now and for the rest of the session (no repeated 2 s waits).
  n8n    : always n8n with the full spec fallback (timeout, holding, retry once, direct).
  direct : backend only (no n8n call at all).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
import yaml

log = logging.getLogger("rafiq.brain")
HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"


sys.path.insert(0, str(HERE))
from envload import load_env, require_keys  # noqa: E402  (python-dotenv, repo-root .env)
import script_guard  # noqa: E402

load_env()


@dataclass
class RafiqConfig:
    model: str = field(default_factory=lambda: os.environ.get("RAFIQ_LLM_MODEL", "claude-haiku-5-5"))
    n8n_base_url: str = field(default_factory=lambda: os.environ.get("N8N_BASE_URL", ""))
    n8n_secret: str = field(default_factory=lambda: os.environ.get("N8N_SHARED_SECRET", ""))
    tool_timeout_s: float = field(default_factory=lambda: float(os.environ.get("N8N_TOOL_TIMEOUT_S", "2")))
    backend_url: str = field(default_factory=lambda: os.environ.get("BACKEND_URL", "http://localhost:8000/api/v1"))
    tools_via: str = field(default_factory=lambda: (os.environ.get("RAFIQ_TOOLS_VIA") or "auto").strip().lower())
    health_timeout_s: float = 1.0  # startup n8n health check
    max_tokens: int = 400          # voice: 1-2 short sentences per turn
    effort: str = "low"            # latency first (Haiku 5.5 default is medium)
    max_tool_rounds: int = 6


# ---------------------------------------------------------------- tools (spec §11.4)
def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


S = {"type": "string"}
TOOLS: list[dict[str, Any]] = [
    {"name": "get_worker_profile", "description": "Get the worker's name, language, level and usual area.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "set_availability", "description": "Record whether the worker wants to work today and in which area.",
     "input_schema": _obj({"worker_id": S, "available": {"type": "boolean"},
                           "area": {"type": "string", "description": "area or landmark, e.g. 'bab-souika'"}},
                          ["worker_id", "available"])},
    {"name": "get_heat_status", "description": "Current heat level (normal/warm/dangerous/extreme) and rule for an area. "
                                               "Call it before offering missions.",
     "input_schema": _obj({"area": S}, ["area"])},
    {"name": "list_available_missions", "description": "Missions the worker can accept now (max 2), with area, "
                                                       "number of homes, time window and total price in TND.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "get_price_breakdown", "description": "Line-by-line price of a mission (keys explained in the system "
                                                   "prompt). Use only when the worker asks why/how much.",
     "input_schema": _obj({"mission_id": S}, ["mission_id"])},
    {"name": "accept_mission", "description": "Accept a mission for the worker (only after a clear yes).",
     "input_schema": _obj({"mission_id": S, "worker_id": S}, ["mission_id"])},
    {"name": "decline_mission", "description": "Decline a mission. Never any penalty.",
     "input_schema": _obj({"mission_id": S, "worker_id": S}, ["mission_id"])},
    {"name": "contest_price", "description": "Open a price contest; a person from the cooperative will check.",
     "input_schema": _obj({"mission_id": S, "worker_id": S, "reason_text": S}, ["mission_id", "reason_text"])},
    {"name": "report_unwell", "description": "The worker feels unwell: alerts their emergency contact and returns "
                                             "the nearest shade. severity=severe for fainting, chest pain, "
                                             "confusion, vomiting, cannot stand.",
     "input_schema": _obj({"worker_id": S, "area_or_coords": {"type": "string", "description": "area or 'lat,lon'"},
                           "severity": {"type": "string", "enum": ["mild", "severe"]}, "worker_words": S},
                          ["worker_id", "severity"])},
    {"name": "find_shade", "description": "Nearest shade / rest / water points with walking minutes.",
     "input_schema": _obj({"area_or_coords": S}, ["area_or_coords"])},
    {"name": "end_call", "description": "Call this once at the very end of the call with a one-line English summary.",
     "input_schema": _obj({"summary": S, "outcome": {"type": "string", "description": "accepted|declined|unwell|"
                                                                                       "no_work|contest|other"}},
                          ["summary"])},
]
for _t in TOOLS:
    _t["eager_input_streaming"] = True  # small inputs; we validate them before running (see validate_input)

WEBHOOKS = {
    "get_worker_profile": "rafiq/profile", "set_availability": "rafiq/availability", "get_heat_status": "rafiq/heat",
    "list_available_missions": "rafiq/missions", "get_price_breakdown": "rafiq/price",
    "accept_mission": "rafiq/accept", "decline_mission": "rafiq/decline", "contest_price": "rafiq/contest",
    "report_unwell": "rafiq/unwell", "find_shade": "rafiq/shade", "end_call": "rafiq/end",
}
WORKER_SCOPED = {"get_worker_profile", "set_availability", "list_available_missions", "accept_mission",
                 "decline_mission", "contest_price", "report_unwell", "end_call"}
TOOL_SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}


def validate_input(name: str, args: Any) -> str | None:
    """Return an error string if the (possibly truncated) tool input is unusable."""
    if name not in TOOL_SCHEMAS:
        return f"unknown tool {name}"
    if not isinstance(args, dict):
        return "input is not an object"
    schema = TOOL_SCHEMAS[name]
    for req in schema["required"]:
        if req not in args or args[req] in (None, ""):
            return f"missing {req}"
    for k, v in args.items():
        typ = schema["properties"].get(k, {}).get("type")
        if typ == "string" and not isinstance(v, str):
            return f"{k} must be a string"
        if typ == "boolean" and not isinstance(v, bool):
            return f"{k} must be a boolean"
        enum = schema["properties"].get(k, {}).get("enum")
        if enum and v not in enum:
            return f"{k} must be one of {enum}"
    return None


# ---------------------------------------------------------------- tool execution
HoldingCallback = Callable[[str], Awaitable[None] | None]


TOOLS_VIA = ("auto", "n8n", "direct")


class ToolExecutor:
    """Runs a tool on the session route (n8n or direct backend, see module doc). Logs every incident."""

    def __init__(self, cfg: RafiqConfig | None = None, http: httpx.AsyncClient | None = None,
                 on_holding: HoldingCallback | None = None):
        self.cfg = cfg or RafiqConfig()
        self.http = http or httpx.AsyncClient()
        self.on_holding = on_holding
        self.incidents: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.mode = self.cfg.tools_via if self.cfg.tools_via in TOOLS_VIA else "auto"
        if self.mode != self.cfg.tools_via:
            log.warning(f"RAFIQ_TOOLS_VIA={self.cfg.tools_via!r} unknown; using auto")
        self.route: str | None = None        # "n8n" | "direct" once resolved
        self.route_reason = ""
        self.n8n_healthy: bool | None = None

    async def check_n8n(self) -> bool:
        """GET {N8N_BASE_URL}/healthz with a short timeout. False if not configured / down / slow."""
        if not self.cfg.n8n_base_url:
            return False
        url = f"{self.cfg.n8n_base_url.rstrip('/')}/healthz"
        try:
            r = await asyncio.wait_for(self.http.get(url, timeout=self.cfg.health_timeout_s),
                                       self.cfg.health_timeout_s)
            return r.status_code == 200
        except Exception:  # noqa: BLE001 - down, refused, slow
            return False

    def _set_route(self, route: str, reason: str) -> None:
        self.route, self.route_reason = route, reason
        msg = {"n8n_down": "n8n unavailable, using direct backend",
               "n8n_failed": "n8n failed during the session, using direct backend from now on",
               "no_n8n_url": "N8N_BASE_URL empty, using direct backend",
               "forced_direct": "RAFIQ_TOOLS_VIA=direct, using direct backend",
               "forced_n8n": "RAFIQ_TOOLS_VIA=n8n, using n8n (2 s timeout, retry, then direct)",
               "n8n_up": "n8n healthy, using n8n tool workflows"}[reason]
        (log.warning if route == "direct" and reason in ("n8n_down", "n8n_failed") else log.info)(msg)

    async def start(self) -> str:
        """Resolve the session route once (called at call start; lazily by execute otherwise)."""
        if self.route:
            return self.route
        if self.mode == "direct":
            self._set_route("direct", "forced_direct")
        elif not self.cfg.n8n_base_url:
            self._set_route("direct", "no_n8n_url")
        elif self.mode == "n8n":
            self.n8n_healthy = await self.check_n8n()
            if not self.n8n_healthy:
                log.warning("n8n health check failed but RAFIQ_TOOLS_VIA=n8n: every tool will wait for n8n first")
            self._set_route("n8n", "forced_n8n")
        else:
            self.n8n_healthy = await self.check_n8n()
            self._set_route("n8n", "n8n_up") if self.n8n_healthy else self._set_route("direct", "n8n_down")
        return self.route

    def describe(self) -> str:
        if self.route == "direct":
            return f"direct backend {self.cfg.backend_url} ({self.route_reason})"
        return f"n8n {self.cfg.n8n_base_url} ({self.route_reason}; fallback backend {self.cfg.backend_url})"

    async def _n8n(self, tool: str, args: dict) -> Any:
        url = f"{self.cfg.n8n_base_url.rstrip('/')}/webhook/{WEBHOOKS[tool]}"
        r = await self.http.post(url, json=args, headers={"X-ReLoop-Key": self.cfg.n8n_secret},
                                 timeout=self.cfg.tool_timeout_s)
        r.raise_for_status()
        return r.json()

    async def _backend(self, tool: str, args: dict) -> Any:
        url = f"{self.cfg.backend_url.rstrip('/')}/rafiq/tools/{tool}"
        r = await self.http.post(url, json=args, headers={"X-ReLoop-Key": self.cfg.n8n_secret}, timeout=5.0)
        r.raise_for_status()
        return r.json()

    async def _holding(self) -> None:
        if self.on_holding:
            res = self.on_holding("holding")  # bot.py plays the recorded holding WAV
            if asyncio.iscoroutine(res):
                await res

    async def execute(self, tool: str, args: dict, worker_id: str | None = None) -> tuple[Any, str]:
        """Returns (result, route) where route is 'n8n', 'n8n_retry', 'direct' or 'error'."""
        args = dict(args)
        if worker_id and tool in WORKER_SCOPED and not args.get("worker_id"):
            args["worker_id"] = worker_id
        await self.start()
        t0 = time.perf_counter()
        route, result = "error", None
        used_n8n = self.route == "n8n"
        if used_n8n:
            attempts = (1, 2) if self.mode == "n8n" else (1,)  # auto: no retry, switch to direct for the session
            for attempt in attempts:
                try:
                    # hard budget even if the transport ignores its timeout
                    result = await asyncio.wait_for(self._n8n(tool, args), self.cfg.tool_timeout_s)
                    route = "n8n" if attempt == 1 else "n8n_retry"
                    break
                except Exception as e:  # noqa: BLE001 - timeout, connection, 5xx, bad JSON
                    self.incidents.append({"tool": tool, "attempt": attempt, "error": type(e).__name__})
                    log.warning(f"n8n tool {tool} attempt {attempt} failed: {type(e).__name__}")
                    if attempt == 1:
                        await self._holding()
            if route == "error" and self.mode == "auto":
                self._set_route("direct", "n8n_failed")
        if route == "error":
            try:
                result = await self._backend(tool, args)
                route = "direct"
                if used_n8n:
                    self.incidents.append({"tool": tool, "fallback": "backend_direct"})
                    log.warning(f"tool {tool}: used direct backend fallback")
            except Exception as e:  # noqa: BLE001
                self.incidents.append({"tool": tool, "fallback": "failed", "error": type(e).__name__})
                result = {"ok": False, "error": "service_unavailable"}
        self.calls.append({"tool": tool, "route": route, "ms": round((time.perf_counter() - t0) * 1000)})
        return result, route


def morning_hint(backend_url: str) -> str:
    base = backend_url.rstrip("/")
    return f"Run the morning demo step: curl.exe -X POST {base}/admin/demo/step/morning"


async def preflight(executor: "ToolExecutor", worker_id: str | None) -> dict[str, Any]:
    """Startup checks for text_cli.py / bot.py: resolve the tool route (n8n health, once) and check that the
    worker has a mission to offer. Returns {route, backend_ok, missions, heat_level, hints[]} (never raises)."""
    await executor.start()
    info: dict[str, Any] = {"route": executor.describe(), "backend_ok": False, "missions": None, "hints": []}
    if not worker_id:
        return info
    try:  # direct backend call, not counted as a Rafiq tool call
        res = await executor._backend("list_available_missions", {"worker_id": worker_id})
        info["backend_ok"] = True
    except Exception as e:  # noqa: BLE001
        info["hints"].append(f"Backend not reachable at {executor.cfg.backend_url} ({type(e).__name__}). Start it: "
                             ".venv/Scripts/python -m uvicorn app.main:app --app-dir backend --port 8000")
        return info
    missions = res.get("missions") if isinstance(res, dict) else None
    info["missions"] = len(missions or [])
    info["heat_level"] = res.get("heat_level") if isinstance(res, dict) else None
    if not missions:
        why = (f"heat level is {info['heat_level']}: no new missions. " if info["heat_level"] == "extreme" else "")
        info["hints"].append(f"No mission available for {worker_id}. {why}{morning_hint(executor.cfg.backend_url)}")
    return info


# ---------------------------------------------------------------- prompt assembly
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def load_system_prompt(include_fewshot: bool = True) -> str:
    """System prompt sent to Claude. HTML comments (reviewer notes, Latin transcriptions) are removed, and the
    glossary / few-shots only give the Arabic-script form, so the model never sees Darija in Latin letters."""
    parts = [_COMMENT.sub("", (PROMPTS / "system_rafiq.md").read_text(encoding="utf-8")).strip()]
    try:
        gl = yaml.safe_load((PROMPTS / "glossary.yaml").read_text(encoding="utf-8")) or []
        parts.append("GLOSSARY (write the Arabic-script form; the French word in brackets is only its meaning)\n" +
                     "\n".join(f"- {g['darija']} ({g['fr']})" for g in gl))
    except Exception:  # noqa: BLE001
        pass
    if include_fewshot:
        try:
            shots = yaml.safe_load((PROMPTS / "fewshot_darija.yaml").read_text(encoding="utf-8")) or []
            lines = []
            for s in shots:
                if not s.get("turns"):
                    continue
                lines.append(f"# example: {s['id']}")
                for t in s["turns"]:
                    if "rafiq_tool" in t:
                        lines.append(f"  (Rafiq calls {t['rafiq_tool']})")
                    else:
                        who = "Worker" if "worker" in t else "Rafiq"
                        v = t.get("worker") or t.get("rafiq") or {}
                        lines.append(f"  {who}: {v.get('ar') or v.get('fr') or v.get('en', '')}")
            parts.append("EXAMPLE DIALOGUES (style only; numbers in them are NOT real data)\n" + "\n".join(lines))
        except Exception:  # noqa: BLE001
            pass
    return "\n\n".join(parts)


def context_block(worker_id: str | None, language: str, reason: str) -> str:
    return (f"CALL CONTEXT: worker_id={worker_id or 'unknown'}; preferred language={language}; "
            f"call reason={reason}. Use this worker_id in tools. If worker_id is unknown, ask for the name "
            f"kindly and do not call worker tools.")


# ---------------------------------------------------------------- brain
TextCallback = Callable[[str], Awaitable[None] | None]


class RafiqBrain:
    """One call = one RafiqBrain. `turn(user_text)` streams text through on_text and runs tools until done."""

    def __init__(self, client: Any = None, executor: ToolExecutor | None = None, cfg: RafiqConfig | None = None,
                 worker_id: str | None = None, language: str = "darija", reason: str = "inbound",
                 rewriter: script_guard.Rewriter | None = None, check_script: bool | None = None):
        self.cfg = cfg or RafiqConfig()
        if client is None:
            import anthropic  # imported lazily so tests run without the SDK/API key

            # Clear MissingKeyError instead of the SDK's "Could not resolve authentication method".
            require_keys(["ANTHROPIC_API_KEY"], "Rafiq (Claude)", exit_on_missing=False)
            client = anthropic.AsyncAnthropic()
        self.client = client
        self.executor = executor or ToolExecutor(self.cfg)
        self.worker_id, self.language, self.reason = worker_id, language, reason
        self.system = [
            {"type": "text", "text": load_system_prompt(), "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": context_block(worker_id, language, reason)},
        ]
        self.messages: list[dict[str, Any]] = []
        self.ended = False
        self.started = time.time()
        # Darija replies must be 100% Arabic script before TTS (decision #45); FR/EN calls are not checked.
        self.check_script = script_guard.is_darija(language) if check_script is None else check_script
        self.rewriter = rewriter or script_guard.anthropic_rewriter(self.client, self.cfg.model)
        self.events: list[dict[str, Any]] = []  # script-guard results per turn (text_cli writes them to the log)

    async def _emit(self, cb: TextCallback | None, text: str) -> None:
        if cb:
            res = cb(text)
            if asyncio.iscoroutine(res):
                await res

    async def turn(self, user_text: str, on_text: TextCallback | None = None) -> str:
        """Add the worker's words, stream Rafiq's reply (and run tools). Returns the full spoken text.

        Darija calls: the reply is buffered, checked for Latin words and rewritten once if needed, then emitted
        (one on_text call). If it still has Latin words, the "holding" fixed line is said instead.
        """
        if self.check_script:
            buffered: list[str] = []
            text = (await self._turn(user_text, buffered.append)).strip()
            status, final, info = await script_guard.enforce_arabic_script(text, self.rewriter, self.language)
            if status == "failed":
                from voice_lines import line_text
                final = line_text("holding", self.language)
            if status != "ok":
                self.events.append({"type": "script_guard", "status": status, **info, "said": final})
                self._replace_last_reply(final)
            await self._emit(on_text, final)
            return final
        return await self._turn(user_text, on_text)

    def _replace_last_reply(self, text: str) -> None:
        """Keep the corrected text in the history so the model does not copy its Latin words next turn."""
        last = self.messages[-1] if self.messages else None
        if last and last["role"] == "assistant":
            blocks = last["content"] if isinstance(last["content"], list) else []
            if not any(getattr(b, "type", None) == "tool_use" or (isinstance(b, dict) and b.get("type") == "tool_use")
                       for b in blocks):
                last["content"] = [{"type": "text", "text": text}]

    async def _turn(self, user_text: str, on_text: TextCallback | None) -> str:
        self.messages.append({"role": "user", "content": user_text})
        spoken: list[str] = []
        json_retries = 0
        rounds = 0
        while rounds < self.cfg.max_tool_rounds:
            try:
                async with self.client.messages.stream(
                    model=self.cfg.model, max_tokens=self.cfg.max_tokens, system=self.system,
                    tools=TOOLS, messages=self.messages, output_config={"effort": self.cfg.effort},
                ) as stream:
                    async for event in stream:
                        if event.type == "text":
                            spoken.append(event.text)
                            await self._emit(on_text, event.text)
                    response = await stream.get_final_message()
                json_retries = 0
            except ValueError:  # tool-input JSON the SDK could not parse at all: re-issue (bounded)
                json_retries += 1
                if json_retries > 2:
                    raise
                continue

            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason == "refusal":
                log.warning("LLM refusal; turn dropped")
                break
            if not tool_uses:
                if response.content:
                    self.messages.append({"role": "assistant", "content": response.content})
                break
            self.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "max_tokens":
                # truncated tool input: answer every tool_use with an error so history stays valid
                self.messages.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                     "content": "input truncated; call the tool again with a shorter input"} for b in tool_uses]})
                rounds += 1
                continue
            results = await asyncio.gather(*(self._run_tool(b) for b in tool_uses))
            self.messages.append({"role": "user", "content": list(results)})  # all results in ONE user message
            rounds += 1
        return "".join(spoken)

    async def _run_tool(self, block: Any) -> dict[str, Any]:
        args = block.input if isinstance(block.input, dict) else {}
        if block.name == "end_call":
            args = {**args, "language": self.language, "duration_s": round(time.time() - self.started, 1),
                    "tools_called": [c["tool"] for c in self.executor.calls]}
        err = validate_input(block.name, block.input)
        if err:
            return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                    "content": json.dumps({"INVALID_INPUT": err})}
        result, route = await self.executor.execute(block.name, args, worker_id=self.worker_id)
        if block.name == "end_call":
            self.ended = True
        is_error = isinstance(result, dict) and result.get("ok") is False
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": is_error,
                "content": json.dumps(result, ensure_ascii=False)}
