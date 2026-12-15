"""Rafiq live voice loop (spec §11.1) on Pipecat 1.18 — browser WebRTC, Silero VAD, Groq Whisper, Claude, Azure ar-TN.

Run (separate venv, Pipecat is heavy):
    python -m venv .venv-voice && .venv-voice/Scripts/pip install "pipecat-ai[webrtc,silero,groq,anthropic,azure,runner]" httpx pyyaml
    .venv-voice/Scripts/python rafiq/bot.py            # then open http://localhost:7860 and click Connect
    curl -X POST localhost:7860/calls/start -H "X-ReLoop-Key: change-me" -d '{"worker_id":"w-am-salah","reason":"morning_offer"}'

Class names were checked against the INSTALLED pipecat-ai 1.18.0 sources (.venv-voice/Lib/site-packages/pipecat):
  SmallWebRTCTransport, TransportParams, SileroVADAnalyzer/VADParams, GroqSTTService(.Settings),
  AnthropicLLMService(.Settings), AzureTTSService(.Settings), LLMContext, LLMContextAggregatorPair,
  PipelineWorker/WorkerRunner (PipelineTask/PipelineRunner are deprecated in 1.18),
  LLMUserAggregatorParams(vad_analyzer, user_idle_timeout) + 'on_user_turn_idle', FunctionSchema/ToolsSchema,
  FunctionCallParams.result_callback, InputDTMFFrame.button, pipecat.runner.run.app/main.

TODO(TEAM) before the first voice test:
  - .env: ANTHROPIC_API_KEY, GROQ_API_KEY, AZURE_SPEECH_KEY (+ AZURE_SPEECH_REGION). Without them the bot refuses to start
    and tells you to use rafiq/text_cli.py.
  - rafiq/audio/recorded/*.wav: greeting.wav, safety.wav, heat_alert.wav, holding.wav, dtmf_menu.wav, goodbye.wav
    (16-bit PCM mono, recorded by a native speaker). Missing files fall back to TTS of the texts in RECORDED_TEXT.
  - Voice tests (spec §11.7): both ar-TN voices, street noise, cheap mic, barge-in, end-of-speech silence (VAD stop_secs).
  - Real telephony (SIP / DTMF tones from a phone) is post-hackathon; in the browser, DTMF is simulated with the keyboard
    hook in the prebuilt UI only if available — otherwise use text_cli.py as the no-voice fallback.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
import wave
from pathlib import Path
from typing import Any

from loguru import logger

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from brain import TOOLS, RafiqConfig, ToolExecutor, _load_dotenv, context_block, load_system_prompt  # noqa: E402

_load_dotenv()

from fastapi import Header, HTTPException  # noqa: E402  (installed with pipecat-ai[runner])
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema  # noqa: E402
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema  # noqa: E402
from pipecat.audio.vad.silero import SileroVADAnalyzer  # noqa: E402
from pipecat.audio.vad.vad_analyzer import VADParams  # noqa: E402
from pipecat.frames.frames import (EndFrame, Frame, InputDTMFFrame, LLMMessagesAppendFrame, LLMRunFrame,  # noqa: E402
                                   OutputAudioRawFrame, TTSSpeakFrame)
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.worker import PipelineParams, PipelineWorker  # noqa: E402
from pipecat.workers.runner import WorkerRunner  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.aggregators.llm_response_universal import (LLMContextAggregatorPair,  # noqa: E402
                                                                   LLMUserAggregatorParams)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor  # noqa: E402
from pipecat.runner.run import app as runner_app  # noqa: E402
from pipecat.runner.types import RunnerArguments, SmallWebRTCRunnerArguments  # noqa: E402
from pipecat.services.anthropic.llm import AnthropicLLMService  # noqa: E402
from pipecat.services.azure.tts import AzureTTSService  # noqa: E402
from pipecat.services.groq.stt import GroqSTTService  # noqa: E402
from pipecat.transcriptions.language import Language  # noqa: E402
from pipecat.transports.base_transport import TransportParams  # noqa: E402
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport  # noqa: E402

RECORDED = HERE / "audio" / "recorded"
# Text used when a recorded WAV is missing. TO REVIEW BY NATIVE SPEAKER.
RECORDED_TEXT = {
    "greeting": "صباح الخير، معاك رفيق من ريلوب. لاباس عليك؟",
    "holding": "لحظة برك، نثبت.",
    "safety": "ما تنساش الماء والقفازات، وإذا تحس روحك موش لاباس عيطلي.",
    "heat_alert": "رفيق معاك: السخانة برشة اليوم، الخدمة موقوفة. ارتاح في الظل واشرب الماء.",
    "dtmf_menu": "إذا تحب، انزل على واحد كان تحب تخدم، اثنين كان لا، ثلاثة كان موش لاباس.",
    "goodbye": "يعيشك، بالسلامة.",
}
DTMF_MEANING = {  # keypad fallback (spec §1.1 "every worker action also possible by DTMF")
    "1": "[DTMF 1] The worker pressed 1: yes / I want to work / I accept.",
    "2": "[DTMF 2] The worker pressed 2: no / I decline. No penalty.",
    "3": "[DTMF 3] The worker pressed 3: I don't feel well.",
    "0": "[DTMF 0] The worker pressed 0: please repeat.",
}
PENDING_CALLS: dict[str, dict[str, Any]] = {}  # filled by POST /calls/start, consumed by the next browser session


def missing_keys() -> list[str]:
    return [k for k in ("ANTHROPIC_API_KEY", "GROQ_API_KEY", "AZURE_SPEECH_KEY") if not os.environ.get(k)]


def load_wav(name: str) -> OutputAudioRawFrame | None:
    p = RECORDED / f"{name}.wav"
    if not p.exists():
        return None
    with wave.open(str(p), "rb") as w:
        if w.getsampwidth() != 2:
            logger.warning(f"{p.name}: expected 16-bit PCM, using TTS instead")
            return None
        return OutputAudioRawFrame(audio=w.readframes(w.getnframes()), sample_rate=w.getframerate(),
                                   num_channels=w.getnchannels())


def say_recorded(name: str) -> Frame:
    """Recorded Darija WAV if the TEAM provided it, else TTS of the fallback text."""
    return load_wav(name) or TTSSpeakFrame(RECORDED_TEXT[name])


def tools_schema() -> ToolsSchema:
    return ToolsSchema(standard_tools=[
        FunctionSchema(name=t["name"], description=t["description"], properties=t["input_schema"]["properties"],
                       required=t["input_schema"]["required"]) for t in TOOLS])


class DTMFToLLM(FrameProcessor):
    """Turns keypad presses into short user messages for the LLM (fallback when speech fails)."""

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputDTMFFrame):
            text = DTMF_MEANING.get(frame.button.value)
            if text:
                await self.push_frame(LLMMessagesAppendFrame(messages=[{"role": "user", "content": text}],
                                                             run_llm=True))
            return
        await self.push_frame(frame, direction)


async def run_call(transport: SmallWebRTCTransport, worker_id: str | None, reason: str, language: str,
                   handle_sigint: bool = False) -> None:
    cfg = RafiqConfig()
    task_ref: dict[str, PipelineWorker] = {}

    async def on_holding(_: str):
        if "task" in task_ref:
            await task_ref["task"].queue_frame(say_recorded("holding"))

    executor = ToolExecutor(cfg, on_holding=on_holding)
    system = load_system_prompt() + "\n\n" + context_block(worker_id, language, reason) + \
        "\n\nVOICE: you are on a live call. Reply in at most two short spoken sentences."

    stt = GroqSTTService(api_key=os.environ["GROQ_API_KEY"], settings=GroqSTTService.Settings(
        model=os.environ.get("GROQ_STT_MODEL", "whisper-large-v3"),
        language=Language.FR if language == "fr" else Language.AR,
        prompt=(HERE / "prompts" / "stt_hint.txt").read_text(encoding="utf-8").strip()))
    llm = AnthropicLLMService(api_key=os.environ["ANTHROPIC_API_KEY"], settings=AnthropicLLMService.Settings(
        model=cfg.model, system_instruction=system, max_tokens=cfg.max_tokens, enable_prompt_caching=True,
        effort=cfg.effort))
    voice = os.environ.get("RAFIQ_VOICE_FR", "fr-FR-HenriNeural") if language == "fr" else \
        os.environ.get("RAFIQ_VOICE_AR", "ar-TN-HediNeural")
    tts = AzureTTSService(api_key=os.environ["AZURE_SPEECH_KEY"],
                          region=os.environ.get("AZURE_SPEECH_REGION", "westeurope"), voice=voice,
                          settings=AzureTTSService.Settings(rate="0.95"))  # spec §11.7: rate ~0.95

    async def call_tool(params):  # FunctionCallParams
        result, route = await executor.execute(params.function_name, dict(params.arguments or {}), worker_id=worker_id)
        logger.info(f"tool {params.function_name} via {route}")
        await params.result_callback(result)
        if params.function_name == "accept_mission" and isinstance(result, dict) and result.get("ok"):
            await task_ref["task"].queue_frame(say_recorded("safety"))
        if params.function_name == "end_call":
            await task_ref["task"].queue_frames([say_recorded("goodbye"), EndFrame()])

    for t in TOOLS:
        llm.register_function(t["name"], call_tool)

    context = LLMContext(messages=[], tools=tools_schema())
    aggregators = LLMContextAggregatorPair(context, user_params=LLMUserAggregatorParams(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.5)),  # ~500 ms end of speech (spec §11.1)
        user_idle_timeout=8.0))                                          # silence 8 s (spec §11.3)

    idle = {"count": 0}

    @aggregators.user().event_handler("on_user_turn_idle")
    async def on_idle(_aggregator):
        idle["count"] += 1
        if idle["count"] == 1:
            await task_ref["task"].queue_frame(say_recorded("dtmf_menu"))
        else:  # silence 8 s twice -> close politely
            await executor.execute("end_call", {"summary": "no answer (silence twice)", "outcome": "other"},
                                   worker_id=worker_id)
            await task_ref["task"].queue_frames([say_recorded("goodbye"), EndFrame()])

    pipeline = Pipeline([transport.input(), DTMFToLLM(), stt, aggregators.user(), llm, tts, transport.output(),
                         aggregators.assistant()])
    task = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=True))
    task_ref["task"] = task
    started = time.time()

    @transport.event_handler("on_client_connected")
    async def on_connected(_transport, _client):
        greeting = load_wav("greeting")
        if greeting is not None:  # recorded greeting, then let the LLM continue from the wellbeing question
            await task.queue_frame(greeting)
            context.add_message({"role": "assistant", "content": RECORDED_TEXT["greeting"]})
        else:
            context.add_message({"role": "user", "content": "(The call has just connected. Greet the worker by "
                                                            "name if you know it and ask how they are.)"})
            await task.queue_frame(LLMRunFrame())

    @transport.event_handler("on_client_disconnected")
    async def on_disconnected(_transport, _client):
        logger.info(f"call ended after {time.time() - started:.0f}s; tool calls={executor.calls}; "
                    f"incidents={executor.incidents}")
        await task.cancel()

    await WorkerRunner(handle_sigint=handle_sigint).run(task)


async def bot(runner_args: RunnerArguments):
    """Entry point called by the Pipecat development runner for each browser connection."""
    if not isinstance(runner_args, SmallWebRTCRunnerArguments):
        raise RuntimeError("Only the browser WebRTC transport is wired for the hackathon (SIP is post-hackathon).")
    body = getattr(runner_args, "body", None) or {}
    pending = PENDING_CALLS.pop("next", None) or {}
    worker_id = body.get("worker_id") or pending.get("worker_id") or os.environ.get("RAFIQ_DEMO_WORKER", "w-am-salah")
    reason = body.get("reason") or pending.get("reason") or "inbound"
    language = body.get("language") or pending.get("language") or "darija"
    transport = SmallWebRTCTransport(webrtc_connection=runner_args.webrtc_connection,
                                     params=TransportParams(audio_in_enabled=True, audio_out_enabled=True))
    await run_call(transport, worker_id, reason, language, handle_sigint=runner_args.handle_sigint)


@runner_app.post("/calls/start")
async def calls_start(payload: dict, x_reloop_key: str | None = Header(default=None)):
    """Outbound call request from n8n (morning dispatch, heat guardian): {worker_id, reason, level?}.

    Demo: there is no phone line, so the call is queued and the next browser connection at http://localhost:7860
    plays it (as that worker, with that reason). Real telephony (SIP) is post-hackathon.
    """
    secret = os.environ.get("N8N_SHARED_SECRET", "")
    if secret and x_reloop_key != secret:
        raise HTTPException(status_code=401, detail="bad X-ReLoop-Key")
    if not payload.get("worker_id"):
        raise HTTPException(status_code=400, detail="worker_id required")
    PENDING_CALLS["next"] = {"worker_id": payload["worker_id"], "reason": payload.get("reason", "outbound"),
                             "language": payload.get("language", "darija"), "queued_at": time.time()}
    return {"ok": True, "queued": PENDING_CALLS["next"], "join_url": "http://localhost:7860/"}


@runner_app.get("/calls/pending")
async def calls_pending():
    return {"pending": PENDING_CALLS.get("next")}


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows consoles (cp1252) crash on Pipecat's banner
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    miss = missing_keys()
    if miss:
        print(f"Missing in .env: {', '.join(miss)}.\nVoice mode needs them (TEAM). Meanwhile use the text mode:\n"
              f"  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah")
        sys.exit(2)
    from pipecat.runner.run import main

    main()
