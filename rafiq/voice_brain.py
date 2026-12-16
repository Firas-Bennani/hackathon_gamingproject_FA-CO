"""Pipecat 1.18 processor that runs RafiqBrain (Part E1-E2, decision #53): the SAME brain as text_cli.py in voice.

Placed where the LLM service was: transport.input -> DTMF -> STT -> user aggregator -> BrainProcessor -> TTS -> output.
- The user aggregator (Silero VAD, turn end, 8 s idle) emits an LLMContextFrame per worker turn; we take the last
  user message and run brain.turn() (router -> fast or deliberate path, tools, fact check, fixed lines).
- Every sentence is pushed as soon as it is checked, as a TTSSpeakFrame (spoken in order). Fixed lines (thinking
  lines, protection reminder, delivery instructions, after-decline question) are TTSSpeakFrames of their exact text,
  so EdgeTTSService plays the real recording when one exists (voice_lines.line_id_for_text).
- Deliberate path: the thinking holding line is pushed BEFORE the slow call starts, so the worker hears it at once.
- Barge-in (InterruptionFrame) cancels the running turn. Speculative contexts are ignored.
"""
from __future__ import annotations

import asyncio
from typing import Any

from loguru import logger
from pipecat.frames.frames import Frame, InterruptionFrame, LLMContextFrame, TTSSpeakFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


def last_user_text(messages: list[Any]) -> str:
    for m in reversed(messages or []):
        role = m.get("role") if isinstance(m, dict) else getattr(m, "role", None)
        if role != "user":
            continue
        content = m.get("content") if isinstance(m, dict) else getattr(m, "content", "")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            return " ".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()
    return ""


class BrainProcessor(FrameProcessor):
    def __init__(self, brain, **kwargs):
        super().__init__(**kwargs)
        self.brain = brain
        self._task: asyncio.Task | None = None
        self.turns: list[dict[str, Any]] = []

    async def speak(self, text: str) -> None:
        if text and text.strip():
            await self.push_frame(TTSSpeakFrame(text.strip()))

    async def speak_line(self, line_id: str, text: str) -> None:
        logger.info(f"fixed line {line_id}")
        await self.speak(text)

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            if getattr(frame, "speculation", False):
                return  # provisional context: never answer it
            text = last_user_text(frame.context.get_messages() if hasattr(frame.context, "get_messages")
                                  else frame.context.messages)
            if text:
                await self._cancel()
                self._task = asyncio.create_task(self._run(text))
            return
        if isinstance(frame, InterruptionFrame):
            await self._cancel()
        await self.push_frame(frame, direction)

    async def _cancel(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._task = None

    async def _run(self, text: str) -> None:
        try:
            said = await self.brain.turn(text, on_text=self.speak, on_line=self.speak_line)
            route = self.brain.routes[-1] if self.brain.routes else {}
            self.turns.append({"worker": text, "rafiq": said, "route": route})
            logger.info(f"turn route={route.get('route')} ({route.get('reason')}) -> {said!r}")
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - never leave the worker in silence
            logger.exception(f"brain turn failed: {e}")
            from voice_lines import line_text
            await self.speak(line_text("not_sure_callback", self.brain.language))
