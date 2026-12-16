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
import time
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


# ---------- /classify: sure / unsure (Workstream D) ----------

# Usual look-alikes, used to offer a 2nd button when only one material is a candidate (no CLIP, or CLIP agrees).
CONFUSION = {"cardboard": "organic", "organic": "cardboard", "pet": "glass", "glass": "pet", "can": "pet"}


def _vcfg() -> dict[str, Any]:
    from ..config import get_config

    c = get_config()
    v = dict(c.get("vision") or {})
    v.setdefault("sure_min_confidence", 0.50)
    v.setdefault("clip_confirm_min", 0.60)
    v.setdefault("clip_alone_sure_min", 0.80)
    v.setdefault("clip_candidate_min", 0.30)
    v.setdefault("total_budget_s", 2.8)
    v["low_classes"] = set((c.get("collab") or {}).get("vision_low_confidence", ["cardboard"]))
    return v


def decide(preds: list[dict[str, Any]], clip: dict[Any, float] | None, v: dict[str, Any]) -> dict[str, Any]:
    """Pure rule. preds = YOLO detections (backend materials), clip = CLIP probability per material (None = no
    second opinion). -> {status: sure|unsure|none, material, confidence, guesses[<=2], unsure_reasons, count_mode}.
    Unsure whenever the top is below sure_min, cardboard (or paper, counted as cardboard) is a candidate, or the
    two models disagree; CLIP can make a low YOLO score sure only by agreeing (never for cardboard)."""
    low = v["low_classes"]
    ym: dict[str, float] = {}
    for p in preds:
        m = str(p["label"])
        ym[m] = max(ym.get(m, 0.0), float(p.get("confidence", 0)))
    cm = {m: p for m, p in (clip or {}).items() if m in MATERIALS}
    reasons: list[str] = []
    top = max(ym, key=ym.get) if ym else None
    ctop = max(cm, key=cm.get) if cm else None
    if top is None:
        reasons.append("no_detection")
    elif ym[top] < v["sure_min_confidence"]:
        reasons.append("low_confidence")
    if any(m in low for m in ym) or any(cm.get(m, 0) >= v["clip_candidate_min"] for m in low):
        reasons.append("low_confidence_class")
    if top and ctop and ctop != top and cm[ctop] >= 0.5:
        reasons.append("models_disagree")
    # CLIP confirmation can lift ONLY the low-score / no-box reasons
    if reasons and set(reasons) <= {"low_confidence", "no_detection"} and ctop and ctop not in low:
        need = v["clip_confirm_min"] if top else v["clip_alone_sure_min"]
        if (top in (None, ctop)) and cm[ctop] >= need:
            reasons = []
            top = ctop
            ym.setdefault(ctop, 0.0)
    if top is None and sum(cm.values()) < 0.5:  # no box, and CLIP sees mostly "not waste" (or did not run)
        return {"status": "none", "material": None, "confidence": 0.0, "guesses": [], "unsure_reasons": reasons,
                "count_mode": "weight_only"}
    if not reasons:
        conf = max(ym.get(top, 0.0), cm.get(top, 0.0))
        src = "yolo+clip" if top in cm else "yolo"
        return {"status": "sure", "material": top, "confidence": round(conf, 4),
                "guesses": [{"material": top, "confidence": round(conf, 4), "source": src}], "unsure_reasons": [],
                "count_mode": "weight_only" if top in low else "items"}
    if cm:
        score = {m: 0.5 * ym.get(m, 0.0) + 0.5 * cm.get(m, 0.0) for m in set(ym) | set(cm)} if ym else dict(cm)
    else:
        score = dict(ym)
    ranked = sorted(score, key=lambda m: (-score[m], m))[:2]
    guesses = [{"material": m, "confidence": round(score[m], 4),
                "source": "yolo+clip" if (m in ym and m in cm) else ("yolo" if m in ym else "clip")} for m in ranked]
    if len(guesses) == 1:
        alt = CONFUSION.get(guesses[0]["material"], "cardboard")
        guesses.append({"material": alt, "confidence": 0.0, "source": "confusion"})
    return {"status": "unsure", "material": guesses[0]["material"], "confidence": guesses[0]["confidence"],
            "guesses": guesses, "unsure_reasons": reasons, "count_mode": "weight_only"}


