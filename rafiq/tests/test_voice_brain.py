"""Part E1-E2: the voice pipeline runs the same RafiqBrain (BrainProcessor). Thinking line FIRST, then checked
sentences, then fixed lines after tools; barge-in cancels; speculative contexts ignored. Needs .venv-voice."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytest.importorskip("pipecat")
from pipecat.frames.frames import InterruptionFrame, LLMContextFrame, TTSSpeakFrame  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.frame_processor import FrameDirection  # noqa: E402

from tests.fake_llm import FakeClient, text, tool  # noqa: E402
from tests.test_deliberate import answer, make  # noqa: E402
from voice_brain import BrainProcessor, last_user_text  # noqa: E402
from voice_lines import line_text  # noqa: E402


def _drive(brain, user_text, speculation=False, interrupt_after=None):
    p = BrainProcessor(brain)
    out = []

    async def push(f, d=FrameDirection.DOWNSTREAM):
        out.append(f)
    p.push_frame = push

    async def go():
        ctx = LLMContext(messages=[{"role": "user", "content": user_text}])
        await p.process_frame(LLMContextFrame(context=ctx, speculation=speculation), FrameDirection.DOWNSTREAM)
        if interrupt_after is not None:
            await asyncio.sleep(interrupt_after)
            await p.process_frame(InterruptionFrame(), FrameDirection.DOWNSTREAM)
        if p._task:
            try:
                await p._task
            except asyncio.CancelledError:
                pass
    asyncio.run(go())
    return [f.text for f in out if isinstance(f, TTSSpeakFrame)], out, p


def test_deliberate_voice_thinking_line_first_then_checked_sentences():
    reply = ("اطلب مية وتسعين توا. ما تمشيش، أقعد في البلاصة اللي إنت فيها. بعثنا خبر للشخص متاعك. "
             "ابقى معايا على الخط.")
    fake = FakeClient([], think=[answer(reply, [("alerted", "tool:report_unwell.contact_alerted")], "severe")])
    spoken, _, p = _drive(make(fake), "t7ayart w sadri yoja3ni")
    assert spoken[0] == line_text("thinking_health")
    assert spoken[1:] == ["اطلب مية وتسعين توا.", "ما تمشيش، أقعد في البلاصة اللي إنت فيها.",
                          "بعثنا خبر للشخص متاعك.", "ابقى معايا على الخط."]  # the FULL severe answer, in order
    assert p.turns[0]["route"]["route"] == "deliberate"


def test_fast_voice_accept_then_protection_and_delivery_lines():
    fake = FakeClient([[tool("accept_mission", {"mission_id": "m1"}, "a")], [text("مبروك عليك.")]])
    spoken, _, _ = _drive(make(fake, replies={"accept_mission": {"ok": True}}), "ey nekhouha")
    assert spoken == ["مبروك عليك.", line_text("protection_reminder"), line_text("delivery_instructions")]


def test_speculative_context_ignored_and_barge_in_cancels():
    spoken, out, _ = _drive(make(FakeClient([[text("باهي.")]])), "labes", speculation=True)
    assert spoken == [] and out == []
    fake = FakeClient([], think_delay_s=2.0)
    spoken, out, p = _drive(make(fake), "kifech nsajjel fil CNSS?", interrupt_after=0.2)
    assert spoken == [line_text("thinking_short")] and isinstance(out[-1], InterruptionFrame) and p.turns == []


def test_last_user_text():
    assert last_user_text([{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]) == "a"
    assert last_user_text([{"role": "user", "content": [{"type": "text", "text": "x"}]}]) == "x"
