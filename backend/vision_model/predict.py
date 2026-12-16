"""Chaima's YOLO11s waste detector (remote repo, branch main: models/reloop_yolo11s.onnx + infer_demo.detect_onnx).

Same pre/post-processing as her infer_demo.py, rewritten with numpy + Pillow (no OpenCV in the backend):
letterbox to 640 (pad 114, centred), RGB, /255, NCHW -> YOLO output (4+nc, N) -> conf >= 0.30 -> NMS IoU 0.45
(class-agnostic, like cv2.dnn.NMSBoxes) -> boxes back in original pixels.

predict(image: PIL.Image) -> [{"label", "confidence", "box": [x1, y1, x2, y2], "model_label"}]
Labels are mapped to the backend materials: pet_plastic -> pet (labels.json). model.onnx is NOT in git (36 MB):
scripts/install_vision_model.py copies it from the remote's main branch.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_PRE = json.loads((HERE / "preprocess.json").read_text(encoding="utf-8"))
_LABELS = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
SIZE = int(_PRE.get("input_size", 640))
CONF = float(_PRE.get("conf_threshold", 0.30))
IOU = float(_PRE.get("iou_threshold", 0.45))
PAD = int(_PRE.get("pad_value", 114))
_sess = None


def _session():
    global _sess
    if _sess is None:
        import onnxruntime as ort

        _sess = ort.InferenceSession(str(HERE / "model.onnx"), providers=["CPUExecutionProvider"])
    return _sess


def letterbox(img, size: int = SIZE):
    """PIL RGB image -> (float32 HxWx3 in [0,1], ratio, pad_x, pad_y). Mirrors infer_demo.letterbox."""
    from PIL import Image

    w, h = img.size
    r = min(size / h, size / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    dw, dh = (size - nw) / 2.0, (size - nh) / 2.0
    resized = img.resize((nw, nh), Image.BILINEAR) if (w, h) != (nw, nh) else img
    canvas = Image.new("RGB", (size, size), (PAD, PAD, PAD))
    canvas.paste(resized, (int(round(dw - 0.1)), int(round(dh - 0.1))))
    return np.asarray(canvas, dtype=np.float32) / 255.0, r, dw, dh


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float) -> list[int]:
    """Greedy NMS on xyxy boxes (class-agnostic, like cv2.dnn.NMSBoxes in infer_demo)."""
    order = scores.argsort()[::-1]
    keep: list[int] = []
    areas = (boxes[:, 2] - boxes[:, 0]).clip(0) * (boxes[:, 3] - boxes[:, 1]).clip(0)
    while order.size:
        i = int(order[0])
        keep.append(i)
        xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
        yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
        yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        inter = (xx2 - xx1).clip(0) * (yy2 - yy1).clip(0)
        ovr = inter / (areas[i] + areas[order[1:]] - inter + 1e-9)
        order = order[1:][ovr <= iou]
    return keep


def predict(image) -> list[dict]:
    img = image.convert("RGB")
    W, H = img.size
    x, r, dw, dh = letterbox(img)
    blob = np.transpose(x, (2, 0, 1))[None, ...]
    sess = _session()
    preds = sess.run(None, {sess.get_inputs()[0].name: blob})[0][0].T  # (N, 4 + nc)
    scores = preds[:, 4:]
    cids = scores.argmax(axis=1)
    confs = scores[np.arange(len(scores)), cids]
    keep = confs >= CONF
    if not np.any(keep):
        return []
    b, confs, cids = preds[keep, :4], confs[keep], cids[keep]
    xyxy = np.column_stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2, b[:, 0] + b[:, 2] / 2, b[:, 1] + b[:, 3] / 2])
    out = []
    for i in nms(xyxy, confs, IOU):
        model_label = _PRE["classes"][int(cids[i])]
        x1 = max(0, int(round((xyxy[i, 0] - dw) / r)))
        y1 = max(0, int(round((xyxy[i, 1] - dh) / r)))
        x2 = min(W, int(round((xyxy[i, 2] - dw) / r)))
        y2 = min(H, int(round((xyxy[i, 3] - dh) / r)))
        out.append({"label": _LABELS.get(model_label, model_label), "model_label": model_label,
                    "confidence": round(float(confs[i]), 4), "box": [x1, y1, x2, y2]})
    return out
