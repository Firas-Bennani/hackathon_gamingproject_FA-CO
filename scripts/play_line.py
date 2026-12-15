"""Play one fixed line of Rafiq (recording if present, else cache, else edge-tts live into the cache).

    .venv-voice/Scripts/python scripts/play_line.py greeting
    .venv-voice/Scripts/python scripts/play_line.py heat_extreme --lang fr
    .venv-voice/Scripts/python scripts/play_line.py greeting --tts            # ignore the recording, hear the TTS
    .venv-voice/Scripts/python scripts/play_line.py greeting --voice ar-TN-ReemNeural
    .venv-voice/Scripts/python scripts/play_line.py --list
"""
from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
import voice_lines as vl  # noqa: E402
from envload import load_env  # noqa: E402


def play_wav(path: Path) -> None:
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME)
        return
    for player in (["afplay"], ["aplay", "-q"], ["paplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(player[0]):
            subprocess.run(player + [str(path)], check=False)
            return
    print(f"no audio player found; open {path}")


async def resolve(line_id: str, language: str, force_tts: bool, voice: str | None) -> tuple[Path, str]:
    rec = vl.recording_path(line_id, language)
    if not force_tts and vl.read_wav(rec):
        return rec, "recording"
    text = vl.line_text(line_id, language)
    voice = voice or vl.voice_for(language)
    _, _, source = await vl.tts_audio(text, voice, timeout_s=30)  # cache, else edge-tts live (written to cache)
    return vl.cache_path(text, voice), f"tts {source} ({voice})"


def main() -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("line_id", nargs="?")
    ap.add_argument("--lang", default="darija", choices=["darija", "fr"])
    ap.add_argument("--tts", action="store_true", help="play the TTS version even if a recording exists")
    ap.add_argument("--voice", help="edge-tts voice (default RAFIQ_VOICE_AR / RAFIQ_VOICE_FR)")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    lines = vl.load_lines()
    if a.list or not a.line_id:
        for line_id, line in lines.items():
            print(f"{line_id:20} {line['en']}")
        return 0
    if a.line_id not in lines:
        print(f"unknown id '{a.line_id}'. ids: {', '.join(lines)}")
        return 2
    line = lines[a.line_id]
    print(f"{a.line_id}\n  darija: {line['darija']}\n  latin : {line['latin']}\n  en    : {line['en']}")
    try:
        path, source = asyncio.run(resolve(a.line_id, a.lang, a.tts, a.voice))
    except vl.TTSUnavailable as e:
        print(f"  no audio: not recorded, not cached, and edge-tts failed ({e}).")
        return 1
    print(f"  playing {source}: {path.relative_to(ROOT)}")
    play_wav(path)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
