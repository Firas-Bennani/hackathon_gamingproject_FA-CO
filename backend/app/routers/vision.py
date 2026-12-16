"""Vision fallback (spec §8.6): POST /vision/classify, wraps Chaima's model. Used only if on-device fails.

Expected in VISION_MODEL_DIR (default backend/vision_model/):
  model.onnx, labels.json, preprocess.json, predict.py  (predict(image: PIL.Image) -> list[dict])
If predict.py is present it is used as the reference implementation; otherwise a generic YOLO-style
onnxruntime path is used with preprocess.json. Missing model -> 503 (game keeps on-device inference).
"""
from __future__ import annotations

import importlib.util
import io
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, UploadFile

from ..config import get_settings
from ..deps import bad

router = APIRouter(prefix="/vision", tags=["vision"])
log = logging.getLogger("reloop.vision")
MATERIALS = {"pet", "can", "cardboard", "glass", "organic"}
_cache: dict[str, Any] = {}


def dhash_hex(img) -> str:
    """64-bit difference hash (perceptual), used as image_phash for duplicate detection."""
    g = img.convert("L").resize((9, 8))
    px = list(g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return f"{bits:016x}"


def _load_model() -> dict[str, Any] | None:
    if "model" in _cache:
        return _cache["model"]
    d = Path(get_settings().vision_model_dir)
    model: dict[str, Any] | None = None
    if (d / "predict.py").exists():
        spec = importlib.util.spec_from_file_location("chaima_predict", d / "predict.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        model = {"kind": "predict_py", "predict": mod.predict}
    elif (d / "model.onnx").exists() and (d / "labels.json").exists():
        import onnxruntime as ort  # optional dependency

        labels = json.loads((d / "labels.json").read_text(encoding="utf-8"))
        pre = json.loads((d / "preprocess.json").read_text(encoding="utf-8")) if (d / "preprocess.json").exists() else {}
        model = {"kind": "onnx", "session": ort.InferenceSession(str(d / "model.onnx")), "labels": labels, "pre": pre}
    _cache["model"] = model
    return model


def _onnx_predict(model: dict[str, Any], img) -> list[dict[str, Any]]:
    """Generic YOLOv8-style path. TO VERIFY against Chaima's preprocessing spec."""
    import numpy as np

    pre = model["pre"]
    size = int(pre.get("input_size", 640))
    mean = np.array(pre.get("mean", [0, 0, 0]), dtype=np.float32)
    std = np.array(pre.get("std", [1, 1, 1]), dtype=np.float32)
    x = np.asarray(img.convert("RGB").resize((size, size)), dtype=np.float32) / float(pre.get("scale", 255.0))
    x = ((x - mean) / std).transpose(2, 0, 1)[None]
    sess = model["session"]
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    out = np.squeeze(out)
    if out.ndim == 1:  # classifier: one score per class
        idx = int(out.argmax())
        return [{"label": model["labels"][str(idx)] if isinstance(model["labels"], dict) else model["labels"][idx],
                 "confidence": float(out[idx])}]
    if out.shape[0] < out.shape[1]:  # YOLOv8 (4+nc, N) -> (N, 4+nc)
        out = out.T
    scores = out[:, 4:]
    best = np.unravel_index(scores.argmax(), scores.shape)
    idx, conf = int(best[1]), float(scores[best])
    labels = model["labels"]
    return [{"label": labels[str(idx)] if isinstance(labels, dict) else labels[idx], "confidence": conf}]


def predict(model: dict[str, Any], img) -> list[dict[str, Any]]:
    """Model predictions restricted to known materials (shared by /classify and count_items)."""
    preds = model["predict"](img) if model["kind"] == "predict_py" else _onnx_predict(model, img)
    return [p for p in preds if str(p.get("label")) in MATERIALS]


def count_items(img) -> dict[str, int] | None:
    """Items per material visible on a photo (delivery verification). None = vision unavailable (no model in
    VISION_MODEL_DIR, model failed to load or to run): the caller must then decide without the photo count."""
    try:
        model = _load_model()
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision model failed to load: {e}")
        return None
    if model is None:
        return None
    try:
        preds = predict(model, img)
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision predict failed: {e}")
        return None
    out: dict[str, int] = {}
    for p in preds:
        out[str(p["label"])] = out.get(str(p["label"]), 0) + 1
    return out


def detect_image(raw: bytes) -> dict[str, Any]:
    """Every detection with its box (collaborator end of mission). Never raises:
    {"status": "ok" | "model_missing" | "bad_image" | "error", "width", "height", "detections": [...]}"""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:  # noqa: BLE001
        return {"status": "bad_image", "detections": [], "width": None, "height": None}
    out = {"width": img.size[0], "height": img.size[1], "detections": []}
    try:
        model = _load_model()
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision model failed to load: {e}")
        model = None
    if model is None:
        return {**out, "status": "model_missing"}
    try:
        preds = predict(model, img)
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision predict failed: {e}")
        return {**out, "status": "error"}
    dets = [{"label": str(p["label"]), "confidence": round(float(p.get("confidence", 0)), 4), "box": p.get("box")}
            for p in preds]
    return {**out, "status": "ok", "detections": dets}


@router.post("/detect", summary="All detections with boxes (collaborator end of mission; additive)")
async def detect(image: UploadFile = File(...)):
    return detect_image(await image.read())


@router.post("/classify", summary="Server-side fallback classification (multipart image)")
async def classify(image: UploadFile = File(...)):
    try:
        from PIL import Image
    except ImportError:
        raise bad("vision_unavailable", 503, message="pillow not installed")
    raw = await image.read()
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        raise bad("bad_image", 400)
    phash = dhash_hex(img)
    try:
        model = _load_model()
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision model failed to load: {e}")
        model = None
    if model is None:
        raise bad("vision_model_missing", 503, image_phash=phash,
                  message="Chaima's model not installed in VISION_MODEL_DIR; use on-device inference")
    preds = predict(model, img)
    if not preds:
        return {"material": None, "confidence": 0.0, "image_phash": phash}
    top = max(preds, key=lambda p: p.get("confidence", 0))
    return {"material": top["label"], "confidence": round(float(top["confidence"]), 4), "image_phash": phash}
