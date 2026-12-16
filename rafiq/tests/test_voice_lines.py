"""Fixed lines + audio fallback order (recording > cache > edge live > holding + text). No network: fake synth.

The Pipecat parts (EdgeTTSService, bot.py helpers) are skipped when pipecat is not installed (.venv);
run them with:  .venv-voice/Scripts/python -m pytest rafiq/tests/test_voice_lines.py -q
"""
from __future__ import annotations

import array
import asyncio
import math
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rafiq"))
sys.path.insert(0, str(ROOT / "scripts"))
import voice_lines as vl  # noqa: E402


def tone(seconds=0.2, sr=vl.SAMPLE_RATE, freq=440) -> bytes:
    return array.array("h", (int(8000 * math.sin(2 * math.pi * freq * i / sr)) for i in range(int(sr * seconds)))
                       ).tobytes()


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    for name in ("RECORDED_DIR", "CACHE_DIR", "RAW_DIR"):
        d = tmp_path / name.lower()
        d.mkdir()
        monkeypatch.setattr(vl, name, d)
    monkeypatch.setenv("RAFIQ_VOICE_AR", "ar-TN-HediNeural")
    monkeypatch.setenv("RAFIQ_TTS_RATE", "-5%")
    return tmp_path


class FakeSynth:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def __call__(self, text, voice, rate):
        self.calls.append((text, voice, rate))
        if self.fail:
            raise vl.TTSUnavailable("offline (fake)")
        return tone()


# ---------------------------------------------------------------- the yaml
def test_all_ids_have_darija_latin_english_and_review_flag():
    lines = vl.load_lines()
    assert set(vl.LINE_IDS) <= set(lines)
    for line_id in vl.LINE_IDS:
        line = lines[line_id]
        assert line["darija"] and line["latin"] and line["en"]
        assert any("؀" <= c <= "ۿ" for c in line["darija"]), f"{line_id}: darija must be Arabic script"
        assert line["review"] == "TO REVIEW BY NATIVE SPEAKER"


def test_fixed_sentences_are_never_retyped_in_code():
    texts = [str(v[f]).strip() for v in vl.load_lines().values() for f in ("darija", "latin", "fr") if v.get(f)]
    code = [p for d in ("rafiq", "scripts") for p in (ROOT / d).rglob("*.py") if "tests" not in p.parts]
    for p in code:
        src = p.read_text(encoding="utf-8")
        for t in texts:
            assert t not in src, f"{p.name} retypes a fixed line; use its id instead: {t[:40]}"


def test_line_text_language_and_voice(monkeypatch):
    monkeypatch.setenv("RAFIQ_VOICE_FR", "fr-FR-HenriNeural")
    assert vl.line_text("holding", "fr") != vl.line_text("holding", "darija")
    assert vl.line_text("holding", "en") == vl.line_text("holding", "darija")  # no en audio: Darija line
    assert vl.voice_for("fr") == "fr-FR-HenriNeural"


def test_cache_key_depends_on_text_voice_and_rate():
    a = vl.cache_path("x", "ar-TN-HediNeural", "-5%")
    assert a == vl.cache_path("x", "ar-TN-HediNeural", "-5%")
    assert a != vl.cache_path("y", "ar-TN-HediNeural", "-5%")
    assert a != vl.cache_path("x", "ar-TN-ReemNeural", "-5%")
    assert a != vl.cache_path("x", "ar-TN-HediNeural", "+0%")


# ---------------------------------------------------------------- fallback order
def test_live_then_cache_reuse(dirs):
    synth = FakeSynth()
    pcm, sr, src = asyncio.run(vl.tts_audio("جملة جديدة", "ar-TN-HediNeural", synth=synth))
    assert src == "edge_live" and sr == vl.SAMPLE_RATE and pcm
    pcm2, _, src2 = asyncio.run(vl.tts_audio("جملة جديدة", "ar-TN-HediNeural", synth=synth))
    assert src2 == "cache" and pcm2 == pcm and len(synth.calls) == 1


def test_recording_beats_cache_beats_live(dirs):
    synth = FakeSynth()
    assert asyncio.run(vl.line_audio("greeting", synth=synth))[2] == "edge_live"
    assert asyncio.run(vl.line_audio("greeting", synth=synth))[2] == "cache"
    vl.write_wav(vl.recording_path("greeting"), tone(0.5), 24000)
    assert asyncio.run(vl.line_audio("greeting", synth=synth))[2] == "recording"
    assert vl.line_audio_offline("greeting")[2] == "recording"
    assert len(synth.calls) == 1


def test_offline_and_failure_return_none(dirs):
    assert vl.line_audio_offline("closing") is None
    assert asyncio.run(vl.line_audio("closing", synth=FakeSynth(fail=True))) is None
    assert asyncio.run(vl.line_audio("closing", live=False)) is None
    with pytest.raises(vl.TTSUnavailable):
        asyncio.run(vl.tts_audio("abc", "ar-TN-HediNeural", synth=FakeSynth(fail=True)))


