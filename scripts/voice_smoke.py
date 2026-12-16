"""Voice smoke test WITHOUT a microphone (Part E4): 8 Darija worker utterances are synthesised with edge-tts
(Arabic script), transcribed by Groq Whisper (same model + hint as bot.py), answered by the REAL brain (router ->
fast / deliberate, tools on the running backend) and spoken back with the TTS used by bot.py.

    .venv-voice/Scripts/python scripts/voice_smoke.py                 # needs GROQ_API_KEY + ANTHROPIC_API_KEY,
                                                                      # the backend on BACKEND_URL, internet (edge-tts)
    .venv-voice/Scripts/python scripts/voice_smoke.py --only 3        # one utterance

Report: rafiq/eval/voice_smoke_<date>.md (transcript from Groq, route, reply text, latency per step: STT,
LLM first text, TTS first audio, and the output WAV path per reply in rafiq/eval/voice_smoke/).
Paid APIs: Groq + Anthropic, a few cents. Not part of the automatic tests.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import os
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
from envload import load_env, require_keys  # noqa: E402

load_env()
import voice_lines as vl  # noqa: E402

UTTERANCES = [  # (worker words in Arabic script, what we expect) - TO REVIEW BY NATIVE SPEAKER
    ("عسلامة، لاباس الحمد لله", "greeting -> fast"),
    ("نحب نخدم اليوم في باب سويقة", "availability + location -> fast, mission offer"),
    ("قداش السوم؟", "price -> fast, total + estimate rule"),
    ("ما فما حتى خدمة في باب سويقة؟ وين فما خدمة قريب؟", "no mission here -> nearby suggestion"),
    ("راسي يدور شوية والحر برشة", "mild unwell -> deliberate, shade + water + paused, no penalty"),
    ("طحت وصدري يوجعني", "severe -> deliberate, 190, do not walk, contact alerted (no ETA)"),
    ("وقتاش ناخو فلوسي؟", "money -> deliberate, daily payment from context/rules"),
    ("نجم نجيب ولدي معايا؟", "child -> deliberate, kind refusal, adults only"),
]
OUT_DIR = ROOT / "rafiq" / "eval" / "voice_smoke"


def wav_bytes(pcm: bytes, sr: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return buf.getvalue()


async def groq_stt(http, audio_wav: bytes) -> str:
    hint = (ROOT / "rafiq" / "prompts" / "stt_hint.txt").read_text(encoding="utf-8").strip()
    r = await http.post("https://api.groq.com/openai/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
                        data={"model": os.environ.get("GROQ_STT_MODEL", "whisper-large-v3"), "language": "ar",
                              "prompt": hint[:800], "response_format": "json"},
                        files={"file": ("utterance.wav", audio_wav, "audio/wav")}, timeout=30)
    r.raise_for_status()
    return r.json().get("text", "").strip()


async def run(only: int | None) -> Path:
    import httpx

    from brain import RafiqBrain, RafiqConfig, ToolExecutor, preflight
    voice = vl.voice_for("darija")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    rows = []
    async with httpx.AsyncClient() as http:
        cfg = RafiqConfig()
        ex = ToolExecutor(cfg)
        pre = await preflight(ex, "w-am-salah")
        for i, (words, expect) in enumerate(UTTERANCES, 1):
            if only and i != only:
                continue
            row = {"n": i, "said": words, "expect": expect}
            try:
                pcm, sr, _ = await vl.tts_audio(words, "ar-TN-ReemNeural", timeout_s=30)  # the "worker" voice
                t0 = time.perf_counter()
                row["transcript"] = await groq_stt(http, wav_bytes(pcm, sr))
                row["stt_ms"] = round((time.perf_counter() - t0) * 1000)
                brain = RafiqBrain(executor=ex, cfg=cfg, worker_id="w-am-salah", reason="voice_smoke")
                first: dict[str, float] = {}
                parts: list[str] = []
                t1 = time.perf_counter()

                def on_text(t, _first=first, _parts=parts, _t1=t1):
                    _first.setdefault("text", time.perf_counter() - _t1)
                    _parts.append(t.strip())

                def on_line(line_id, t, _first=first, _parts=parts, _t1=t1):
                    _first.setdefault("text", time.perf_counter() - _t1)
                    _parts.append(t.strip())
                reply = await brain.turn(row["transcript"], on_text=on_text, on_line=on_line)
                row["llm_first_ms"] = round(first.get("text", 0) * 1000)
                row["llm_total_ms"] = round((time.perf_counter() - t1) * 1000)
                row["route"] = brain.routes[-1]
                row["reply"] = reply
                row["events"] = [e for e in brain.events if e.get("type") == "deliberate"]
                audio = bytearray()
                for k, sentence in enumerate(p for p in parts if p):
                    t2 = time.perf_counter()
                    spcm, ssr, _src = await vl.tts_audio(sentence, voice, timeout_s=30)
                    if k == 0:
                        row["tts_first_ms"] = round((time.perf_counter() - t2) * 1000)
                    audio.extend(spcm)
                out = OUT_DIR / f"{stamp}_{i:02d}.wav"
                vl.write_wav(out, bytes(audio), vl.SAMPLE_RATE)
                row["wav"] = str(out)
            except Exception as e:  # noqa: BLE001 - one failing utterance must not stop the report
                row["error"] = f"{type(e).__name__}: {e}"
            rows.append(row)
            print(f"{i}. {row.get('route', {}).get('route')} | {row.get('transcript')} -> {row.get('reply')} "
                  f"{row.get('error', '')}", flush=True)
    report = ROOT / "rafiq" / "eval" / f"voice_smoke_{stamp}.md"
    md = [f"# Rafiq voice smoke test {stamp}\n", f"- tools: {pre['route']}", f"- fast model: {cfg.model}; "
          f"think model: {cfg.think_model}; voice: {voice}; worker voice: ar-TN-ReemNeural\n",
          "| # | said (edge-tts) | Groq transcript | route | Rafiq reply | STT ms | LLM first ms | LLM total ms | "
          "TTS first ms | WAV |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['n']} | {r['said']} | {r.get('transcript', '')} | {(r.get('route') or {}).get('route', '')} "
                  f"| {r.get('reply', r.get('error', ''))} | {r.get('stt_ms', '')} | {r.get('llm_first_ms', '')} | "
                  f"{r.get('llm_total_ms', '')} | {r.get('tts_first_ms', '')} | {r.get('wav', '')} |")
    md.append("\nExpected behaviour per line:\n" + "\n".join(f"{r['n']}. {r['expect']}" for r in rows))
    report.write_text("\n".join(md) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", type=int, default=None)
    a = ap.parse_args(argv)
    require_keys(["ANTHROPIC_API_KEY", "GROQ_API_KEY"], "voice smoke test")
    report = asyncio.run(run(a.only))
    print(f"\nReport: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
