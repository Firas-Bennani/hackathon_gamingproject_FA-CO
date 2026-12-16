"""Rafiq live voice loop (spec §11.1) on Pipecat 1.18 — browser WebRTC, Silero VAD, Groq Whisper, Claude, edge-tts ar-TN.

Run (separate venv, Pipecat is heavy):
    python -m venv .venv-voice && .venv-voice/Scripts/pip install -r rafiq/requirements-voice.txt
    .venv-voice/Scripts/python rafiq/bot.py            # then open http://localhost:7860 and click Connect
    curl -X POST localhost:7860/calls/start -H "X-ReLoop-Key: change-me" -d '{"worker_id":"w-am-salah","reason":"morning_offer"}'

Class names were checked against the INSTALLED pipecat-ai 1.18.0 sources (.venv-voice/Lib/site-packages/pipecat):
  SmallWebRTCTransport, TransportParams, SileroVADAnalyzer/VADParams, GroqSTTService(.Settings),
  AnthropicLLMService(.Settings), AzureTTSService(.Settings), TTSService (custom EdgeTTSService), LLMContext,
  LLMContextAggregatorPair, RTVIServerMessageFrame,
  PipelineWorker/WorkerRunner (PipelineTask/PipelineRunner are deprecated in 1.18),
  LLMUserAggregatorParams(vad_analyzer, user_idle_timeout) + 'on_user_turn_idle', FunctionSchema/ToolsSchema,
  FunctionCallParams.result_callback, InputDTMFFrame.button, pipecat.runner.run.app/main.

TTS (decision #37/#38): TTS_PROVIDER=edge (default, no key, unofficial: prototype only) or azure (AZURE_SPEECH_KEY).
Fixed sentences are ids of rafiq/prompts/fixed_lines.yaml, never retyped here. Audio per fixed line:
  recording rafiq/audio/recorded/<id>.wav > cache rafiq/audio/cache/ > edge-tts live > "holding" + text on screen.

TODO(TEAM) before the first voice test:
  - .env: ANTHROPIC_API_KEY, GROQ_API_KEY (+ AZURE_SPEECH_KEY only if TTS_PROVIDER=azure). Without them the bot refuses
    to start and tells you to use rafiq/text_cli.py.
  - Recordings: drop <id>.m4a/.mp3/.ogg/.wav in rafiq/audio/recorded_raw/ -> scripts/convert_recordings.py;
    then scripts/pregenerate_audio.py (cache every fixed line, works offline afterwards).
  - Voice tests (spec §11.7): both ar-TN voices, street noise, cheap mic, barge-in, end-of-speech silence (VAD stop_secs).
  - Real telephony (SIP / DTMF tones from a phone) is post-hackathon; in the browser, DTMF is simulated with the keyboard
    hook in the prebuilt UI only if available — otherwise use text_cli.py as the no-voice fallback.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any

from loguru import logger

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from envload import load_env, missing_keys_message, preserve_env  # noqa: E402
from envload import missing_keys as _missing  # noqa: E402

load_env()  # repo-root .env (python-dotenv) before any service reads os.environ


def tts_provider() -> str:
    return (os.environ.get("TTS_PROVIDER") or "edge").strip().lower()


def missing_keys() -> list[str]:
    keys = ["ANTHROPIC_API_KEY", "GROQ_API_KEY"] + (["AZURE_SPEECH_KEY"] if tts_provider() == "azure" else [])
    return _missing(keys)


if __name__ == "__main__" and missing_keys():  # checked BEFORE importing Pipecat (its runner loads .env itself)
    print("ERROR: " + missing_keys_message(missing_keys(), f"Rafiq voice (TTS_PROVIDER={tts_provider()})") +
          "\n  Meanwhile use the text mode: .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah",
          file=sys.stderr)
    sys.exit(2)
from brain import RafiqConfig, ToolExecutor, preflight  # noqa: E402
import voice_lines as vl  # noqa: E402
import script_guard  # noqa: E402

from fastapi import Header, HTTPException  # noqa: E402  (installed with pipecat-ai[runner])
from pipecat.audio.vad.silero import SileroVADAnalyzer  # noqa: E402
from pipecat.audio.vad.vad_analyzer import VADParams  # noqa: E402
from pipecat.frames.frames import (EndFrame, Frame, InputDTMFFrame, LLMMessagesAppendFrame,  # noqa: E402
                                   OutputAudioRawFrame, TTSSpeakFrame)
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.worker import PipelineParams, PipelineWorker  # noqa: E402
from pipecat.workers.runner import WorkerRunner  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.aggregators.llm_response_universal import (LLMContextAggregatorPair,  # noqa: E402
                                                                   LLMUserAggregatorParams)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor  # noqa: E402
with preserve_env():  # pipecat.runner.run does load_dotenv(override=True) on import; keep envload's rules
    from pipecat.runner.run import app as runner_app  # noqa: E402
from pipecat.runner.types import RunnerArguments, SmallWebRTCRunnerArguments  # noqa: E402
from pipecat.services.groq.stt import GroqSTTService  # noqa: E402
from pipecat.transcriptions.language import Language  # noqa: E402
from pipecat.transports.base_transport import TransportParams  # noqa: E402
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport  # noqa: E402

DTMF_MEANING = {  # keypad fallback (spec §1.1 "every worker action also possible by DTMF")
    "1": "[DTMF 1] The worker pressed 1: yes / I want to work / I accept.",
    "2": "[DTMF 2] The worker pressed 2: no / I decline. No penalty.",
    "3": "[DTMF 3] The worker pressed 3: I don't feel well.",
    "0": "[DTMF 0] The worker pressed 0: please repeat.",
}
DTMF_LANGUAGE = {"1": "darija", "2": "fr", "3": "en"}  # spec §11.3 language menu (line dtmf_language_menu)
LANGUAGE_NAME = {"darija": "Tunisian Darija", "fr": "French", "en": "English"}
PENDING_CALLS: dict[str, dict[str, Any]] = {}  # filled by POST /calls/start, consumed by the next browser session


def say_line(line_id: str, language: str = "darija") -> Frame:
    """A fixed line by id: recording > cache (no network, instant), else TTS of its text (edge live > holding+text)."""
    found = vl.line_audio_offline(line_id, language)
    if found:
        pcm, sr, source = found
        logger.debug(f"line {line_id}: {source}")
        return OutputAudioRawFrame(audio=pcm, sample_rate=sr, num_channels=1)
    return TTSSpeakFrame(vl.line_text(line_id, language))


def opening_lines(reason: str, level: str | None) -> list[str]:
    """Fixed lines that open an outbound call (spec §11.3), before the LLM takes over."""
    if reason == "heat_alert":
        return ["greeting", "heat_extreme" if level == "extreme" else "heat_dangerous"]
    if reason in ("morning_offer", "mission_offer"):
        return ["greeting", "ask_work"]
    return ["greeting"]


def make_tts(language: str):
    voice = vl.voice_for(language)
    if tts_provider() == "azure":
        from pipecat.services.azure.tts import AzureTTSService
        return AzureTTSService(api_key=os.environ["AZURE_SPEECH_KEY"],
                               region=os.environ.get("AZURE_SPEECH_REGION", "westeurope"), voice=voice,
                               settings=AzureTTSService.Settings(rate="0.95"))  # spec §11.7: rate ~0.95
    from edge_tts_service import EdgeTTSService
    return EdgeTTSService(settings=EdgeTTSService.Settings(voice=voice, rate=vl.tts_rate()),
                          holding_language=language)


class DTMFToLLM(FrameProcessor):
    """Turns keypad presses into short user messages for the LLM (fallback when speech fails).

    After the dtmf_language_menu line was played (menu == "language"), 1/2/3 choose the language and switch the
    TTS voice; otherwise 1/2/3/0 mean yes / no / unwell / repeat.
    """

    def __init__(self, on_language=None, **kwargs):
        super().__init__(**kwargs)
        self.menu = "work"
        self.on_language = on_language

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputDTMFFrame):
            key = frame.button.value
            if self.menu == "language" and key in DTMF_LANGUAGE:
                self.menu = "work"
                lang = DTMF_LANGUAGE[key]
                if self.on_language:
                    self.on_language(lang)
                text = f"[DTMF {key}] The worker chose {LANGUAGE_NAME[lang]}. Answer in {LANGUAGE_NAME[lang]} from now on."
            else:
                text = DTMF_MEANING.get(key)
            if text:
                await self.push_frame(LLMMessagesAppendFrame(messages=[{"role": "user", "content": text}],
                                                             run_llm=True))
            return
        await self.push_frame(frame, direction)


async def run_call(transport: SmallWebRTCTransport, worker_id: str | None, reason: str, language: str,
                   handle_sigint: bool = False, level: str | None = None, mission_id: str | None = None) -> None:
    """One voice call. The brain is the SAME RafiqBrain as text mode (voice_brain.BrainProcessor): router, deliberate
    path with thinking lines + fact check, severe safety rules, fixed lines after tools, nearby missions, memory,
    and the outbound confirmation call (reason=delivery_confirmed, mission_id) or payment check (reason=payment_check)."""
    from brain import RafiqBrain
    from voice_brain import BrainProcessor

    cfg = RafiqConfig()
    task_ref: dict[str, PipelineWorker] = {}
    lang = {"language": language}

    def say(line_id: str) -> Frame:
        return say_line(line_id, lang["language"])

    async def on_holding(_: str):
        if "task" in task_ref:
            await task_ref["task"].queue_frame(say("holding"))

    executor = ToolExecutor(cfg, on_holding=on_holding)
    await executor.start()  # n8n health once: auto -> direct backend for the whole call if n8n is down
    logger.info(f"tools via {executor.describe()}")
    brain = RafiqBrain(executor=executor, cfg=cfg, worker_id=worker_id, language=language, reason=reason,
                       mission_id=mission_id)
    brain_proc = BrainProcessor(brain)

    stt = GroqSTTService(api_key=os.environ["GROQ_API_KEY"], settings=GroqSTTService.Settings(
        model=os.environ.get("GROQ_STT_MODEL", "whisper-large-v3"),
        language=Language.FR if language == "fr" else Language.AR,
        prompt=(HERE / "prompts" / "stt_hint.txt").read_text(encoding="utf-8").strip()))
    tts = make_tts(language)

    context = LLMContext(messages=[])
    aggregators = LLMContextAggregatorPair(context, user_params=LLMUserAggregatorParams(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.5)),  # ~500 ms end of speech (spec §11.1)
        user_idle_timeout=8.0))                                          # silence 8 s (spec §11.3)

    idle = {"count": 0}

    @aggregators.user().event_handler("on_user_turn_idle")
    async def on_idle(_aggregator):
        idle["count"] += 1
        if idle["count"] == 1:  # spec §11.3: silence 8 s -> offer the DTMF menu
            dtmf.menu = "language"
            await task_ref["task"].queue_frame(say("dtmf_language_menu"))
        else:  # silence 8 s twice -> close politely
            await executor.execute("end_call", {"summary": "no answer (silence twice)", "outcome": "other",
                                                "call_reason": reason}, worker_id=worker_id)
            brain._summary_saved = True
            await task_ref["task"].queue_frames([say("closing"), EndFrame()])

    def on_language(new_language: str):
        lang["language"] = new_language
        brain.language = new_language
        brain.check_script = script_guard.is_darija(new_language)
        if hasattr(tts, "set_language"):
            tts.set_language(new_language)
        logger.info(f"DTMF language -> {new_language}")

    dtmf = DTMFToLLM(on_language=on_language)
    pipeline = Pipeline([transport.input(), dtmf, stt, aggregators.user(), brain_proc, tts, transport.output(),
                         aggregators.assistant()])
    task = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=True))
    task_ref["task"] = task
    started = time.time()

    @transport.event_handler("on_client_connected")
    async def on_connected(_transport, _client):
        if reason in ("delivery_confirmed", "payment_check"):
            # greeting + money sentences built from backend numbers (confirmation.py), then "how are you?" or, for
            # payment_check (decision #67), "did you receive X dinars in cash?" (yes/no by voice or keypad 1/2)
            await brain.opening(on_text=brain_proc.speak, on_line=brain_proc.speak_line)
            return
        # Fixed opening lines by id (recording > cache > edge live), then the brain continues.
        lines = opening_lines(reason, level)
        await task.queue_frames([say(i) for i in lines])
        await brain.prepare()  # call memory (last 3 summaries)
        brain.note_opening(" ".join(vl.line_text(i, lang["language"]) for i in lines))  # greeting asked "labes?"

    @transport.event_handler("on_client_disconnected")
    async def on_disconnected(_transport, _client):
        await brain.close()  # Darija + English summary for the next call, if end_call was not called
        logger.info(f"call ended after {time.time() - started:.0f}s; routes={brain.routes}; "
                    f"tool calls={executor.calls}; incidents={executor.incidents}; events={brain.events}")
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
    mission_id = body.get("mission_id") or pending.get("mission_id")
    language = body.get("language") or pending.get("language") or "darija"
    level = body.get("level") or pending.get("level")
    transport = SmallWebRTCTransport(webrtc_connection=runner_args.webrtc_connection,
                                     params=TransportParams(audio_in_enabled=True, audio_out_enabled=True))
    await run_call(transport, worker_id, reason, language, handle_sigint=runner_args.handle_sigint, level=level,
                   mission_id=mission_id)


@runner_app.post("/calls/start")
async def calls_start(payload: dict, x_reloop_key: str | None = Header(default=None)):
    """Outbound call request from n8n / the backend: {worker_id, reason, level?, mission_id?}.
    reason=delivery_confirmed + mission_id = the confirmation call after a verified delivery (Part D5).
    reason=payment_check + mission_id = after a collaborator declared the cash payment (decision #67).

    Demo: there is no phone line, so the call is queued and the next browser connection at http://localhost:7860
    plays it (as that worker, with that reason). Real telephony (SIP) is post-hackathon.
    """
    secret = os.environ.get("N8N_SHARED_SECRET", "")
    if secret and x_reloop_key != secret:
        raise HTTPException(status_code=401, detail="bad X-ReLoop-Key")
    if not payload.get("worker_id"):
        raise HTTPException(status_code=400, detail="worker_id required")
    PENDING_CALLS["next"] = {"worker_id": payload["worker_id"], "reason": payload.get("reason", "outbound"),
                             "language": payload.get("language", "darija"), "level": payload.get("level"),
                             "mission_id": payload.get("mission_id"),
                             "queued_at": time.time()}
    return {"ok": True, "queued": PENDING_CALLS["next"], "join_url": "http://localhost:7860/"}


@runner_app.get("/calls/pending")
async def calls_pending():
    return {"pending": PENDING_CALLS.get("next")}


@runner_app.get("/calls/captions")
async def calls_captions():
    """Sentences Rafiq could not say aloud (TTS down): show them on screen during the demo."""
    from edge_tts_service import CAPTIONS
    return {"captions": list(CAPTIONS)}


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows consoles (cp1252) crash on Pipecat's banner
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    # Startup check (once): tool route (n8n health) + is there a mission for the demo worker?
    _demo_worker = os.environ.get("RAFIQ_DEMO_WORKER", "w-am-salah")
    _pre = asyncio.run(preflight(ToolExecutor(RafiqConfig()), _demo_worker))
    print(f"Rafiq voice | demo worker={_demo_worker} | tools via {_pre['route']}")
    for _h in _pre["hints"]:
        print(f"HINT: {_h}")
    from pipecat.runner.run import main  # already imported above (env preserved): no second .env load

    main()
