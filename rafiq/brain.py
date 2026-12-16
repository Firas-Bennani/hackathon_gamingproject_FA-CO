"""Rafiq's brain: system prompt, tool schemas, tool execution (n8n first, direct backend fallback), and one turn of
conversation routed to a FAST path or a DELIBERATE path (Part B, decisions #51-#52).

Used by text_cli.py (text mode) AND bot.py (voice: BrainProcessor), so every behaviour exists in both.

Per worker turn:
  1. turn_router.TurnRouter: keyword rules (+ a short model call if unsure) -> scripted | deliberate. Logged.
  2. scripted  -> fast path: RAFIQ_LLM_MODEL (Haiku), effort low, streaming tool loop; each sentence is checked for
                  Latin letters (script_guard) and emitted as soon as it is complete.
     deliberate -> a thinking holding line is said IMMEDIATELY (thinking_short / thinking_health), then
                  RAFIQ_THINK_MODEL (Sonnet, adaptive thinking, effort high) with the worker's full context
                  (GET /workers/{id}/context) returns {reply_darija, facts_used, uncertain, needs_human, safety_level};
                  fact_check.check_answer -> rewrite once -> else honest fallback (+ human callback) or the safe
                  fixed line for the safety level. Whole step bounded by RAFIQ_THINK_TIMEOUT_S (default 8 s).
  3. fixed lines after tools: accept_mission -> protection_reminder + delivery_instructions;
     decline_mission -> after_decline ("another mission today, or rest today?").
Memory: end_call stores a Darija + English summary (call_logs); the last 3 are loaded at the start of the next call.

Tool route (decision #44), RAFIQ_TOOLS_VIA=auto|n8n|direct (default auto): n8n health checked once; auto switches to
the direct backend for the whole session after the first failure. Spec §10.3: 2 s timeout, holding, retry, direct.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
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
import deliberate as dl  # noqa: E402
from fact_check import check_answer  # noqa: E402
from turn_router import Route, TurnRouter  # noqa: E402
import knowledge  # noqa: E402

load_env()


@dataclass
class RafiqConfig:
    model: str = field(default_factory=lambda: os.environ.get("RAFIQ_LLM_MODEL", "claude-haiku-5-5"))
    think_model: str = field(default_factory=lambda: os.environ.get("RAFIQ_THINK_MODEL", "claude-sonnet-5-5"))
    # decision #59: measured 5.5-9 s for a deliberate answer with one tool round -> 8 s was too tight
    think_timeout_s: float = field(default_factory=lambda: float(os.environ.get("RAFIQ_THINK_TIMEOUT_S") or 12))
    think_timeout_health_s: float = field(
        default_factory=lambda: float(os.environ.get("RAFIQ_THINK_TIMEOUT_HEALTH_S") or 15))
    still_after_s: float = 6.0     # "still with you" line if the answer is not ready yet
    think_effort: str = "high"     # safety topics (Sonnet 5.5 default is high)
    think_effort_other: str = "medium"  # other deliberate topics: faster, still adaptive thinking
    think_max_tokens: int = 4000   # thinking + the small JSON answer
    n8n_base_url: str = field(default_factory=lambda: os.environ.get("N8N_BASE_URL", ""))
    n8n_secret: str = field(default_factory=lambda: os.environ.get("N8N_SHARED_SECRET", ""))
    tool_timeout_s: float = field(default_factory=lambda: float(os.environ.get("N8N_TOOL_TIMEOUT_S", "2")))
    backend_url: str = field(default_factory=lambda: os.environ.get("BACKEND_URL", "http://localhost:8000/api/v1"))
    tools_via: str = field(default_factory=lambda: (os.environ.get("RAFIQ_TOOLS_VIA") or "auto").strip().lower())
    health_timeout_s: float = 1.0  # startup n8n health check
    # Haiku 5.5 thinks adaptively and thinking counts in max_tokens: 400 cut replies mid-word (report 22-30,
    # work_nearby / confused_who). Replies stay short because of the prompt, not because of this cap.
    max_tokens: int = 1500
    effort: str = "low"            # latency first (Haiku 5.5 default is medium)
    max_tool_rounds: int = 6
    router_timeout_s: float = 1.5


# ---------------------------------------------------------------- tools (spec §11.4 + Parts B, D, F)
def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


S = {"type": "string"}
TOOLS: list[dict[str, Any]] = [
    {"name": "get_worker_profile", "description": "Get the worker's name, language, level and usual area.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "set_availability", "description": "Record whether the worker wants to work today and in which area. "
                                                "available=false when the worker chooses to rest today (no penalty).",
     "input_schema": _obj({"worker_id": S, "available": {"type": "boolean"},
                           "area": {"type": "string", "description": "area or landmark, e.g. 'bab-souika'"}},
                          ["worker_id", "available"])},
    {"name": "get_heat_status", "description": "Current heat level (normal/warm/dangerous/extreme) and rule for an area. "
                                               "Call it before offering missions.",
     "input_schema": _obj({"area": S}, ["area"])},
    {"name": "list_available_missions", "description": "Missions in the worker's own area that they can accept now "
                                                       "(max 2): area, homes, time window, total price in TND.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "find_missions_nearby", "description": "When there is no mission in the worker's area (or after a "
                                                    "decline + 'another mission'): open missions in the nearest other "
                                                    "areas, max 2, sorted by distance, with km, walking/riding minutes, "
                                                    "homes, window and total. Empty with a reason if none in range or "
                                                    "if the heat forbids distant work.",
     "input_schema": _obj({"worker_id": S, "area_or_coords": {"type": "string", "description": "area or 'lat,lon'"}},
                          ["worker_id"])},
    {"name": "notify_when_available", "description": "Nothing in range: register 'call me when a mission appears "
                                                     "near me' (until: 'HH:MM' local, default end of day).",
     "input_schema": _obj({"worker_id": S, "area": S, "until": S}, ["worker_id"])},
    {"name": "get_price_breakdown", "description": "Line-by-line price of a mission (keys explained in the system "
                                                   "prompt). Use only when the worker asks why/how much.",
     "input_schema": _obj({"mission_id": S}, ["mission_id"])},
    {"name": "accept_mission", "description": "Accept a mission for the worker (only after a clear yes).",
     "input_schema": _obj({"mission_id": S, "worker_id": S}, ["mission_id"])},
    {"name": "decline_mission", "description": "Decline a mission. Never any penalty; it is offered to someone else.",
     "input_schema": _obj({"mission_id": S, "worker_id": S}, ["mission_id"])},
    {"name": "contest_price", "description": "Open a price contest; a person from the cooperative will check.",
     "input_schema": _obj({"mission_id": S, "worker_id": S, "reason_text": S}, ["mission_id", "reason_text"])},
    {"name": "report_unwell", "description": "The worker feels unwell: sends an ALERT (SMS) to their emergency contact "
                                             "and a supervisor, pauses their mission (no penalty). It does NOT send "
                                             "anyone: never say someone is coming. severity=severe for fainting, chest "
                                             "pain, confusion, vomiting, cannot stand, very hot and not sweating.",
     "input_schema": _obj({"worker_id": S, "area_or_coords": {"type": "string", "description": "area or 'lat,lon'"},
                           "severity": {"type": "string", "enum": ["mild", "severe"]}, "worker_words": S},
                          ["worker_id", "severity"])},
    {"name": "find_shade", "description": "Nearest shade / rest / water points with walking minutes (mild cases only).",
     "input_schema": _obj({"area_or_coords": S}, ["area_or_coords"])},
    {"name": "request_human_callback", "description": "A person from the cooperative will call the worker back. Use "
                                                      "when you are not sure of a rule, amount or decision, or the "
                                                      "worker reports a payment / conflict problem. No time promised.",
     "input_schema": _obj({"worker_id": S, "topic": S,
                           "urgency": {"type": "string", "enum": ["low", "normal", "urgent"]}},
                          ["worker_id", "topic"])},
    {"name": "pause_my_mission", "description": "Pause the worker's accepted / in-progress mission (broken cart, "
                                                "must stop, conflict on the street). Never a penalty. Not for health: "
                                                "report_unwell already pauses.",
     "input_schema": _obj({"worker_id": S, "reason": S}, ["worker_id"])},
    {"name": "get_worker_context", "description": "The worker's profile, today's missions, heat, last missions, "
                                                  "earnings, previous call summaries, open contests and rules.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "get_earnings", "description": "Worker ledger: paid today, paid this month, still due, protection saved.",
     "input_schema": _obj({"worker_id": S}, ["worker_id"])},
    {"name": "get_delivery_summary", "description": "After a delivery: per material quantity x unit price = subtotal, "
                                                    "total, cash paid or still due, protection saved, month total.",
     "input_schema": _obj({"mission_id": S}, ["mission_id"])},
    {"name": "confirm_cash_received", "description": "Payment check call only: record the worker's answer to 'did you "
                                                     "receive X dinars in cash from the collaborator?'. received=false "
                                                     "-> the cooperative pays them from the guarantee, no penalty.",
     "input_schema": _obj({"mission_id": S, "worker_id": S, "received": {"type": "boolean"},
                           "via": {"type": "string", "enum": ["voice", "keypad"]}}, ["mission_id", "received"])},
    {"name": "end_call", "description": "Call this once at the very end of the call with a one-line English summary "
                                        "and the same summary in Darija (Arabic script): it is your memory for the "
                                        "next call.",
     "input_schema": _obj({"summary": S, "summary_darija": S,
                           "outcome": {"type": "string", "description": "accepted|declined|rest|unwell|no_work|"
                                                                         "contest|callback|other"}},
                          ["summary"])},
]
for _t in TOOLS:
    _t["eager_input_streaming"] = True  # fast path streams; inputs are validated before running (validate_input)
# Deliberate path: non-streaming requests -> no eager_input_streaming; no end_call (the fast path closes calls).
THINK_TOOLS = [{k: v for k, v in t.items() if k != "eager_input_streaming"} for t in TOOLS if t["name"] != "end_call"]

WEBHOOKS = {
    "get_worker_profile": "rafiq/profile", "set_availability": "rafiq/availability", "get_heat_status": "rafiq/heat",
    "list_available_missions": "rafiq/missions", "get_price_breakdown": "rafiq/price",
    "accept_mission": "rafiq/accept", "decline_mission": "rafiq/decline", "contest_price": "rafiq/contest",
    "report_unwell": "rafiq/unwell", "find_shade": "rafiq/shade", "end_call": "rafiq/end",
    "find_missions_nearby": "rafiq/nearby", "notify_when_available": "rafiq/notify",
    "request_human_callback": "rafiq/callback", "get_worker_context": "rafiq/context",
    "get_earnings": "rafiq/earnings", "get_delivery_summary": "rafiq/delivery-summary",
    "pause_my_mission": "rafiq/pause", "confirm_cash_received": "rafiq/cash-received",
}
WORKER_SCOPED = {"get_worker_profile", "set_availability", "list_available_missions", "accept_mission",
                 "decline_mission", "contest_price", "report_unwell", "end_call", "find_missions_nearby",
                 "notify_when_available", "request_human_callback", "get_worker_context", "get_earnings",
                 "pause_my_mission", "confirm_cash_received"}
TOOL_SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
CALL_WITH_SUMMARY = ("delivery_confirmed", "payment_check")  # outbound calls that open with backend amounts
LINES_AFTER_TOOL = {"accept_mission": ["protection_reminder", "delivery_instructions"],
                    "decline_mission": ["after_decline"]}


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


def context_block(worker_id: str | None, language: str, reason: str, memory: list[dict] | None = None,
                  opening: str = "", call_data: dict | None = None, wellbeing_asked: bool = False) -> str:
    out = (f"CALL CONTEXT: worker_id={worker_id or 'unknown'}; preferred language={language}; "
           f"call reason={reason}. Use this worker_id in tools. If worker_id is unknown, ask for the name "
           f"kindly and do not call worker tools.\n"
           "FIXED LINES the system says by itself (never repeat them): after accept_mission the protection reminder "
           "and the delivery instructions; after decline_mission the question 'another mission today, or rest "
           "today?'. Continue from the worker's answer.")
    if memory:
        out += "\nPREVIOUS CALLS WITH THIS WORKER (newest first, for continuity; do not read them out):\n" + "\n".join(
            f"- {m.get('at')}: {m.get('summary_darija') or ''} / {m.get('summary_en') or ''}" for m in memory)
    if opening:
        out += f"\nYOU ALREADY SAID AT THE START OF THIS CALL: {opening}"
    out += ("\nWELLBEING QUESTION: ALREADY ASKED in this call -> never ask how the worker is again; answer directly."
            if wellbeing_asked else
            "\nWELLBEING QUESTION: not asked yet -> if the worker asks for something, answer it in THIS reply, with at "
            "most a short warm 'لاباس عليك؟' at the start (never instead of the answer).")
    if call_data:
        out += "\nCALL DATA (from the backend; quote numbers only from here or from tools): " + \
            json.dumps(call_data, ensure_ascii=False, default=str)
    return out


# ---------------------------------------------------------------- wellbeing question: once per call (decision #62)
_WELLBEING = ["لاباس عليك", "لاباس؟", "لاباس ؟", "كيفاش حالك", "شنية أحوالك", "شنوة أحوالك", "تحس روحك",
              "labes", "comment allez-vous", "comment ça va", "comment vous allez", "vous allez bien",
              "vous vous sentez", "how are you", "are you ok", "are you feeling", "how do you feel"]


def is_wellbeing_question(sentence: str) -> bool:
    s = (sentence or "").strip().lower()
    return ("?" in s or "؟" in s) and any(w in s for w in _WELLBEING)


ANSWER_NOW_NOTE = ("[NOTE FROM THE SYSTEM, not from the worker: you already asked how the worker is. Answer the "
                   "worker's last message NOW, in the worker's language, using the tools (missions, nearby missions, "
                   "price...). Do not ask how they are again.]")


# ---------------------------------------------------------------- brain
TextCallback = Callable[[str], Awaitable[None] | None]
LineCallback = Callable[[str, str], Awaitable[None] | None]   # (line_id, text)


async def _call(cb: Callable | None, *args) -> None:
    if cb:
        res = cb(*args)
        if asyncio.iscoroutine(res):
            await res


class RafiqBrain:
    """One call = one RafiqBrain. `turn(user_text)` routes, answers (streaming checked sentences through on_text,
    fixed lines through on_line) and runs tools until done."""

    def __init__(self, client: Any = None, executor: ToolExecutor | None = None, cfg: RafiqConfig | None = None,
                 worker_id: str | None = None, language: str = "darija", reason: str = "inbound",
                 rewriter: script_guard.Rewriter | None = None, check_script: bool | None = None,
                 mission_id: str | None = None, router: TurnRouter | None = None, deliberate: bool = True):
        self.cfg = cfg or RafiqConfig()
        if client is None:
            import anthropic  # imported lazily so tests run without the SDK/API key

            # Clear MissingKeyError instead of the SDK's "Could not resolve authentication method".
            require_keys(["ANTHROPIC_API_KEY"], "Rafiq (Claude)", exit_on_missing=False)
            client = anthropic.AsyncAnthropic()
        self.client = client
        self.executor = executor or ToolExecutor(self.cfg)
        self.worker_id, self.language, self.reason, self.mission_id = worker_id, language, reason, mission_id
        self.system = [
            {"type": "text", "text": load_system_prompt(), "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": context_block(worker_id, language, reason)},
        ]
        self.think_system = (self.system[0]["text"] + "\n\n" + dl.THINK_INSTRUCTIONS + "\n\n" +
                             knowledge.prompt_block())
        self.messages: list[dict[str, Any]] = []
        self.transcript: list[tuple[str, str]] = []   # (Worker|Rafiq, text) for the deliberate prompt and summaries
        self.ended = False
        self.started = time.time()
        # Darija replies must be 100% Arabic script before TTS (decision #45); FR/EN calls are not checked.
        self.check_script = script_guard.is_darija(language) if check_script is None else check_script
        self.rewriter = rewriter or script_guard.anthropic_rewriter(self.client, self.cfg.model)
        self.router = router or TurnRouter(self.client, self.cfg.model, self.cfg.router_timeout_s)
        self.deliberate_enabled = deliberate
        self.events: list[dict[str, Any]] = []        # script guard + fact check + fallbacks (logs)
        self.routes: list[dict[str, Any]] = []        # one per turn: route, reason, ms (logs)
        self.memory: list[dict[str, Any]] = []
        self.call_data: dict[str, Any] = {}
        self.opening_text = ""
        self._prepared = False
        self._summary_saved = False
        self.wellbeing_asked = False  # set by the opening line ("لاباس عليك؟") or the first reply that asks it
        self.payment_check_pending = False  # payment_check call: waiting for the worker's yes / no (decision #67)
        self.payment_check_unclear = 0

    # ------------------------------------------------------------ call start
    def _refresh_context_block(self) -> None:
        self.system[1]["text"] = context_block(self.worker_id, self.language, self.reason, self.memory,
                                               self.opening_text, self.call_data or None, self.wellbeing_asked)

    async def prepare(self) -> None:
        """Once per call: load the last 3 call summaries (memory) and, for a confirmation call, the delivery data."""
        if self._prepared:
            return
        self._prepared = True
        if not self.worker_id:
            return
        try:
            ctx, _ = await self.executor.execute("get_worker_context", {"worker_id": self.worker_id})
            if isinstance(ctx, dict):
                self.memory = ctx.get("call_summaries") or []
        except Exception:  # noqa: BLE001 - memory is a bonus, never blocks a call
            self.memory = []
        if self.reason in CALL_WITH_SUMMARY and self.mission_id:
            summary, _ = await self.executor.execute("get_delivery_summary", {"mission_id": self.mission_id})
            earnings, _ = await self.executor.execute("get_earnings", {"worker_id": self.worker_id})
            self.call_data = {"delivery_summary": summary, "earnings": earnings}
        self._refresh_context_block()

    async def opening(self, on_text: TextCallback | None = None, on_line: LineCallback | None = None) -> list[str]:
        """What Rafiq says first. Outbound confirmation call: greeting + the deterministic money sentences
        (confirmation.py, numbers from the backend only) + 'how are you?'. Other calls: [] (the caller plays its
        own opening lines). The text is kept in the system context so the model never repeats or recomputes it."""
        await self.prepare()
        if self.reason not in CALL_WITH_SUMMARY:
            return []
        from confirmation import confirmation_sentences, payment_check_sentences
        from voice_lines import line_text
        summary = self.call_data.get("delivery_summary") or {}
        said = [await self._say_line("greeting", on_text, on_line)]
        if not isinstance(summary, dict) or summary.get("ok") is False or not summary.get("lines"):
            text = line_text("not_sure_callback", self.language)
            await _call(on_text, text)
            said.append(text)
        elif self.reason == "payment_check":  # decision #67: amounts, then "did you receive X in cash?" + keypad
            for s in payment_check_sentences(summary, self.call_data.get("earnings") or {}):
                await _call(on_text, s)
                said.append(s)
            said.append(await self._say_line("payment_check_keypad", on_text, on_line))
            self.payment_check_pending = True
        else:
            for s in confirmation_sentences(summary, self.call_data.get("earnings") or {}) + ["كيفاش حالك اليوم؟"]:
                await _call(on_text, s)
                said.append(s)
        self.opening_text = " ".join(said)
        self.transcript.append(("Rafiq", self.opening_text))
        self.wellbeing_asked = any(is_wellbeing_question(s) for s in said)
        self._refresh_context_block()
        return said

    def note_opening(self, text: str) -> None:
        """bot.py played the fixed opening lines itself (the greeting asks "لاباس عليك؟"): remember it."""
        self.opening_text = text
        self.transcript.append(("Rafiq", text))
        done, rest = script_guard.split_sentences(text + " ")
        self.wellbeing_asked = self.wellbeing_asked or any(is_wellbeing_question(s) for s in done + [rest])
        self._refresh_context_block()

    # ------------------------------------------------------------ one turn
    async def turn(self, user_text: str, on_text: TextCallback | None = None,
                   on_line: LineCallback | None = None) -> str:
        """Route the worker's words, answer, run tools, say the fixed lines that follow tools. Returns all text said
        this turn (holding / fixed lines included). on_text gets checked sentences as soon as they are ready."""
        await self.prepare()
        if self.payment_check_pending:
            said_pc = await self._payment_check_turn(user_text, on_text, on_line)
            if said_pc is not None:
                return said_pc
        last_rafiq = next((t for who, t in reversed(self.transcript) if who == "Rafiq"), "")
        route = (await self.router.classify(user_text, last_rafiq) if self.deliberate_enabled
                 else Route("scripted", "deliberate path disabled", "flow"))
        self.routes.append({**route.as_dict(), "text": user_text})
        self.transcript.append(("Worker", user_text))
        self._turn_tools: dict[str, Any] = {}
        if route.route == "deliberate":
            said = await self._deliberate(user_text, route, on_text, on_line)
        else:
            said = await self._fast(user_text, on_text)
            if not [s for s in said if s.strip()]:  # nothing usable came out (cut / empty): never leave silence
                self.events.append({"type": "empty_fast_turn", "rerouted": "deliberate"})
                self.routes[-1]["route"] = "deliberate (after empty fast turn)"
                said = await self._deliberate(user_text, route, on_text, on_line)
        asked = any(s.strip().endswith(("?", "؟")) for s in said)
        for tool in [t for t in LINES_AFTER_TOOL if t in self._turn_tools and self._tool_ok(t)]:
            if tool == "decline_mission" and asked:  # Rafiq already asked the next question (e.g. a 2nd offer)
                continue
            for line_id in LINES_AFTER_TOOL[tool]:
                said.append(await self._say_line(line_id, on_text, on_line, history=True))
        text = " ".join(s.strip() for s in said if s and s.strip())
        self.transcript.append(("Rafiq", text))
        if any(is_wellbeing_question(s) for s in said):
            self.wellbeing_asked = True
        self._refresh_context_block()
        return text

    async def _payment_check_turn(self, user_text: str, on_text: TextCallback | None,
                                  on_line: LineCallback | None) -> str | None:
        """Payment check (decision #67), deterministic: a clear yes / no (voice or keypad 1 / 2) is recorded with
        confirm_cash_received and answered with fixed lines + a sentence built from the backend amount. Unclear once ->
        ask again; unclear twice -> the model continues (it has the same tool). Returns None to fall through."""
        from confirmation import dispute_sentence, yes_no
        ans = yes_no(user_text)
        self.transcript.append(("Worker", user_text))
        if ans is None:
            self.payment_check_unclear += 1
            if self.payment_check_unclear >= 2:
                self.transcript.pop()
                self.payment_check_pending = False
                return None
            self.routes.append({"route": "scripted", "reason": "payment_check unclear", "text": user_text})
            text = await self._say_line("payment_check_repeat", on_text, on_line)
            self.transcript.append(("Rafiq", text))
            return text
        self.routes.append({"route": "scripted", "reason": f"payment_check {ans}", "text": user_text})
        via = "keypad" if "[dtmf" in user_text.lower() or user_text.strip() in ("1", "2") else "voice"
        result, _ = await self.executor.execute("confirm_cash_received", {"mission_id": self.mission_id,
                                                                          "received": ans == "yes", "via": via},
                                                worker_id=self.worker_id)
        self.payment_check_pending = False
        said: list[str] = []
        if isinstance(result, dict) and result.get("ok") is False:
            said.append(await self._say_line("not_sure_callback", on_text, on_line))
            self.events.append({"type": "payment_check_failed", "error": result.get("error")})
        elif ans == "yes":
            said.append(await self._say_line("payment_check_thanks", on_text, on_line))
        else:
            said.append(await self._say_line("payment_check_dispute", on_text, on_line))
            if isinstance(result, dict) and result.get("cooperative_pays") is not None:
                s = dispute_sentence(result)
                await _call(on_text, s)
                said.append(s)
        self.call_data["payment_check"] = result
        text = " ".join(said)
        self.transcript.append(("Rafiq", text))
        self._refresh_context_block()
        return text

    def _tool_ok(self, name: str) -> bool:
        r = self._turn_tools.get(name)
        return isinstance(r, dict) and r.get("ok", True) is not False

    async def _say_line(self, line_id: str, on_text: TextCallback | None, on_line: LineCallback | None,
                        history: bool = False) -> str:
        from voice_lines import line_text
        text = line_text(line_id, self.language)
        if on_line:
            await _call(on_line, line_id, text)
        else:
            await _call(on_text, text)
        if history and self.messages and self.messages[-1]["role"] == "assistant":
            self._append_assistant_text(text)
        return text

    def _append_assistant_text(self, text: str) -> None:
        last = self.messages[-1]
        blocks = last["content"] if isinstance(last["content"], list) else [{"type": "text", "text": last["content"]}]
        last["content"] = list(blocks) + [{"type": "text", "text": text}]

    # ------------------------------------------------------------ fast path
    async def _fast(self, user_text: str, on_text: TextCallback | None) -> list[str]:
        """Streaming tool loop; each complete sentence is script-checked and emitted at once."""
        said: list[str] = []
        buf = {"text": "", "changed": False, "holding_said": False}

        asked_before = self.wellbeing_asked

        async def emit(sentence: str) -> None:
            if not sentence.strip():
                return
            if is_wellbeing_question(sentence):  # asked ONCE per call, never twice, never instead of an answer
                if asked_before or buf.get("wellbeing_in_turn"):
                    self.events.append({"type": "wellbeing_dropped", "sentence": sentence.strip()})
                    buf["dropped"] = True
                    return
                buf["wellbeing_in_turn"] = True
            if self.check_script:
                status, final, info = await script_guard.enforce_arabic_script(sentence.strip(), self.rewriter,
                                                                               self.language)
                if status != "ok":
                    buf["changed"] = True
                    from voice_lines import line_text
                    if status == "failed":
                        if buf["holding_said"]:
                            final = ""
                        else:
                            final = line_text("holding", self.language)
                            buf["holding_said"] = True
                    self.events.append({"type": "script_guard", "status": status, **info, "said": final})
                    if not final:
                        return
                sentence = final
            said.append(sentence.strip())
            await _call(on_text, sentence.strip() + " ")

        async def on_token(tok: str) -> None:
            buf["text"] += tok
            done, buf["text"] = script_guard.split_sentences(buf["text"])
            for s in done:
                await emit(s)

        async def flush(truncated: bool = False) -> None:  # end of each model response (before tools run)
            rest, buf["text"] = buf["text"], ""
            if truncated and rest.strip():
                self.events.append({"type": "truncated_fragment_dropped", "fragment": rest.strip()})
                return
            await emit(rest)

        await self._stream_loop(user_text, on_token, flush)
        if buf.get("dropped") and not [s for s in said if not is_wellbeing_question(s)]:
            # the model only asked "how are you?" again: one more pass that must answer the request (decision #62)
            await self._stream_loop(ANSWER_NOW_NOTE, on_token, flush)
            self.events.append({"type": "answer_now_reprompt"})
        if buf["changed"] or buf.get("dropped"):
            self._replace_last_reply(" ".join(said))
        if any(is_wellbeing_question(s) for s in said):
            self.wellbeing_asked = True
        return said

    def _replace_last_reply(self, text: str) -> None:
        """Keep the corrected text in the history so the model does not copy its Latin words next turn."""
        last = self.messages[-1] if self.messages else None
        if last and last["role"] == "assistant":
            blocks = last["content"] if isinstance(last["content"], list) else []
            if not any(getattr(b, "type", None) == "tool_use" or (isinstance(b, dict) and b.get("type") == "tool_use")
                       for b in blocks):
                last["content"] = [{"type": "text", "text": text}]

    async def _stream_loop(self, user_text: str, on_token, flush) -> None:
        self.messages.append({"role": "user", "content": user_text})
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
                            await on_token(event.text)
                    response = await stream.get_final_message()
                json_retries = 0
            except ValueError:  # tool-input JSON the SDK could not parse at all: re-issue (bounded)
                json_retries += 1
                if json_retries > 2:
                    raise
                continue
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            await flush(response.stop_reason == "max_tokens")  # a cut sentence is never spoken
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
        if self.messages and self.messages[-1]["role"] == "user" and isinstance(self.messages[-1]["content"], list):
            # loop ended on tool results (rounds exhausted / refusal): close the turn so history stays valid
            self.messages.append({"role": "assistant", "content": [{"type": "text", "text": "..."}]})

    async def _run_tool(self, block: Any) -> dict[str, Any]:
        args = block.input if isinstance(block.input, dict) else {}
        err = validate_input(block.name, block.input)
        if err:
            return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                    "content": json.dumps({"INVALID_INPUT": err})}
        if block.name == "end_call":
            args = {**args, "language": self.language, "duration_s": round(time.time() - self.started, 1),
                    "tools_called": [c["tool"] for c in self.executor.calls], "call_reason": self.reason}
        result = await self._tool(block.name, args)
        if block.name == "end_call":
            self.ended = True
            self._summary_saved = True
        is_error = isinstance(result, dict) and result.get("ok") is False
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": is_error,
                "content": json.dumps(result, ensure_ascii=False)}

    async def _tool(self, name: str, args: dict) -> Any:
        result, _ = await self.executor.execute(name, args, worker_id=self.worker_id)
        if hasattr(self, "_turn_tools"):
            self._turn_tools[name] = result
        return result

    # ------------------------------------------------------------ deliberate path
    def _timeout_for(self, route: Route) -> float:
        return self.cfg.think_timeout_health_s if route.is_safety else self.cfg.think_timeout_s

    async def _deliberate(self, user_text: str, route: Route, on_text: TextCallback | None,
                          on_line: LineCallback | None) -> list[str]:
        """Thinking line at once -> (safety: alert first) -> think (with a 'still with you' line after ~6 s) ->
        checked reply, or a fallback that depends on the situation (decisions #58-#61)."""
        t0 = time.perf_counter()
        said = [await self._say_line("thinking_health" if route.is_safety or route.topic in ("emotion",)
                                     else "thinking_short", on_text, on_line)]
        kb = knowledge.match(user_text, route.topic)
        rec: dict[str, Any] = {"type": "deliberate", "topic": route.topic, "safety_guess": route.safety,
                               "kb_match": [f["id"] for f in kb]}
        self.events.append(rec)
        known: dict[str, Any] = {"tool": self._turn_tools, "rules": {}, "context": {}, "kb": knowledge.by_id()}
        timeout = self._timeout_for(route)
        task = None
        try:
            await self._prefetch(user_text, route, known, rec)  # fast backend calls (ms), alerts first if safety
            task = asyncio.create_task(self._think(user_text, route, known, rec, kb))
            done, _ = await asyncio.wait({task}, timeout=min(self.cfg.still_after_s, timeout))
            if not done and timeout <= self.cfg.still_after_s:
                raise asyncio.TimeoutError
            if not done:  # long thinking: reassure once, keep waiting until the topic's timeout
                said.append(await self._say_line("thinking_still", on_text, on_line))
                left = max(0.1, timeout - (time.perf_counter() - t0))
                answer, problems = await asyncio.wait_for(task, left)
            else:
                answer, problems = task.result()
        except Exception as e:  # noqa: BLE001 - timeout, API error, bad JSON -> situation-aware fallback
            if task and not task.done():
                task.cancel()
            rec["error"] = "timeout" if isinstance(e, asyncio.TimeoutError) else type(e).__name__
            said += await self._fallback(user_text, route.safety if route.is_safety else "none", route, on_text,
                                         on_line, rec, known, kb)
            rec["ms"] = round((time.perf_counter() - t0) * 1000)
            self._history_pair(user_text, " ".join(said[1:]))
            return said
        severity = dl.max_severity(route.safety if route.is_safety else "none", answer.get("safety_level"))
        rec.update({"answer": answer, "problems": problems, "severity": severity})
        spoken = None
        if not problems:
            if answer.get("needs_human") and "request_human_callback" not in self._turn_tools:
                await self._tool("request_human_callback", {"topic": answer.get("callback_topic") or user_text[:200],
                                                            "urgency": "urgent" if severity == "severe" else "normal"})
                rec["callback"] = "created (needs_human)"
            spoken = await self._speak_checked(answer, known, severity, user_text, kb, on_text, on_line, rec)
        if spoken is None:
            said += await self._fallback(user_text, severity, route, on_text, on_line, rec, known, kb)
        else:
            said += spoken
        rec["ms"] = round((time.perf_counter() - t0) * 1000)
        self._history_pair(user_text, " ".join(said[1:]))
        return said

    async def _prefetch(self, user_text: str, route: Route, known: dict[str, Any], rec: dict[str, Any]) -> None:
        """Before the slow model: the worker's context (heat level, earnings, rules) and, for a health/safety
        message, report_unwell NOW (contact + supervisor alerted at once; the model then needs no tool round)."""
        if not self.worker_id:
            return
        ctx = await self._tool("get_worker_context", {"worker_id": self.worker_id})
        known["context"] = ctx if isinstance(ctx, dict) else {}
        known["rules"] = known["context"].get("rules") or {}
        if self.call_data:
            known["context"] = {**known["context"], "call": self.call_data}
        if route.is_safety and "report_unwell" not in self._turn_tools:
            await self._report_unwell(route.safety if route.safety != "none" else "mild", user_text)
            rec["report_unwell"] = "before thinking"

    async def _report_unwell(self, severity: str, user_text: str) -> None:
        """Call report_unwell, or call it again only to ESCALATE mild -> severe."""
        prev = self._turn_tools.get("report_unwell")
        if isinstance(prev, dict) and (prev.get("severity") == "severe" or severity != "severe"):
            return
        await self._tool("report_unwell", {"severity": severity, "worker_words": user_text})

    def _heat_level(self, known: dict[str, Any]) -> str:
        heat = (known.get("context") or {}).get("heat") or {}
        level = heat.get("level") if isinstance(heat, dict) else None
        tool = self._turn_tools.get("get_heat_status")
        if isinstance(tool, dict) and tool.get("level"):
            level = tool["level"]
        return level or "normal"

    def _kb_ids(self, kb: list[dict[str, Any]], known: dict[str, Any]) -> list[str]:
        ids = [f["id"] for f in kb]
        if self._heat_level(known) in ("dangerous", "extreme") and "heat_rules" not in ids:
            ids.append("heat_rules")  # in dangerous/extreme heat the rule always answers "can I work?"
        return ids

    async def _think(self, user_text: str, route: Route, known: dict[str, Any], rec: dict[str, Any],
                     kb: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
        """Thinking model (tools allowed) -> JSON answer -> fact check -> one rewrite if needed.
        Returns (answer, remaining problems)."""
        fetched = {k: v for k, v in self._turn_tools.items() if k != "get_worker_context"}
        msgs: list[dict[str, Any]] = [{"role": "user", "content": dl.build_user_content(
            known["context"], self.transcript[:-1], user_text, route.as_dict(), None, fetched=fetched,
            kb_hint=self._kb_ids(kb, known), heat_level=self._heat_level(known))}]
        effort = self.cfg.think_effort if route.is_safety else self.cfg.think_effort_other
        answer = await self._think_call(msgs, effort)
        severity = dl.max_severity(route.safety if route.is_safety else "none", answer.get("safety_level"))
        if severity == "severe" and self.worker_id:
            await self._report_unwell("severe", user_text)  # escalate (never alert for a non-health topic)
            rec.setdefault("report_unwell", "escalated to severe")
        problems = self._check(answer, known, severity, user_text, kb)
        rec["first_problems"] = problems
        if problems:
            msgs.append({"role": "user", "content": dl.fix_request(problems)})
            answer = await self._think_call(msgs, effort)
            severity = dl.max_severity(severity, answer.get("safety_level"))
            problems = self._check(answer, known, severity, user_text, kb)
            rec["rewritten"] = True
        return answer, problems

    def _check(self, answer: dict[str, Any], known: dict[str, Any], severity: str, user_text: str = "",
               kb: list[dict[str, Any]] | None = None) -> list[str]:
        unwell = self._turn_tools.get("report_unwell") or {}
        return check_answer(answer, known, severe=severity == "severe",
                            shade_under_1_min=bool(isinstance(unwell, dict) and
                                                   unwell.get("shade_under_1_min_if_someone_helps")),
                            worker_text=user_text, kb_available=self._kb_ids(kb or [], known))

    async def _think_call(self, msgs: list[dict[str, Any]], effort: str | None = None) -> dict[str, Any]:
        """One structured answer, running the tools the model asks for (appends to msgs)."""
        for _ in range(self.cfg.max_tool_rounds):
            resp = await self.client.messages.create(
                model=self.cfg.think_model, max_tokens=self.cfg.think_max_tokens,
                system=[{"type": "text", "text": self.think_system, "cache_control": {"type": "ephemeral"}},
                        {"type": "text", "text": self.system[1]["text"]}],
                tools=THINK_TOOLS, messages=msgs, thinking={"type": "adaptive"},
                output_config={"effort": effort or self.cfg.think_effort,
                               "format": {"type": "json_schema", "schema": dl.ANSWER_SCHEMA}})
            if resp.stop_reason == "refusal":
                raise RuntimeError("refusal")
            if resp.stop_reason == "max_tokens":
                raise RuntimeError("answer truncated (max_tokens)")
            msgs.append({"role": "assistant", "content": resp.content})
            uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
            if not uses:
                return dl.parse_answer(resp.content)
            results = []
            for b in uses:
                err = validate_input(b.name, b.input)
                res = {"INVALID_INPUT": err} if err else await self._tool(b.name, dict(b.input))
                results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": bool(err) or (
                    isinstance(res, dict) and res.get("ok") is False), "content": json.dumps(res, ensure_ascii=False)})
            msgs.append({"role": "user", "content": results})
        raise RuntimeError("too many tool rounds")

    async def _speak_checked(self, answer: dict[str, Any], known: dict[str, Any], severity: str, user_text: str,
                             kb: list[dict[str, Any]], on_text: TextCallback | None,
                             on_line: LineCallback | None, rec: dict[str, Any]) -> list[str] | None:
        """Arabic-script check; a REWRITTEN reply is fact-checked again (a cut or changed rewrite is never spoken).
        Then sentence by sentence. None = caller uses the fallback."""
        reply = answer["reply_darija"]
        if self.check_script:
            status, reply, info = await script_guard.enforce_arabic_script(reply, self.rewriter, self.language)
            if status != "ok":
                self.events.append({"type": "script_guard", "status": status, **info})
                rec["script_guard"] = status
            if status == "failed":
                return None
            if status == "rewritten":
                again = self._check({**answer, "reply_darija": reply}, known, severity, user_text, kb)
                if again:
                    rec["after_script_rewrite"] = again
                    return None
        done, rest = script_guard.split_sentences(reply)
        out = []
        sentences = done + ([rest] if rest.strip() else [])
        for s in sentences:
            if (self.wellbeing_asked and rec.get("topic") != "safety" and is_wellbeing_question(s)
                    and len(sentences) > 1):  # asked once per call (decision #62); safety topics may ask
                self.events.append({"type": "wellbeing_dropped", "sentence": s.strip()})
                continue
            await _call(on_text, s.strip() + " ")
            out.append(s.strip())
        return out

    async def _say_text(self, text: str, on_text: TextCallback | None) -> str:
        await _call(on_text, text.strip() + " ")
        return text.strip()

    @staticmethod
    def _minutes_words(n: int) -> str:
        from darija_numbers import to_words
        n = int(n or 1)
        return {1: "دقيقة", 2: "دقيقتين"}.get(n) or (f"{to_words(n)} دقايق" if n <= 10 else f"{to_words(n)} دقيقة")

    async def _fallback(self, user_text: str, severity: str, route: Route, on_text, on_line,
                        rec: dict[str, Any], known: dict[str, Any] | None = None,
                        kb: list[dict[str, Any]] | None = None) -> list[str]:
        """No trustworthy model answer (timeout, failed checks). Deterministic, from tools + knowledge base:
        - severe: the full safe line (190, don't walk, stay where you are, contact alerted, stay on the line);
        - mild: depends on the situation (pregnancy / no water / dizzy-heat), names the real shade or water point
          from report_unwell, and says "mission paused" ONLY if a mission was really paused;
        - dangerous/extreme heat and a work/money question: the heat rule, firmly and kindly (never "not sure");
        - a knowledge-base fact for the question (+ callback when the fact says so);
        - otherwise: honest "I'm not sure, someone from the cooperative will call you" + callback."""
        known = known or {}
        kb = kb or []
        ids = [f["id"] for f in kb]
        out: list[str] = []
        if route.is_safety or severity != "none":
            sev = severity if severity != "none" else (route.safety if route.safety != "none" else "mild")
            if self.worker_id:
                await self._report_unwell(sev, user_text)
            unwell = self._turn_tools.get("report_unwell") or {}
            if sev == "severe":
                rec["fallback"] = "safety line (severe)"
                return [await self._say_line("unwell_severe_190", on_text, on_line)]
            facts = {f["id"]: f for f in knowledge.facts()}
            if "pregnancy" in ids:
                out.append(await self._say_text(facts["pregnancy"]["darija"], on_text))
                rec["fallback"] = "safety: pregnancy"
            elif "no_water" in ids:
                out.append(await self._say_text(facts["no_water"]["darija"], on_text))
                wp = unwell.get("water_point") if isinstance(unwell, dict) else None
                if wp and wp.get("name_ar"):
                    out.append(await self._say_text(
                        f"أقرب ماء: {wp['name_ar']}، {self._minutes_words(wp.get('minutes'))} على ساقيك.", on_text))
                rec["fallback"] = "safety: no water"
            else:
                out.append(await self._say_line("unwell_first_aid", on_text, on_line))
                rec["fallback"] = "safety: first aid"
            shade = (unwell.get("shade") or [None])[0] if isinstance(unwell, dict) else None
            if shade and shade.get("name_ar") and "pregnancy" not in ids:
                out.append(await self._say_text(
                    f"أقرب ظل: {shade['name_ar']}، {self._minutes_words(shade.get('minutes'))} على ساقيك.", on_text))
            paused = isinstance(unwell, dict) and unwell.get("missions_paused")
            out.append(await self._say_line("mission_paused_no_penalty" if paused else "no_penalty_stop",
                                            on_text, on_line))
            return out
        facts = {f["id"]: f for f in knowledge.facts()}
        level = self._heat_level(known)
        if level in ("dangerous", "extreme"):
            out.append(await self._say_line("heat_extreme" if level == "extreme" else "heat_dangerous",
                                            on_text, on_line))
            out.append(await self._say_text(facts["heat_rules"]["darija"], on_text))
            rec["fallback"] = f"heat rule ({level})"
            extra = next((facts[i] for i in ids if i not in ("heat_rules",) and facts[i]["callback"]), None)
            if extra:  # e.g. debts -> advance policy + a person from the cooperative calls back
                out.append(await self._say_text(extra["darija"], on_text))
                await self._callback_once(user_text)
            return out
        if kb:
            best = kb[0]
            out.append(await self._say_text(best["darija"], on_text))
            if best["callback"]:
                await self._callback_once(user_text)
            if route.topic == "equipment" and self.worker_id:
                res = await self._tool("pause_my_mission", {"reason": "equipment broken"})
                rec["paused"] = bool(isinstance(res, dict) and res.get("missions_paused"))
            rec["fallback"] = f"kb:{best['id']}"
            return out
        await self._callback_once(user_text)
        rec["fallback"] = "not sure + callback"
        return [await self._say_line("not_sure_callback", on_text, on_line)]

    async def _callback_once(self, user_text: str) -> None:
        if "request_human_callback" not in self._turn_tools and self.worker_id:
            await self._tool("request_human_callback", {"topic": user_text[:300], "urgency": "normal"})

    def _history_pair(self, user_text: str, reply: str) -> None:
        """Deliberate turns enter the fast path's history as plain text (no thinking blocks cross models), with a
        compact note of the tool results so the next fast turn knows what happened."""
        note = {k: v for k, v in self._turn_tools.items() if k != "get_worker_context"}
        content = user_text + (f"\n[tool results used by Rafiq this turn: {json.dumps(note, ensure_ascii=False)}]"
                               if note else "")
        if self.messages and self.messages[-1]["role"] == "user":
            self.messages.append({"role": "assistant", "content": [{"type": "text", "text": "..."}]})
        self.messages.append({"role": "user", "content": content})
        self.messages.append({"role": "assistant", "content": [{"type": "text", "text": reply or "..."}]})

    # ------------------------------------------------------------ call end (memory)
    async def close(self) -> None:
        """If the model never called end_call (call cut, /quit): save a short Darija + English summary anyway, so
        the next call remembers (Part B6). Never raises."""
        if self._summary_saved or not self.worker_id or not self.transcript:
            return
        self._summary_saved = True
        summary_en, summary_ar = await self._summarise()
        try:
            await self.executor.execute("end_call", {
                "summary": summary_en, "summary_darija": summary_ar, "outcome": "other", "call_reason": self.reason,
                "language": self.language, "duration_s": round(time.time() - self.started, 1),
                "tools_called": [c["tool"] for c in self.executor.calls]}, worker_id=self.worker_id)
        except Exception:  # noqa: BLE001
            pass

    async def _summarise(self) -> tuple[str, str]:
        schema = {"type": "object", "additionalProperties": False, "required": ["summary_en", "summary_darija"],
                  "properties": {"summary_en": {"type": "string"}, "summary_darija": {"type": "string"}}}
        try:
            resp = await asyncio.wait_for(self.client.messages.create(
                model=self.cfg.model, max_tokens=300,
                system="Summarise this phone call between Rafiq and a worker in ONE short sentence in English and "
                       "the same sentence in Tunisian Darija (Arabic script). Facts only.",
                messages=[{"role": "user", "content": dl.transcript_text(self.transcript, 30)}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}}), 6)
            data = json.loads("".join(getattr(b, "text", "") for b in resp.content))
            return str(data["summary_en"])[:500], str(data["summary_darija"])[:500]
        except Exception:  # noqa: BLE001
            last = self.transcript[-1][1] if self.transcript else ""
            return f"call ended without summary; last: {last[:200]}", ""
