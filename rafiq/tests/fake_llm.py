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

    def __init__(self, script: list[Any], rewrite_reply: str | None = None):
        self.script = list(script)
        self.requests: list[dict] = []
        self.rewrite_requests: list[dict] = []
        self.rewrite_reply = rewrite_reply
        self.messages = NS(stream=self._stream, create=self._create)

    async def _create(self, **kw):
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
