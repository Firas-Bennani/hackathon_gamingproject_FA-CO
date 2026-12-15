"""Rafiq fixed lines + audio cache (no Pipecat import: used by bot.py, text_cli.py, scripts and tests).

Fixed sentences live ONLY in rafiq/prompts/fixed_lines.yaml; code refers to them by id.

Audio for a fixed line (decision #38), first match wins:
    1. rafiq/audio/recorded/<id>.wav        real recording by a Tunisian teammate (French: <id>.fr.wav)
    2. rafiq/audio/cache/<voice>-<hash>.wav  edge-tts output, hash of (voice, rate, text); pre-generated
    3. edge-tts live (needs internet), written to the cache for next time
    4. caller plays the "holding" line (1 or 2) and shows the text on screen

Live answers from the LLM go through 2 -> 3 too (EdgeTTSService), so any sentence said once is reused offline.
Audio is stored as 24 kHz, 16-bit, mono WAV (edge-tts native rate).

edge-tts is an UNOFFICIAL client of Microsoft Edge's read-aloud service: prototype only (decision #37).
Needs `edge-tts` and `av` (PyAV, comes with pipecat-ai[webrtc]) -> run the scripts with .venv-voice.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import os
import shutil
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from typing import Awaitable, Callable

import yaml

HERE = Path(__file__).resolve().parent
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(HERE))
import pronunciation  # noqa: E402  (Part E3: respellings applied right before TTS)
LINES_PATH = HERE / "prompts" / "fixed_lines.yaml"
AUDIO_DIR = HERE / "audio"
RECORDED_DIR = AUDIO_DIR / "recorded"
RAW_DIR = AUDIO_DIR / "recorded_raw"
CACHE_DIR = AUDIO_DIR / "cache"
SAMPLE_RATE = 24000
LINE_IDS = ("greeting", "ask_work", "safety_reminder", "heat_dangerous", "heat_extreme", "unwell_first_aid",
            "unwell_severe_190", "holding", "closing", "dtmf_language_menu",
            "thinking_short", "thinking_health", "not_sure_callback", "protection_reminder",
            "delivery_instructions", "after_decline", "thinking_still", "mission_paused_no_penalty",
            "no_penalty_stop", "cooperative_will_call")
REQUIRED_FIELDS = ("darija", "latin", "en")

# PCM synthesizer: (text, voice, rate) -> 16-bit mono PCM at SAMPLE_RATE. Injectable for tests.
Synth = Callable[[str, str, str], Awaitable[bytes]]


class TTSUnavailable(RuntimeError):
    """edge-tts failed (no internet, service refused, decoder missing...)."""


# ---------------------------------------------------------------- lines
@lru_cache(maxsize=4)
def load_lines(path: str | None = None) -> dict[str, dict]:
    data = yaml.safe_load(Path(path or LINES_PATH).read_text(encoding="utf-8")) or {}
    missing = [i for i in LINE_IDS if i not in data]
    if missing:
        raise ValueError(f"fixed_lines.yaml is missing ids: {missing}")
    for line_id, line in data.items():
        bad = [f for f in REQUIRED_FIELDS if not (isinstance(line, dict) and str(line.get(f, "")).strip())]
        if bad:
            raise ValueError(f"fixed_lines.yaml: '{line_id}' has no {bad}")
    return data


def line_language(language: str | None) -> str:
    return "fr" if (language or "").lower() in ("fr", "fra", "french", "français", "francais") else "darija"


def line_text(line_id: str, language: str | None = "darija") -> str:
    """The text of a fixed line ('darija' unless the worker chose French and a 'fr' version exists)."""
    line = load_lines()[line_id]
    if line_language(language) == "fr" and line.get("fr"):
        return str(line["fr"]).strip()
    return str(line["darija"]).strip()


def voice_for(language: str | None) -> str:
    if line_language(language) == "fr":
        return os.environ.get("RAFIQ_VOICE_FR") or "fr-FR-HenriNeural"
    return os.environ.get("RAFIQ_VOICE_AR") or "ar-TN-HediNeural"


def tts_rate() -> str:
    """edge-tts rate; spec §11.7 asks for ~0.95 speed -> '-5%'."""
    return os.environ.get("RAFIQ_TTS_RATE") or "-5%"


# ---------------------------------------------------------------- files
def recording_path(line_id: str, language: str | None = "darija") -> Path:
    suffix = ".fr.wav" if line_language(language) == "fr" else ".wav"
    return RECORDED_DIR / f"{line_id}{suffix}"


def tts_text(text: str, voice: str, raw: bool = False) -> str:
    """What the voice really reads: the pronunciation dictionary is applied for Arabic voices (Part E3)."""
    return pronunciation.speakable(text.strip(), voice, raw=raw)


def cache_path(text: str, voice: str, rate: str | None = None, raw: bool = False) -> Path:
    """Key = voice + rate + pronunciation-dictionary hash + the text sent to the voice, so a dictionary change means
    a new file (re-synthesised) and --raw audio never collides with the dictionary version."""
    pron = "raw" if raw or not pronunciation.is_arabic_voice(voice) else pronunciation.dict_hash()
    key = f"{voice}|{rate or tts_rate()}|{pron}|{tts_text(text, voice, raw)}"
    h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{voice}-{h}.wav"


def line_id_for_text(text: str, language: str | None = "darija") -> str | None:
    """Fixed line whose text is exactly `text` (so a TTS service can play its real recording)."""
    t = (text or "").strip()
    for line_id in load_lines():
        if line_text(line_id, language) == t:
            return line_id
    return None


def write_wav(path: Path, pcm: bytes, sample_rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    os.replace(tmp, path)


def read_wav(path: Path) -> tuple[bytes, int] | None:
    """16-bit PCM WAV -> (mono pcm, sample_rate). Stereo is down-mixed. None if missing/unsupported."""
    try:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() != 2:
                return None
            pcm, sr, ch = w.readframes(w.getnframes()), w.getframerate(), w.getnchannels()
    except (FileNotFoundError, wave.Error, EOFError):
        return None
    if ch == 2:
        import array
        a = array.array("h", pcm)
        pcm = array.array("h", ((a[i] + a[i + 1]) // 2 for i in range(0, len(a) - 1, 2))).tobytes()
    elif ch != 1:
        return None
    return (pcm, sr) if pcm else None


# ---------------------------------------------------------------- edge-tts
async def edge_mp3(text: str, voice: str, rate: str) -> bytes:
    try:
        import edge_tts
    except ImportError as e:  # pragma: no cover - depends on venv
        raise TTSUnavailable("edge-tts not installed (pip install edge-tts, or use .venv-voice)") from e
    buf = bytearray()
    try:
        async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                buf.extend(chunk["data"])
    except Exception as e:  # noqa: BLE001 - network / service errors of an unofficial API
        raise TTSUnavailable(f"edge-tts failed: {type(e).__name__}: {e}") from e
    if not buf:
        raise TTSUnavailable("edge-tts returned no audio")
    return bytes(buf)


def decode_to_pcm(data: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Any compressed audio (edge-tts MP3) -> 16-bit mono PCM. PyAV first, ffmpeg CLI otherwise."""
    try:
        import av
    except ImportError:
        av = None
    if av is not None:
        out = bytearray()
        with av.open(io.BytesIO(data)) as container:
            resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
            for frame in container.decode(audio=0):
                for f in resampler.resample(frame):
                    out.extend(f.to_ndarray().tobytes())
            for f in resampler.resample(None):
                out.extend(f.to_ndarray().tobytes())
        return bytes(out)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise TTSUnavailable("no audio decoder: install PyAV (pip install av) or ffmpeg")
    p = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1",
                        "-ar", str(sample_rate), "pipe:1"], input=data, capture_output=True, check=False)
    if p.returncode != 0:
        raise TTSUnavailable(f"ffmpeg decode failed: {p.stderr.decode(errors='replace')[:200]}")
    return p.stdout


