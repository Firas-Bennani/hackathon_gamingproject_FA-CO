"""Install Chaima's YOLO11s model for /vision/classify, /vision/detect and the collaborator end of mission.

    .venv/Scripts/pip install onnxruntime numpy pillow
    .venv/Scripts/python scripts/install_vision_model.py            # from git: origin/main:models/reloop_yolo11s.onnx
    .venv/Scripts/python scripts/install_vision_model.py --file path/to/reloop_yolo11s.onnx

model.onnx (36 MB) is git-ignored: backend/vision_model/ keeps predict.py, labels.json, preprocess.json in git.
Without the model the backend still works: vision status 'model_missing', decisions by weight only.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "backend" / "vision_model" / "model.onnx"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="a local copy of reloop_yolo11s.onnx")
    ap.add_argument("--ref", default="origin/main", help="git ref of the team repo that holds models/reloop_yolo11s.onnx")
    a = ap.parse_args()
    if a.file:
        shutil.copyfile(a.file, DEST)
    else:
        r = subprocess.run(["git", "show", f"{a.ref}:models/reloop_yolo11s.onnx"], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            print(f"ERROR: {r.stderr.decode(errors='replace').strip()}\n  run `git fetch origin` first, or use --file",
                  file=sys.stderr)
            return 1
        DEST.write_bytes(r.stdout)
    print(f"installed {DEST} ({DEST.stat().st_size / 1e6:.1f} MB)")
    try:
        sys.path.insert(0, str(DEST.parent))
        from PIL import Image
        from predict import predict

        dets = predict(Image.open(ROOT / "backend" / "app" / "seed" / "sample_delivery.jpg"))
        print(f"self-test on the sample delivery photo: {len(dets)} detection(s): "
              f"{[(d['label'], d['confidence']) for d in dets]}")
    except Exception as e:  # noqa: BLE001
        print(f"WARNING self-test failed ({type(e).__name__}: {e}); install onnxruntime numpy pillow")
    return 0


if __name__ == "__main__":
    sys.exit(main())