def _crop_top(img, preds: list[dict[str, Any]]):
    """CLIP looks at YOLO's best box (+15 % margin) when there is one, else at the whole photo."""
    boxes = [p for p in preds if p.get("box")]
    if not boxes:
        return img
    x1, y1, x2, y2 = max(boxes, key=lambda p: p.get("confidence", 0))["box"]
    mx, my = 0.15 * (x2 - x1), 0.15 * (y2 - y1)
    W, H = img.size
    box = (max(0, int(x1 - mx)), max(0, int(y1 - my)), min(W, int(x2 + mx)), min(H, int(y2 + my)))
    return img.crop(box) if box[2] - box[0] >= 16 and box[3] - box[1] >= 16 else img


def classify_image(img, preds: list[dict[str, Any]], t0: float) -> dict[str, Any]:
    from ..services import vision_clip

    v = _vcfg()
    # CLIP always gives its opinion when it is on (~0.1-0.2 s): YOLO is confidently WRONG on out-of-domain photos
    # (crushed cardboard -> "can" 0.81, newspapers -> "glass" 0.71), so a sure YOLO score alone cannot rule out cardboard.
    r = vision_clip.second_opinion(_crop_top(img, preds), v["total_budget_s"] - (time.perf_counter() - t0))
    so = {"engine": "clip", "status": r["status"], "ms": r["ms"], "reason": r["reason"]}
    if r["probs"] is not None:
        so["probs"] = {str(k): round(p, 4) for k, p in r["probs"].items() if k in MATERIALS}
    out = decide(preds, r["probs"], v)
    top = max(preds, key=lambda p: p.get("confidence", 0)) if preds else None
    return {**out, "model_label": (top or {}).get("model_label"), "detections": len(preds), "second_opinion": so}


@router.get("/status", summary="Vision engines: YOLO installed? CLIP second opinion state (additive)")
def vision_status():
    from ..services import vision_clip

    try:
        yolo = "ok" if _load_model() else "model_missing"
    except Exception as e:  # noqa: BLE001
        yolo = f"error: {type(e).__name__}"
    return {"yolo": yolo, "clip": vision_clip.status()}


@router.post("/classify", summary="Server-side classification (multipart image): sure, or unsure with 2 guesses")
async def classify(image: UploadFile = File(...)):
    t0 = time.perf_counter()
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise bad("vision_unavailable", 503, message="pillow not installed")
    raw = await image.read()
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
        phash = dhash_hex(img)  # on the photo as sent (same hash as before: duplicate detection)
        img = ImageOps.exif_transpose(img)  # phone photos: honour the EXIF orientation
        img = img.convert("RGB")
        img.thumbnail((1280, 1280))  # a 12 MP phone photo: YOLO sees 640 px, CLIP 224 px anyway (time budget)
    except Exception:
        raise bad("bad_image", 400)
    try:
        model = _load_model()
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision model failed to load: {e}")
        model = None
    if model is None:
        raise bad("vision_model_missing", 503, image_phash=phash,
                  message="Chaima's model not installed in VISION_MODEL_DIR; use on-device inference")
    try:
        preds = predict(model, img)
    except Exception as e:  # noqa: BLE001
        log.warning(f"vision predict failed: {e}")
        preds = []
    out = classify_image(img, preds, t0)
    return {"material": out.pop("material"), "confidence": out.pop("confidence"), "image_phash": phash, **out,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000)}


def _warm_clip() -> None:
    """Load CLIP in the background at startup so the first photo is not slowed down (no-op if off/not installed)."""
    try:
        from ..services import vision_clip

        if vision_clip.switch() != "0" and (vision_clip.clip_dir() / "vision_model.onnx").exists():
            vision_clip.start(background=True)
    except Exception as e:  # noqa: BLE001
        log.warning(f"CLIP warm-up not started: {e}")


_warm_clip()