def test_timeout_is_unavailable(dirs):
    async def slow(*_):
        await asyncio.sleep(1)
        return tone()
    with pytest.raises(vl.TTSUnavailable):
        asyncio.run(vl.tts_audio("abc", "ar-TN-HediNeural", synth=slow, timeout_s=0.05))


def test_read_wav_downmixes_stereo_and_rejects_8bit(dirs):
    p = dirs / "s.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(array.array("h", [100, 300] * 10).tobytes())
    pcm, sr = vl.read_wav(p)
    assert sr == 16000 and array.array("h", pcm).tolist() == [200] * 10
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1), w.setsampwidth(1), w.setframerate(8000)
        w.writeframes(b"\x80" * 100)
    assert vl.read_wav(p) is None


def test_line_status_reports_recording_vs_tts(dirs):
    vl.write_wav(vl.recording_path("holding"), tone(), 24000)
    asyncio.run(vl.line_audio("closing", synth=FakeSynth()))
    rows = {r["id"]: r for r in vl.line_status("darija")}
    assert rows["holding"]["recording"] and not rows["closing"]["recording"] and rows["closing"]["cached"]
    assert not rows["greeting"]["recording"] and not rows["greeting"]["cached"]


# ---------------------------------------------------------------- convert_recordings (PyAV path)
def test_convert_recording_to_24k_mono(dirs):
    pytest.importorskip("av")
    import convert_recordings as cr
    src = vl.RAW_DIR / "safety_reminder.wav"  # 16 kHz stereo source, like a phone export
    with wave.open(str(src), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(array.array("h", [1000, -1000] * 16000).tobytes())
    assert cr.line_id_of(src) == ("safety_reminder", "darija")
    assert cr.line_id_of(Path("greeting.fr.m4a")) == ("greeting", "fr")
    dst = vl.recording_path("safety_reminder")
    cr.convert_pyav(src, dst)
    with wave.open(str(dst), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
        assert abs(w.getnframes() / 24000 - 1.0) < 0.05


# ---------------------------------------------------------------- Pipecat service + bot helpers (.venv-voice)
async def _collect(gen):
    return [f async for f in gen]


def test_edge_service_live_cache_and_fallback(dirs):
    pytest.importorskip("pipecat")
    from pipecat.frames.frames import TTSAudioRawFrame
    from pipecat.processors.frameworks.rtvi.frames import RTVIServerMessageFrame
    import edge_tts_service as ets

    synth = FakeSynth()
    svc = ets.EdgeTTSService(settings=ets.EdgeTTSService.Settings(voice="ar-TN-HediNeural", rate="-5%"),
                             synth=synth)
    frames = asyncio.run(_collect(svc.run_tts("الثمن عشرين دينار", "ctx1")))
    audio = [f for f in frames if isinstance(f, TTSAudioRawFrame)]
    assert audio and audio[0].sample_rate == vl.SAMPLE_RATE and list(svc.sources) == ["edge_live"]
    asyncio.run(_collect(svc.run_tts("الثمن عشرين دينار", "ctx2")))
    assert list(svc.sources)[-1] == "cache" and len(synth.calls) == 1

    # offline: holding (recorded) + caption on screen, holding rate-limited
    vl.write_wav(vl.recording_path("holding"), tone(0.3), 24000)
    svc._synth = FakeSynth(fail=True)
    frames = asyncio.run(_collect(svc.run_tts("جملة ما تتقالش", "ctx3")))
    assert any(isinstance(f, RTVIServerMessageFrame) and f.data["text"] == "جملة ما تتقالش" for f in frames)
    assert any(isinstance(f, TTSAudioRawFrame) for f in frames)
    assert ets.CAPTIONS[-1]["text"] == "جملة ما تتقالش"
    frames = asyncio.run(_collect(svc.run_tts("جملة أخرى", "ctx4")))
    assert not any(isinstance(f, TTSAudioRawFrame) for f in frames)  # holding not repeated within 10 s
    svc.set_language("fr")
    assert svc._settings.voice == vl.voice_for("fr")


def test_bot_fixed_lines_by_id(dirs, monkeypatch):
    pytest.importorskip("pipecat")
    import bot
    from pipecat.frames.frames import OutputAudioRawFrame, TTSSpeakFrame

    assert bot.opening_lines("heat_alert", "extreme") == ["greeting", "heat_extreme"]
    assert bot.opening_lines("heat_alert", "dangerous") == ["greeting", "heat_dangerous"]
    assert bot.opening_lines("morning_offer", None) == ["greeting", "ask_work"]
    f = bot.say_line("closing")
    assert isinstance(f, TTSSpeakFrame) and f.text == vl.line_text("closing")  # nothing on disk -> live TTS
    vl.write_wav(vl.recording_path("closing"), tone(), 24000)
    assert isinstance(bot.say_line("closing"), OutputAudioRawFrame)
    monkeypatch.setenv("TTS_PROVIDER", "edge")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    assert bot.missing_keys() == []
    monkeypatch.setenv("TTS_PROVIDER", "azure")
    assert bot.missing_keys() == ["AZURE_SPEECH_KEY"]
    monkeypatch.setenv("TTS_PROVIDER", "edge")
    assert type(bot.make_tts("darija")).__name__ == "EdgeTTSService"
