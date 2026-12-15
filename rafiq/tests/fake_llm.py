"""A fake Anthropic AsyncAnthropic client: same surface brain.py uses (messages.stream async CM, text events,
get_final_message()). Each scripted turn is either text or tool calls. No network."""
from __future__ import annotations

from types import SimpleNamespace as NS
from typing import Any


class _Stream:
    def __init__(self, msg):
        self.msg = msg

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def gen():
            for b in self.msg.content:
                if b.type == "text":
                    for word in b.text.split(" "):
                        yield NS(type="text", text=word + " ")
        return gen()

    async def get_final_message(self):
        return self.msg


def text(t: str):
    return NS(type="text", text=t)


def tool(name: str, inp: dict, id_: str):
    return NS(type="tool_use", name=name, input=inp, id=id_)


# Fake Arabic-script rewrite (script_guard): Latin words the scripted replies may contain -> Arabic script.
FAKE_REWRITES = {"bab-souika": "باب سويقة", "Bab Souika": "باب سويقة", "Mazelt": "مازلت", "ma": "ما", "fama": "فما",
                 "hata": "حتى", "mission": "ميسيون", "mtaa": "متاع", "Souika": "سويقة", "Bab": "باب"}


class FakeClient:
    """script: list of responses; each response is a list of blocks (text()/tool()).
    A function in the script is called with the messages so far and must return a list of blocks.
    messages.create = the script-guard rewrite call: replaces known Latin words (FAKE_REWRITES), or returns
    `rewrite_reply` when set (e.g. a reply that is still Latin, to test the holding fallback)."""

    def __init__(self, script: list[Any], rewrite_reply: str | None = None, think: list[Any] | None = None,
                 route: str | None = None, think_delay_s: float = 0.0):
        self.script = list(script)
        self.requests: list[dict] = []
        self.rewrite_requests: list[dict] = []
        self.think_requests: list[dict] = []
        self.router_requests: list[dict] = []
        self.rewrite_reply = rewrite_reply
        # deliberate path: list of responses; each = dict (the JSON answer), list of blocks (e.g. tool calls) or a
        # callable(messages) returning one of those
        self.think = list(think or [])
        self.route = route  # router model answer when the keyword rules are unsure ("scripted"/"deliberate")
        self.think_delay_s = think_delay_s
        self.messages = NS(stream=self._stream, create=self._create)

    async def _create(self, **kw):
        import asyncio
        import json
        fmt = (kw.get("output_config") or {}).get("format")
        system = kw.get("system")
        system_text = system if isinstance(system, str) else " ".join(b.get("text", "") for b in system or [])
        if fmt and "DELIBERATE MODE" in system_text:
            self.think_requests.append(kw)
            if self.think_delay_s:
                await asyncio.sleep(self.think_delay_s)
            item = self.think.pop(0) if self.think else {"reply_darija": "موش متأكد.", "facts_used": [],
                                                        "uncertain": ["no script"], "needs_human": True,
                                                        "safety_level": "none", "callback_topic": "fake"}
            item = item(kw["messages"]) if callable(item) else item
            if isinstance(item, dict):
                return NS(content=[text(json.dumps(item, ensure_ascii=False))], stop_reason="end_turn")
            return NS(content=item, stop_reason="tool_use")
        if fmt and "route one message" in system_text:
            self.router_requests.append(kw)
            r = self.route or "deliberate"
            return NS(content=[text(json.dumps({"route": r, "topic": "other", "safety": "none"}))],
                      stop_reason="end_turn")
        if fmt:  # call summary at the end
            return NS(content=[text(json.dumps({"summary_en": "fake summary", "summary_darija": "ملخص"},
                                               ensure_ascii=False))], stop_reason="end_turn")
        self.rewrite_requests.append(kw)
        out = kw["messages"][-1]["content"]
        if self.rewrite_reply is not None:
            out = self.rewrite_reply
        else:
            for k in sorted(FAKE_REWRITES, key=len, reverse=True):
                out = out.replace(k, FAKE_REWRITES[k])
        return NS(content=[text(out)], stop_reason="end_turn")

    def _stream(self, **kw):
        self.requests.append(kw)
        item = self.script.pop(0) if self.script else [text("...")]
        blocks = item(kw["messages"]) if callable(item) else item
        stop = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
        return _Stream(NS(content=blocks, stop_reason=stop))


def _last_tool_result(messages) -> dict:
    import json
    for m in reversed(messages):
        if m["role"] == "user" and isinstance(m["content"], list):
            return json.loads(m["content"][-1]["content"])
    return {}


def scripted_demo_client() -> FakeClient:
    """Plays: greeting -> heat + missions -> offer with REAL tool numbers -> accept -> end. For text_cli --fake."""
    def offer(msgs):
        res = _last_tool_result(msgs)
        ms = res.get("missions") or []
        if not ms:
            return [text("ما فما حتى ميسيون توا. ارتاح، ونعيطلك كي يكون فما.")]
        m = ms[0]
        return [text(f"فما {m['homes']} ديار في {m['area']}، من {m['window']}، بـ {m['total_tnd']} دينار. تحب تاخذها؟")]

    def accept(msgs):
        res = _last_tool_result(msgs)
        mid = None
        for m in msgs:
            if m["role"] == "user" and isinstance(m["content"], list):
                import json
                r = json.loads(m["content"][-1]["content"])
                if r.get("missions"):
                    mid = r["missions"][0]["mission_id"]
        return [tool("accept_mission", {"mission_id": mid or "none"}, "t3")]

    return FakeClient([
        [text("صباح الخير، معاك رفيق. لاباس عليك؟")],
        [tool("get_heat_status", {"area": "bab-souika"}, "t1"), tool("list_available_missions", {"worker_id": "w-am-salah"}, "t2")],
        offer,
        accept,
        [text("مبروك! ما تنساش الماء والقفازات.")],
        [tool("end_call", {"summary": "accepted mission", "outcome": "accepted"}, "t4")],
        [text("بالسلامة.")],
    ])
