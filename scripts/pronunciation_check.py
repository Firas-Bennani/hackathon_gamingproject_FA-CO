"""One WAV per pronunciation-dictionary entry, BEFORE (as written) and AFTER (respelled), to listen and fix entries
quickly (Part E3). Each entry is said inside a short carrier sentence so the word sounds natural.

    .venv-voice/Scripts/python scripts/pronunciation_check.py                    # all entries
    .venv-voice/Scripts/python scripts/pronunciation_check.py --only ميسيون       # entries containing this text
    .venv-voice/Scripts/python scripts/pronunciation_check.py --voice ar-TN-ReemNeural

Output: rafiq/audio/pron_check/NN_<word>_before.wav / _after.wav + index.md (word, respelling, files).
Listen in order (Windows: open the folder, select all, play), then edit rafiq/prompts/pronunciation.yaml:
keep the entry if "after" is better, change "say", or delete the entry if "before" was already right.
Needs internet the first time (edge-tts); results go through the normal cache.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
import pronunciation  # noqa: E402
import voice_lines as vl  # noqa: E402
from envload import load_env  # noqa: E402

OUT = vl.AUDIO_DIR / "pron_check"
CARRIER = "قلت {w} مرة أخرى."   # "I said {w} once more." (TO REVIEW)


def safe_name(word: str) -> str:
    return re.sub(r"[^\w؀-ۿ-]+", "_", word).strip("_")[:40]


async def run(voice: str, only: str | None) -> list[dict]:
    rows = []
    for i, (word, say) in enumerate(pronunciation.entries(), 1):
        if only and only not in word:
            continue
        sentence = CARRIER.format(w=word)
        row = {"n": i, "word": word, "say": say, "files": {}, "error": None}
        for label, raw in (("before", True), ("after", False)):
            try:
                await vl.tts_audio(sentence, voice, raw=raw, timeout_s=30)
                dst = OUT / f"{i:02d}_{safe_name(word)}_{label}.wav"
                shutil.copyfile(vl.cache_path(sentence, voice, raw=raw), dst)
                row["files"][label] = dst.name
            except vl.TTSUnavailable as e:
                row["error"] = str(e)
        rows.append(row)
        print(f"{i:02d} {word} -> {say}: {row['files'] or row['error']}", flush=True)
    return rows


def main(argv: list[str] | None = None) -> int:
    load_env()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--only", default=None)
    a = ap.parse_args(argv)
    voice = a.voice or vl.voice_for("darija")
    OUT.mkdir(parents=True, exist_ok=True)
    rows = asyncio.run(run(voice, a.only))
    md = [f"# Pronunciation check ({voice}, dictionary {pronunciation.dict_hash()})\n",
          "TO REVIEW BY NATIVE SPEAKER. Carrier sentence: " + CARRIER + "\n",
          "| # | word | respelling | before | after |", "|---|---|---|---|---|"]
    md += [f"| {r['n']} | {r['word']} | {r['say']} | {r['files'].get('before', r['error'])} | "
           f"{r['files'].get('after', '')} |" for r in rows]
    (OUT / "index.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    failed = [r for r in rows if r["error"]]
    print(f"\n{len(rows) - len(failed)}/{len(rows)} entries -> {OUT}  (index.md lists them)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
