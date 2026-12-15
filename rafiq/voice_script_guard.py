"""Pipecat 1.18 processor placed between the LLM and the TTS (bot.py): Arabic-script check per sentence (decision #45).

LLM tokens (LLMTextFrame) are grouped into sentences. A clean Darija sentence passes on at once (no added latency);
a sentence with Latin words is rewritten once by the model; if it still has Latin words, the "holding" fixed line is
played instead and the incident is logged. French / English calls pass through unchanged.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from loguru import logger
from pipecat.frames.frames import Frame, InterruptionFrame, LLMFullResponseEndFrame, LLMTextFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

import script_guard as sg


class ScriptGuardProcessor(FrameProcessor):
    def __init__(self, rewriter: sg.Rewriter | None, language: Callable[[], str],
                 holding_frame: Callable[[], Frame], **kwargs):
        super().__init__(**kwargs)
        self._rewriter = rewriter
        self._language = language
        self._holding_frame = holding_frame
        self._buf = ""
        self.events: list[dict[str, Any]] = []

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InterruptionFrame):  # barge-in: drop what was not said yet
            self._buf = ""
            await self.push_frame(frame, direction)
            return
        if (direction == FrameDirection.DOWNSTREAM and isinstance(frame, LLMTextFrame)
                and sg.is_darija(self._language())):
            self._buf += frame.text
            done, self._buf = sg.split_sentences(self._buf)
            for sentence in done:
                await self._emit(sentence)
            return
        if isinstance(frame, LLMFullResponseEndFrame) and self._buf.strip():
            rest, self._buf = self._buf, ""
            await self._emit(rest)
        await self.push_frame(frame, direction)

    async def _emit(self, sentence: str) -> None:
        status, text, info = await sg.enforce_arabic_script(sentence, self._rewriter, self._language())
        if status != "ok":
            self.events.append({"status": status, **info})
        if status == "failed":
            logger.warning(f"Darija sentence still has Latin words {info.get('still_latin') or info.get('latin_words')}"
                           f" -> holding line. Sentence: {sentence!r}")
            await self.push_frame(self._holding_frame())
            return
        if status == "rewritten":
            lead = sentence[: len(sentence) - len(sentence.lstrip())]
            text = lead + text
            logger.info(f"Darija sentence rewritten in Arabic script: {sentence!r} -> {text!r}")
        await self.push_frame(LLMTextFrame(text))