async def edge_synthesize(text: str, voice: str, rate: str) -> bytes:
    mp3 = await edge_mp3(text, voice, rate)
    return await asyncio.to_thread(decode_to_pcm, mp3)


async def tts_audio(text: str, voice: str, rate: str | None = None, *, live: bool = True,
                    synth: Synth | None = None, timeout_s: float | None = None,
                    raw: bool = False) -> tuple[bytes, int, str]:
    """Cache first, then edge-tts live (written to the cache). Returns (pcm, sample_rate, source).
    The pronunciation dictionary is applied to Arabic voices unless raw=True.

    Raises TTSUnavailable when the text is not cached and live synthesis is off or fails.
    """
    rate = rate or tts_rate()
    path = cache_path(text, voice, rate, raw=raw)
    text = tts_text(text, voice, raw)
    cached = read_wav(path)
    if cached:
        return cached[0], cached[1], "cache"
    if not live:
        raise TTSUnavailable("not in cache (live synthesis disabled)")
    try:
        pcm = await asyncio.wait_for((synth or edge_synthesize)(text, voice, rate), timeout_s)
    except asyncio.TimeoutError as e:
        raise TTSUnavailable(f"edge-tts timeout after {timeout_s}s") from e
    except TTSUnavailable:
        raise
    except Exception as e:  # noqa: BLE001
        raise TTSUnavailable(f"{type(e).__name__}: {e}") from e
    if not pcm:
        raise TTSUnavailable("empty audio")
    write_wav(path, pcm, SAMPLE_RATE)
    return pcm, SAMPLE_RATE, "edge_live"


def line_audio_offline(line_id: str, language: str | None = "darija") -> tuple[bytes, int, str] | None:
    """Steps 1-2 only (no network): recording, else cache. None if neither exists."""
    rec = read_wav(recording_path(line_id, language))
    if rec:
        return rec[0], rec[1], "recording"
    cached = read_wav(cache_path(line_text(line_id, language), voice_for(language)))
    return (cached[0], cached[1], "cache") if cached else None


async def line_audio(line_id: str, language: str | None = "darija", *, live: bool = True,
                     synth: Synth | None = None, timeout_s: float | None = 8.0) -> tuple[bytes, int, str] | None:
    """Steps 1-3. None means: play 'holding' (line_audio_offline) and show line_text() on screen."""
    found = line_audio_offline(line_id, language)
    if found or not live:
        return found
    try:
        return await tts_audio(line_text(line_id, language), voice_for(language), synth=synth, timeout_s=timeout_s)
    except TTSUnavailable:
        return None


def line_status(language: str | None = "darija") -> list[dict]:
    """Per id: has a real recording? has cached TTS? (used by pregenerate_audio.py)."""
    out = []
    for line_id in load_lines():
        out.append({"id": line_id, "recording": recording_path(line_id, language).exists(),
                    "cached": cache_path(line_text(line_id, language), voice_for(language)).exists(),
                    "text": line_text(line_id, language)})
    return out
