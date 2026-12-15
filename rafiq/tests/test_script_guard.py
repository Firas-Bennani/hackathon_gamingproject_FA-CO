"""Arabic-script check before TTS (decision #45): detection, one rewrite, holding fallback, FR/EN untouched,
brain integration (text mode) and the streaming sentence splitter used by the voice guard. No network."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import script_guard as sg  # noqa: E402
from brain import RafiqBrain, RafiqConfig, ToolExecutor  # noqa: E402
from tests.fake_llm import FakeClient, text  # noqa: E402
from voice_lines import line_text  # noqa: E402

MIXED = "Mazelt ma fama hata mission mtaa Bab Souika. ارتاح شوية."


def run(c):
    return asyncio.run(c)


# ---------------------------------------------------------------- detection
def test_latin_words_detected_brand_allowed():
    assert sg.latin_words(MIXED) == ["Mazelt", "ma", "fama", "hata", "mission", "mtaa", "Bab", "Souika"]
    assert sg.latin_words("معاك رفيق من ReMedina، لاباس؟") == []
    assert sg.latin_words("REMEDINA remedina") == [] and sg.latin_words("ReLoop") == ["ReLoop"]  # old name: no
    assert sg.latin_words("فما ميسيون في bab-souika") == ["bab-souika"]
    assert sg.latin_words("كوبيراتيف coopérative") == ["coopérative"]
    assert sg.latin_words("أربعطاش دار، 14 دار") == []  # digits are not Latin words


def test_french_and_english_are_not_checked():
    assert sg.needs_rewrite(MIXED, "darija") and not sg.needs_rewrite(MIXED, "fr")
    assert not sg.needs_rewrite("You have one mission in Bab Souika.", "en")
    status, out, _ = run(sg.enforce_arabic_script("Vous avez une mission.", None, "fr"))
    assert status == "ok" and out == "Vous avez une mission."


# ---------------------------------------------------------------- rewrite
def test_clean_reply_is_not_rewritten():
    calls = []

    async def rw(t):
        calls.append(t)
        return t
    status, out, info = run(sg.enforce_arabic_script("ما فما حتى ميسيون توا.", rw))
    assert status == "ok" and calls == [] and info == {}


def test_mixed_reply_rewritten_once():
    calls = []

    async def rw(t):
        calls.append(t)
        return "مازلت ما فما حتى ميسيون متاع باب سويقة. ارتاح شوية."
    status, out, info = run(sg.enforce_arabic_script(MIXED, rw))
    assert status == "rewritten" and calls == [MIXED] and not sg.latin_words(out)
    assert info["latin_words"][0] == "Mazelt"


@pytest.mark.parametrize("rewrite", ["still Latin mission", "", "boom"])
def test_rewrite_failure_is_reported(rewrite):
    async def rw(t):
        if rewrite == "boom":
            raise TimeoutError("api down")
        return rewrite
    status, _, info = run(sg.enforce_arabic_script(MIXED, rw))
    assert status == "failed"
    assert info.get("error") == "TimeoutError" if rewrite == "boom" else "error" not in info


def test_anthropic_rewriter_request_shape():
    fake = FakeClient([])
    out = run(sg.anthropic_rewriter(fake, "claude-haiku-5-5")(MIXED))
    req = fake.rewrite_requests[0]
    assert req["model"] == "claude-haiku-5-5" and req["system"] == sg.REWRITE_SYSTEM
    assert req["messages"] == [{"role": "user", "content": MIXED}] and req["output_config"] == {"effort": "low"}
    assert not sg.latin_words(out)


# ---------------------------------------------------------------- brain (text mode)
def brain(client, language="darija"):
    ex = ToolExecutor(RafiqConfig(model="fake", n8n_base_url="", tools_via="direct"))
    return RafiqBrain(client=client, executor=ex, cfg=RafiqConfig(model="fake"), worker_id="w-am-salah",
                      language=language)


def test_brain_rewrites_mixed_reply_before_output_and_fixes_history():
    fake = FakeClient([[text(MIXED)], [text("باهي")]])
    b, out = brain(fake), []
    said = run(b.turn("chnowa fama?", out.append))
    # emitted sentence by sentence, each one already fixed (nothing Latin ever reaches on_text / the TTS)
    assert "".join(out).strip() == said and all(not sg.latin_words(o) for o in out) and "باب سويقة" in said
    assert len(fake.rewrite_requests) == 1 and b.events[0]["status"] == "rewritten"
    assert b.messages[-1] == {"role": "assistant", "content": [{"type": "text", "text": said}]}
    assert b.routes[0]["route"] == "scripted"


def test_brain_uses_holding_line_when_rewrite_still_latin():
    fake = FakeClient([[text(MIXED)]], rewrite_reply="toujours en latin")
    b, out = brain(fake), []
    said = run(b.turn("chnowa fama?", out.append))
    # the Latin sentence is replaced by the holding line; the clean Arabic sentence is still said
    assert said.startswith(line_text("holding")) and not sg.latin_words(said) and "".join(out).strip() == said
    assert b.events[0]["status"] == "failed" and b.events[0]["still_latin"]


def test_brain_clean_darija_untouched_and_french_not_checked():
    fake = FakeClient([[text("لاباس، الحمد لله.")]])
    b = brain(fake)
    assert run(b.turn("labes?")) == "لاباس، الحمد لله." and fake.rewrite_requests == [] and b.events == []
    fake = FakeClient([[text("Bonjour, vous avez une mission à Bab Souika.")]])
    b = brain(fake, language="fr")
    assert b.check_script is False
    assert run(b.turn("bonjour")).startswith("Bonjour") and fake.rewrite_requests == []


# ---------------------------------------------------------------- voice guard helper
def test_split_sentences_streaming():
    done, rest = sg.split_sentences("فما ميسيون. تحب تاخذها؟ باه")
    assert done == ["فما ميسيون.", " تحب تاخذها؟"] and rest == " باه"
    assert sg.split_sentences("بلا نقطة") == ([], "بلا نقطة")


# ---------------------------------------------------------------- voice (Pipecat processor, .venv-voice)
def _guard_run(texts, rewrite_reply, language="darija"):
    pytest.importorskip("pipecat")
    from pipecat.frames.frames import InterruptionFrame, LLMFullResponseEndFrame, LLMTextFrame, TTSSpeakFrame
    from pipecat.processors.frame_processor import FrameDirection
    from voice_script_guard import ScriptGuardProcessor

    calls = []

    async def rw(t):
        calls.append(t)
        return rewrite_reply
    p = ScriptGuardProcessor(rw, lambda: language, lambda: TTSSpeakFrame(line_text("holding")))
    out = []

    async def push(f, d=FrameDirection.DOWNSTREAM):
        out.append(f)
    p.push_frame = push

    async def go():
        for t in texts:
            frame = InterruptionFrame() if t is None else LLMTextFrame(t)
            await p.process_frame(frame, FrameDirection.DOWNSTREAM)
        await p.process_frame(LLMFullResponseEndFrame(), FrameDirection.DOWNSTREAM)
    asyncio.run(go())
    return [(type(f).__name__, getattr(f, "text", "")) for f in out], calls, p.events


def test_voice_guard_clean_sentence_passes_and_mixed_is_rewritten():
    frames, calls, events = _guard_run(["لاباس. ", "فما ", "mission ", "في bab-souika. ", "تحب؟"],
                                       "فما ميسيون في باب سويقة.")
    assert frames == [("LLMTextFrame", "لاباس."), ("LLMTextFrame", " فما ميسيون في باب سويقة."),
                      ("LLMTextFrame", " تحب؟"), ("LLMFullResponseEndFrame", "")]
    assert calls == [" فما mission في bab-souika."] and events[0]["status"] == "rewritten"


def test_voice_guard_holding_when_rewrite_fails():
    frames, _, events = _guard_run(["Mazelt ma fama mission. "], "still latin")
    assert frames[0] == ("TTSSpeakFrame", line_text("holding")) and events[0]["status"] == "failed"


def test_voice_guard_french_untouched_and_interruption_clears_buffer():
    frames, calls, _ = _guard_run(["Vous avez ", "une mission."], "x", language="fr")
    assert [t for _, t in frames[:2]] == ["Vous avez ", "une mission."] and calls == []
    frames, calls, _ = _guard_run(["فما mission", None, "باهي."], "x")
    assert calls == [] and ("LLMTextFrame", "باهي.") in frames  # the interrupted half sentence is dropped
