"""Local CLIP second opinion for /vision/classify (Chaima's YOLO is weak on cardboard: val mAP50 0.04).

openai/clip-vit-base-patch32, int8 ONNX image encoder (scripts/install_clip_model.py), CPU, onnxruntime + numpy +
Pillow only: the text side is precomputed in backend/vision_model/clip/clip_text_embeds.json. No paid API.

Switch: VISION_CLIP_FALLBACK = "auto" (default: on if installed and fast enough) | "1" (same, logs louder) | "0" (off).
The engine loads in a background thread (warm-up); one warm inference slower than VISION_CLIP_TIMEOUT_S (default 2 s)
disables it for the process, with the reason logged and returned in `second_opinion.reason`. Never raises.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutTimeout
from pathlib import Path
from typing import Any

log = logging.getLogger("reloop.vision.clip")

MEAN = (0.48145466, 0.4578275, 0.40821073)
STD = (0.26862954, 0.26130258, 0.27577711)
SIZE = 224
LOGIT_SCALE = 100.0  # CLIP's learned temperature


def clip_dir() -> Path:
    from ..config import get_settings

    return Path(os.environ.get("VISION_CLIP_DIR") or Path(get_settings().vision_model_dir) / "clip")


def timeout_s() -> float:
    try:
        return float(os.environ.get("VISION_CLIP_TIMEOUT_S", "2.0"))
    except ValueError:
        return 2.0


def switch() -> str:
    v = (os.environ.get("VISION_CLIP_FALLBACK") or "auto").strip().lower()
    return "0" if v in ("0", "false", "off", "no") else ("1" if v in ("1", "true", "on", "yes") else "auto")


class ClipEngine:
    """Zero-shot classes of prompts.json -> probabilities per class, and per backend material."""

    def __init__(self, d: Path):
        import numpy as np
        import onnxruntime as ort

        spec = json.loads((d / "prompts.json").read_text(encoding="utf-8"))["classes"]
        emb = json.loads((d / "clip_text_embeds.json").read_text(encoding="utf-8"))["embeds"]
        self.classes = [c for c in spec if c in emb]
        self.material = {c: spec[c].get("material") for c in self.classes}
        self.text = np.array([emb[c] for c in self.classes], dtype=np.float32)  # (C, 512), L2-normalised
        so = ort.SessionOptions()
        so.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        self.sess = ort.InferenceSession(str(d / "vision_model.onnx"), so, providers=["CPUExecutionProvider"])
        self.input = self.sess.get_inputs()[0].name

    @staticmethod
    def preprocess(img):
        import numpy as np
        from PIL import Image

        img = img.convert("RGB")
        w, h = img.size
        s = SIZE / min(w, h)
        img = img.resize((max(SIZE, round(w * s)), max(SIZE, round(h * s))), Image.BICUBIC)
        w, h = img.size
        left, top = (w - SIZE) // 2, (h - SIZE) // 2
        x = np.asarray(img.crop((left, top, left + SIZE, top + SIZE)), dtype=np.float32) / 255.0
        x = (x - np.array(MEAN, dtype=np.float32)) / np.array(STD, dtype=np.float32)
        return x.transpose(2, 0, 1)[None]

    def probs(self, img) -> dict[str, float]:
        import numpy as np

        v = self.sess.run(None, {self.input: self.preprocess(img)})[0][0]
        v = v / (np.linalg.norm(v) + 1e-9)
        logits = LOGIT_SCALE * (self.text @ v)
        e = np.exp(logits - logits.max())
        p = e / e.sum()
        return {c: float(p[i]) for i, c in enumerate(self.classes)}

    def material_probs(self, img) -> dict[str, float]:
        """Probabilities summed per backend material (paper counts as cardboard); key None = not waste."""
        out: dict[Any, float] = {}
        for c, p in self.probs(img).items():
            out[self.material[c]] = out.get(self.material[c], 0.0) + p
        return out


class _State:
    lock = threading.Lock()
    engine: ClipEngine | None = None
    status = "not_started"  # not_started | loading | ready | disabled | unavailable
    reason = ""
    warm_ms: float | None = None
    pool: ThreadPoolExecutor | None = None


def reset() -> None:
    """Tests: forget the engine (the env / directory may have changed)."""
    with _State.lock:
        _State.engine, _State.status, _State.reason, _State.warm_ms = None, "not_started", "", None


def _set(status: str, reason: str = "", engine: ClipEngine | None = None) -> None:
    _State.status, _State.reason, _State.engine = status, reason, engine
    if status in ("disabled", "unavailable"):
        log.warning(f"CLIP second opinion {status}: {reason}")
    elif status == "ready":
        log.info(f"CLIP second opinion ready (warm inference {_State.warm_ms:.0f} ms)")


def _missing(d: Path) -> list[str]:
    return [f for f in ("vision_model.onnx", "prompts.json", "clip_text_embeds.json") if not (d / f).exists()]


def _load() -> None:
    d = clip_dir()
    try:
        eng = ClipEngine(d)
        from PIL import Image

        probe = Image.new("RGB", (640, 480), (150, 120, 90))
        eng.probs(probe)  # first run allocates
        t = time.perf_counter()
        eng.probs(probe)
        _State.warm_ms = (time.perf_counter() - t) * 1000
        if _State.warm_ms > timeout_s() * 1000:
            return _set("disabled", f"warm inference {_State.warm_ms:.0f} ms > {timeout_s() * 1000:.0f} ms budget")
        _set("ready", engine=eng)
    except ImportError as e:
        _set("unavailable", f"missing package: {e}")
    except Exception as e:  # noqa: BLE001
        _set("unavailable", f"load failed: {type(e).__name__}: {e}")


def start(background: bool = True) -> None:
    """Start loading once (idempotent). Off switch -> 'disabled' without touching the files."""
    with _State.lock:
        if _State.status != "not_started":
            return
        if switch() == "0":
            return _set("disabled", "VISION_CLIP_FALLBACK=0")
        d = clip_dir()
        if missing := _missing(d):
            return _set("unavailable", f"not installed in {d} (missing {', '.join(missing)}): "
                                       "run scripts/install_clip_model.py")
        _State.status = "loading"
    if background:
        threading.Thread(target=_load, name="clip-warmup", daemon=True).start()
    else:
        _load()


def status() -> dict[str, Any]:
    start()
    return {"engine": "clip-vit-b32-int8-onnx", "status": _State.status, "reason": _State.reason,
            "warm_ms": None if _State.warm_ms is None else round(_State.warm_ms), "timeout_s": timeout_s(),
            "switch": switch()}


def second_opinion(img, budget_s: float) -> dict[str, Any]:
    """{"status": ok|disabled|unavailable|loading|timeout|error, "ms", "reason", "probs"}: never raises.
    A run slower than the budget is abandoned (its thread finishes in the background, result ignored)."""
    start()
    st = _State.status
    if st != "ready" or _State.engine is None:
        return {"status": st if st in ("disabled", "unavailable") else "loading", "ms": 0, "reason": _State.reason,
                "probs": None}
    if _State.pool is None:
        _State.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clip")
    t = time.perf_counter()
    budget = max(0.05, min(timeout_s(), budget_s))
    fut = _State.pool.submit(_State.engine.material_probs, img)
    try:
        probs = fut.result(timeout=budget)
    except FutTimeout:
        log.warning(f"CLIP second opinion timed out after {budget:.2f} s")
        return {"status": "timeout", "ms": round((time.perf_counter() - t) * 1000),
                "reason": f"over the {budget:.2f} s budget", "probs": None}
    except Exception as e:  # noqa: BLE001
        log.warning(f"CLIP second opinion failed: {e}")
        return {"status": "error", "ms": round((time.perf_counter() - t) * 1000), "reason": type(e).__name__,
                "probs": None}
    return {"status": "ok", "ms": round((time.perf_counter() - t) * 1000), "reason": "", "probs": probs}
