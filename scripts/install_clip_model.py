"""Install the local CLIP second opinion for /vision/classify (cardboard / paper / unsure photos).

    .venv/Scripts/python scripts/install_clip_model.py           # downloads the image encoder (~89 MB, no key)
    .venv/Scripts/python scripts/install_clip_model.py --embed   # also rebuilds clip_text_embeds.json from prompts.json
                                                                 # (needs `pip install tokenizers`, downloads the text encoder)

Model: openai/clip-vit-base-patch32, ONNX export by Xenova on Hugging Face (int8 quantized image encoder).
Runtime needs only onnxruntime + numpy + pillow (same as Chaima's model): the text side is precomputed in
backend/vision_model/clip/clip_text_embeds.json (in git). The .onnx files are git-ignored.
Without the model, /vision/classify still works (YOLO only; second_opinion.status = "unavailable").
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (VISION_CLIP_DIR / VISION_CLIP_TIMEOUT_S), whatever the current directory
DEST = ROOT / "backend" / "vision_model" / "clip"
REPO = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/"
VISION = "onnx/vision_model_quantized.onnx"
TEXT = "onnx/text_model_quantized.onnx"


def fetch(rel: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    print(f"downloading {rel} ...")
    req = urllib.request.Request(REPO + rel, headers={"User-Agent": "remedina-install/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest.with_suffix(".part"), "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    dest.with_suffix(".part").replace(dest)
    return dest


def build_embeddings() -> None:
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(fetch("tokenizer.json", DEST / "tokenizer.json")))
    if not hasattr(tok, "encode"):  # tokenizers >= 1.0: encode lives on the compiled tokenizer
        tok = tok.compile()
    sess = ort.InferenceSession(str(fetch(TEXT, DEST / "text_model.onnx")), providers=["CPUExecutionProvider"])
    spec = json.loads((DEST / "prompts.json").read_text(encoding="utf-8"))["classes"]
    out = {}
    for name, c in spec.items():
        vecs = []
        for p in c["prompts"]:
            ids = np.array([tok.encode(p).ids], dtype=np.int64)
            v = sess.run(None, {"input_ids": ids})[0][0]
            vecs.append(v / np.linalg.norm(v))
        m = np.mean(vecs, axis=0)
        out[name] = [round(float(x), 6) for x in m / np.linalg.norm(m)]
    (DEST / "clip_text_embeds.json").write_text(json.dumps({"model": "openai/clip-vit-base-patch32 (Xenova ONNX, int8)",
                                                            "embeds": out}), encoding="utf-8")
    print(f"wrote {DEST / 'clip_text_embeds.json'} ({len(out)} classes)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embed", action="store_true", help="rebuild clip_text_embeds.json (needs tokenizers)")
    a = ap.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    fetch(VISION, DEST / "vision_model.onnx")
    if a.embed:
        build_embeddings()
    sys.path.insert(0, str(ROOT / "backend"))
    from app.services import vision_clip

    eng = vision_clip.ClipEngine(DEST)
    from PIL import Image

    img = Image.open(ROOT / "backend" / "app" / "seed" / "sample_delivery.jpg")
    eng.probs(img)
    t = time.perf_counter()
    probs = eng.probs(img)
    print(f"self-test on the sample delivery photo: {(time.perf_counter() - t) * 1000:.0f} ms, "
          f"top {sorted(probs.items(), key=lambda kv: -kv[1])[:2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
