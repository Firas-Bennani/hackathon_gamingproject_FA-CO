"""Convert teammate recordings to Rafiq's format: 24 kHz, mono, 16-bit PCM WAV.

Drop any audio (m4a, mp3, ogg, opus, wav, aac, webm, flac) named after a fixed-line id in rafiq/audio/recorded_raw/,
e.g. greeting.m4a, safety_reminder.ogg (French versions: greeting.fr.m4a). Then:

    .venv-voice/Scripts/python scripts/convert_recordings.py            # converts new/changed files
    .venv-voice/Scripts/python scripts/convert_recordings.py --force    # converts everything again

Output: rafiq/audio/recorded/<id>.wav (always used instead of TTS for that id).
Decoder: ffmpeg if it is on PATH, otherwise PyAV (bundled with pipecat-ai[webrtc] in .venv-voice) — so installing
ffmpeg is optional. Optional --trim removes leading/trailing silence (ffmpeg only).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
import voice_lines as vl  # noqa: E402
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv)

EXTS = {".m4a", ".mp3", ".ogg", ".opus", ".wav", ".aac", ".webm", ".flac", ".mp4", ".3gp", ".amr"}


def line_id_of(path: Path) -> tuple[str, str]:
    """greeting.m4a -> ('greeting', 'darija'); greeting.fr.m4a -> ('greeting', 'fr')."""
    stem = path.stem
    if stem.lower().endswith(".fr"):
        return stem[:-3], "fr"
    return stem, "darija"


def convert_ffmpeg(ffmpeg: str, src: Path, dst: Path, trim: bool) -> None:
    filters = ["silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,"
               "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2,areverse"] if trim else []
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-vn", "-ac", "1",
           "-ar", str(vl.SAMPLE_RATE), "-sample_fmt", "s16"] + (["-af", filters[0]] if filters else []) + \
          ["-f", "wav", str(dst)]
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip()[:300])


def convert_pyav(src: Path, dst: Path) -> None:
    pcm = vl.decode_to_pcm(src.read_bytes(), vl.SAMPLE_RATE)
    if not pcm:
        raise RuntimeError("no audio decoded")
    vl.write_wav(dst, pcm, vl.SAMPLE_RATE)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="convert even if the WAV is newer than the source")
    ap.add_argument("--trim", action="store_true", help="trim leading/trailing silence (needs ffmpeg)")
    a = ap.parse_args()

    vl.RAW_DIR.mkdir(parents=True, exist_ok=True)
    vl.RECORDED_DIR.mkdir(parents=True, exist_ok=True)
    ids = set(vl.load_lines())
    ffmpeg = shutil.which("ffmpeg")
    print(f"decoder: {'ffmpeg (' + ffmpeg + ')' if ffmpeg else 'PyAV (ffmpeg not on PATH — fine, optional)'}")
    if a.trim and not ffmpeg:
        print("  --trim ignored: needs ffmpeg (winget install Gyan.FFmpeg)")

    sources = sorted(p for p in vl.RAW_DIR.iterdir() if p.is_file() and p.suffix.lower() in EXTS)
    if not sources:
        print(f"nothing to convert: put recordings named <id>.m4a/.mp3/.ogg/.wav in {vl.RAW_DIR}")
        print("ids: " + ", ".join(vl.load_lines()))
        return 0
    done = failed = skipped = 0
    for src in sources:
        line_id, lang = line_id_of(src)
        if line_id not in ids:
            print(f"  SKIP {src.name}: '{line_id}' is not an id of fixed_lines.yaml")
            skipped += 1
            continue
        dst = vl.recording_path(line_id, lang)
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime and not a.force:
            print(f"  up to date  {dst.name}")
            continue
        try:
            if ffmpeg:
                convert_ffmpeg(ffmpeg, src, dst, a.trim)
            else:
                convert_pyav(src, dst)
            pcm_sr = vl.read_wav(dst)
            secs = len(pcm_sr[0]) / 2 / pcm_sr[1] if pcm_sr else 0
            if not secs:
                raise RuntimeError("converted file is empty or unreadable")
            print(f"  OK   {src.name} -> {dst} ({secs:.1f} s)")
            done += 1
        except Exception as e:  # noqa: BLE001
            dst.unlink(missing_ok=True)  # never leave a broken WAV that would win over TTS
            print(f"  FAIL {src.name}: {e}")
            failed += 1
    print(f"converted {done}, failed {failed}, skipped {skipped}")
    return 1 if failed else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
