"""Pre-generate every line of rafiq/prompts/fixed_lines.yaml with edge-tts into rafiq/audio/cache/ (needs internet
once; afterwards the fixed lines play offline). Prints which ids have a real recording and which only have TTS.

    .venv-voice/Scripts/python scripts/pregenerate_audio.py                  # Darija voice (RAFIQ_VOICE_AR) + French
    .venv-voice/Scripts/python scripts/pregenerate_audio.py --both-ar-voices # also cache the other ar-TN voice
    .venv-voice/Scripts/python scripts/pregenerate_audio.py --status         # no network: only print the table

Already cached lines are not generated again (cache key = hash of voice + rate + text, so editing a text in
fixed_lines.yaml regenerates only that line).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
import voice_lines as vl  # noqa: E402
from envload import load_env  # noqa: E402

AR_VOICES = ("ar-TN-HediNeural", "ar-TN-ReemNeural")


async def generate(jobs: list[tuple[str, str, str]]) -> tuple[int, int, int]:
    made = cached = failed = 0
    for line_id, language, voice in jobs:
        text = vl.line_text(line_id, language)
        try:
            _, _, source = await vl.tts_audio(text, voice, timeout_s=30)
        except vl.TTSUnavailable as e:
            print(f"  FAIL {line_id:20} {voice:22} {e}")
            failed += 1
            continue
        if source == "cache":
            cached += 1
        else:
            made += 1
            print(f"  new  {line_id:20} {voice:22} -> {vl.cache_path(text, voice).name}")
    return made, cached, failed


def print_status(languages: list[str]) -> None:
    for language in languages:
        voice = vl.voice_for(language)
        print(f"\n{language} (voice {voice}, rate {vl.tts_rate()})")
        print(f"  {'id':20} {'plays':10} recording  tts-cache")
        for row in vl.line_status(language):
            plays = "RECORDING" if row["recording"] else ("tts" if row["cached"] else "MISSING")
            print(f"  {row['id']:20} {plays:10} {'yes' if row['recording'] else '-':10} "
                  f"{'yes' if row['cached'] else '-'}")
    rec = [r["id"] for r in vl.line_status("darija") if r["recording"]]
    tts_only = [r["id"] for r in vl.line_status("darija") if not r["recording"]]
    print(f"\nDarija real recordings ({len(rec)}): {', '.join(rec) or 'none'}")
    print(f"Darija TTS only ({len(tts_only)}): {', '.join(tts_only) or 'none'}")
    if tts_only:
        print(f"-> record them (see 'latin' in fixed_lines.yaml), drop in {vl.RAW_DIR.relative_to(ROOT)}, "
              "run scripts/convert_recordings.py")


def main() -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="print the table only (no network)")
    ap.add_argument("--both-ar-voices", action="store_true", help="also cache the other ar-TN voice")
    ap.add_argument("--no-fr", action="store_true", help="skip the French versions")
    a = ap.parse_args()
    languages = ["darija"] + ([] if a.no_fr else ["fr"])
    if not a.status:
        jobs = []
        for line_id in vl.load_lines():
            ar_voices = AR_VOICES if a.both_ar_voices else (vl.voice_for("darija"),)
            jobs += [(line_id, "darija", v) for v in dict.fromkeys(ar_voices)]
            if not a.no_fr:
                jobs.append((line_id, "fr", vl.voice_for("fr")))
        print(f"edge-tts -> {vl.CACHE_DIR.relative_to(ROOT)} ({len(jobs)} line/voice pairs, rate {vl.tts_rate()})")
        made, cached, failed = asyncio.run(generate(jobs))
        print(f"generated {made}, already cached {cached}, failed {failed}")
        if failed:
            print("edge-tts needs internet (unofficial service). Recordings and cached lines still work offline.")
    print_status(languages)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
