"""EdgeTTSService: custom Pipecat 1.18 TTS service on edge-tts (Pipecat ships no edge-tts service).

Selected in bot.py with TTS_PROVIDER=edge (default). Voices: RAFIQ_VOICE_AR (ar-TN-HediNeural / ar-TN-ReemNeural)
and RAFIQ_VOICE_FR. Every sentence goes cache -> edge-tts live (then cached), see voice_lines.py.
If edge-tts fails (no internet), it plays the "holding" line (recording or cache, at most once per
`holding_every_s`) and puts the sentence on screen: console banner, RTVI server message
{"type": "rafiq_caption"} and the `captions` list (served by bot.py at GET /calls/captions).

edge-tts is unofficial (Microsoft Edge read-aloud): prototype only, decision #37.
Built on the TTSService API of the installed pipecat-ai 1.18.0 (same pattern as services/piper/tts.py:
run_tts() + _stream_audio_frames_from_iterator(in_sample_rate=...)).
"""
from __future__ import annotations

import time
from collections import deque
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

from loguru import logger
from pipecat.frames.frames import Frame
from pipecat.processors.frameworks.rtvi.frames import RTVIServerMessageFrame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.utils.types import NOT_GIVEN, NotGiven

import voice_lines as vl

CAPTIONS: deque[dict[str, Any]] = deque(maxlen=50)  # text shown when audio is unavailable


async def _once(pcm: bytes):
    yield pcm


@dataclass
class EdgeTTSSettings(TTSSettings):
    """Settings for EdgeTTSService. rate: edge-tts rate string, e.g. '-5%' (spec §11.7 ~0.95)."""

    rate: str | None | NotGiven = field(default_factory=lambda: NOT_GIVEN)


class EdgeTTSService(TTSService):
    Settings = EdgeTTSSettings
    _settings: Settings

    def __init__(self, *, settings: Settings | None = None, live_timeout_s: float = 8.0,
                 holding_every_s: float = 10.0, holding_language: str = "darija", synth: vl.Synth | None = None,
                 **kwargs):
        default_settings = self.Settings(model=None, voice=vl.voice_for("darija"), language=None,
                                         rate=vl.tts_rate())
        if settings is not None:
            default_settings.apply_update(settings)
        super().__init__(push_start_frame=True, push_stop_frames=True, settings=default_settings, **kwargs)
        self._live_timeout_s = live_timeout_s
        self._holding_every_s = holding_every_s
        self._holding_language = holding_language
        self._synth = synth
        self._last_holding = 0.0
        self.sources: deque[str] = deque(maxlen=200)  # "cache" / "edge_live" / "fallback" per sentence (metrics)

    def can_generate_metrics(self) -> bool:
        return True

    def set_language(self, language: str) -> None:
        """Switch voice after the DTMF language menu (darija -> RAFIQ_VOICE_AR, fr -> RAFIQ_VOICE_FR)."""
        self._settings.voice = vl.voice_for(language)
        self._holding_language = vl.line_language(language)

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        text = (text or "").strip()
        if not text:
            return
        voice, rate = str(self._settings.voice), str(self._settings.rate or vl.tts_rate())
        try:
            await self.start_tts_usage_metrics(text)
            try:
                # A fixed line (thinking / protection / delivery lines are pushed as text to keep the order):
                # its real recording wins over TTS. Otherwise cache -> edge live, pronunciation dictionary applied.
                line_id = vl.line_id_for_text(text, self._holding_language)
                rec = vl.read_wav(vl.recording_path(line_id, self._holding_language)) if line_id else None
                if rec:
                    pcm, sr, source = rec[0], rec[1], "recording"
                else:
                    pcm, sr, source = await vl.tts_audio(text, voice, rate, synth=self._synth,
                                                         timeout_s=self._live_timeout_s)
            except vl.TTSUnavailable as e:
                self.sources.append("fallback")
                async for frame in self._fallback(text, context_id, str(e)):
                    yield frame
                return
            self.sources.append(source)
            async for frame in self._stream_audio_frames_from_iterator(_once(pcm), in_sample_rate=sr,
                                                                       context_id=context_id):
                await self.stop_ttfb_metrics()
                yield frame
        finally:
            await self.stop_ttfb_metrics()

    async def _fallback(self, text: str, context_id: str, why: str) -> AsyncGenerator[Frame, None]:
        """Step 4: recorded/cached 'holding' (rate-limited) + the sentence as text on screen."""
        logger.warning(f"TTS unavailable ({why}). RAFIQ SAYS (on screen): {text}")
        CAPTIONS.append({"t": time.time(), "text": text, "why": why})
        yield RTVIServerMessageFrame(data={"type": "rafiq_caption", "text": text})
        now = time.monotonic()
        if now - self._last_holding < self._holding_every_s:
            return
        holding = vl.line_audio_offline("holding", self._holding_language)
        if holding:
            self._last_holding = now
            async for frame in self._stream_audio_frames_from_iterator(_once(holding[0]), in_sample_rate=holding[1],
                                                                       context_id=context_id):
                yield frame
