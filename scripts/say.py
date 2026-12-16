"""Hear any text with Rafiq's voice, with or without the pronunciation dictionary (Part E3).

    .venv-voice/Scripts/python scripts/say.py "فما ميسيون في باب سويقة"            # with rafiq/prompts/pronunciation.yaml
    .venv-voice/Scripts/python scripts/say.py "فما ميسيون في باب سويقة" --raw      # exactly as written (compare)
    .venv-voice/Scripts/python scripts/say.py "..." --voice ar-TN-ReemNeural --no-play

Writes/plays a 24 kHz WAV from the audio cache (edge-tts live the first time: needs internet). Prints the text
actually sent to the voice and the WAV path. edge-tts is unofficial: prototype only (decision #37).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
sys.path.insert(0, str(ROOT / "scripts"))
import voice_lines as vl  # noqa: E402
from envload import load_env  # noqa: E402
from play_line import play_wav  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    load_env()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text")
    ap.add_argument("--raw", action="store_true", help="skip the pronunciation dictionary")
    ap.add_argument("--voice", default=None, help="default RAFIQ_VOICE_AR (ar-TN-HediNeural)")
    ap.add_argument("--no-play", action="store_true")
    a = ap.parse_args(argv)
    voice = a.voice or vl.voice_for("darija")
    print(f"voice {voice} | {'RAW (no dictionary)' if a.raw else 'with dictionary'}")
    print(f"sent to TTS: {vl.tts_text(a.text, voice, a.raw)}")
    try:
        _, _, source = asyncio.run(vl.tts_audio(a.text, voice, raw=a.raw, timeout_s=30))
    except vl.TTSUnavailable as e:
        print(f"ERROR: TTS unavailable: {e}", file=sys.stderr)
        return 1
    path = vl.cache_path(a.text, voice, raw=a.raw)
    print(f"{source}: {path}")
    if not a.no_play:
        play_wav(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
