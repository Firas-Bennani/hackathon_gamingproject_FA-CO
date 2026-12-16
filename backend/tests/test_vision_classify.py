"""/vision/classify: Chaima's YOLO mapping, sure / unsure rule, CLIP second opinion (disabled, timeout, real if installed)."""
import io
import json
import time
from pathlib import Path

import pytest

from app.routers import vision
from app.services import vision_clip

API = "/api/v1"
PHOTO = Path(__file__).resolve().parents[1] / "app" / "seed" / "sample_delivery.jpg"
REAL_DIR = Path(__file__).resolve().parents[1] / "vision_model"


def _v(**kw):
    v = {"sure_min_confidence": 0.5, "clip_confirm_min": 0.6, "clip_alone_sure_min": 0.8, "clip_candidate_min": 0.3,
         "total_budget_s": 2.8, "low_classes": {"cardboard"}}
    return {**v, **kw}


def _det(label, conf, model_label=None):
    return {"label": label, "confidence": conf, "box": [10, 10, 200, 200], "model_label": model_label or label}


@pytest.fixture()
def fake_yolo(monkeypatch):
    preds: list = []
    monkeypatch.setattr(vision, "_load_model", lambda: {"kind": "predict_py", "predict": lambda img: list(preds)})
    return preds


@pytest.fixture()
def clip_off(monkeypatch):
    monkeypatch.setenv("VISION_CLIP_FALLBACK", "0")
    vision_clip.reset()
    yield
    vision_clip.reset()


def _post(client):
    return client.post(f"{API}/vision/classify", files={"image": ("p.jpg", PHOTO.read_bytes(), "image/jpeg")})


# ---------- mapping ----------

def test_labels_map_pet_plastic_to_pet():
    labels = json.loads((REAL_DIR / "labels.json").read_text(encoding="utf-8"))
    pre = json.loads((REAL_DIR / "preprocess.json").read_text(encoding="utf-8"))
    assert labels["pet_plastic"] == "pet"
    assert {labels[c] for c in pre["classes"]} == vision.MATERIALS


def test_real_model_says_pet_on_the_sample_photo(client, monkeypatch, clip_off):
    """Chaima's YOLO11s (no retraining) if installed; skipped otherwise."""
    pytest.importorskip("onnxruntime")
    if not (REAL_DIR / "model.onnx").exists():
        pytest.skip("model.onnx not installed (scripts/install_vision_model.py)")
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "vision_model_dir", str(REAL_DIR))
    vision._cache.clear()
    try:
        r = _post(client).json()
    finally:
        vision._cache.clear()
    assert r["material"] == "pet" and r["model_label"] == "pet_plastic" and r["status"] == "sure"
    assert r["count_mode"] == "items" and r["second_opinion"]["status"] == "disabled"


# ---------- decide(): the pure rule ----------

def test_sure_when_yolo_is_confident_and_no_cardboard():
    d = vision.decide([_det("pet", 0.85), _det("pet", 0.6)], None, _v())
    assert d["status"] == "sure" and d["material"] == "pet" and d["count_mode"] == "items"
    assert d["guesses"] == [{"material": "pet", "confidence": 0.85, "source": "yolo"}]


def test_low_confidence_is_unsure_with_two_guesses():
    d = vision.decide([_det("glass", 0.41)], None, _v())
    assert d["status"] == "unsure" and d["unsure_reasons"] == ["low_confidence"]
    assert [g["material"] for g in d["guesses"]] == ["glass", "pet"]  # 2nd button from the look-alike table
    assert d["guesses"][1]["source"] == "confusion" and d["count_mode"] == "weight_only"


def test_cardboard_is_never_sure_and_counted_by_weight():
    d = vision.decide([_det("cardboard", 0.95)], None, _v())
    assert d["status"] == "unsure" and "low_confidence_class" in d["unsure_reasons"]
    assert [g["material"] for g in d["guesses"]] == ["cardboard", "organic"] and d["count_mode"] == "weight_only"


def test_clip_cardboard_candidate_makes_a_sure_yolo_unsure():
    # YOLO is confidently wrong on crushed cardboard ("can" 0.81): CLIP sees cardboard (paper counted as cardboard)
    d = vision.decide([_det("can", 0.81)], {"cardboard": 0.75, "can": 0.09, "pet": 0.09, None: 0.07}, _v())
    assert d["status"] == "unsure" and set(d["unsure_reasons"]) == {"low_confidence_class", "models_disagree"}
    assert {g["material"] for g in d["guesses"]} == {"can", "cardboard"}


def test_clip_agreeing_lifts_a_low_yolo_score():
    d = vision.decide([_det("pet", 0.42)], {"pet": 0.8, "glass": 0.1, "cardboard": 0.05}, _v())
    assert d["status"] == "sure" and d["material"] == "pet" and d["guesses"][0]["source"] == "yolo+clip"


def test_clip_alone_needs_a_high_score_and_never_for_cardboard():
    assert vision.decide([], {"glass": 0.9, "pet": 0.05}, _v())["status"] == "sure"
    d = vision.decide([], {"glass": 0.6, "pet": 0.3}, _v())
    assert d["status"] == "unsure" and [g["material"] for g in d["guesses"]] == ["glass", "pet"]
    assert all(g["source"] == "clip" for g in d["guesses"])
    assert vision.decide([], {"cardboard": 0.95}, _v())["status"] == "unsure"


def test_nothing_seen_is_none():
    assert vision.decide([], None, _v())["status"] == "none"
    d = vision.decide([], {None: 0.9, "pet": 0.04, "can": 0.03}, _v())  # CLIP: mostly "not waste"
    assert d["status"] == "none" and d["material"] is None and d["guesses"] == []


# ---------- endpoint ----------

def test_classify_is_backward_compatible_and_additive(client, fake_yolo, clip_off):
    fake_yolo.append(_det("pet", 0.9, "pet_plastic"))
    r = _post(client)
    assert r.status_code == 200
    j = r.json()
    assert j["material"] == "pet" and j["confidence"] == 0.9 and len(j["image_phash"]) == 16  # old fields
    assert j["status"] == "sure" and j["model_label"] == "pet_plastic" and j["detections"] == 1
    assert j["second_opinion"] == {"engine": "clip", "status": "disabled", "ms": 0, "reason": "VISION_CLIP_FALLBACK=0"}
    assert isinstance(j["elapsed_ms"], int)


def test_unsure_path_through_the_endpoint_with_clip_disabled(client, fake_yolo, clip_off):
    fake_yolo.append(_det("cardboard", 0.35))
    j = _post(client).json()
    assert j["status"] == "unsure" and j["material"] == "cardboard" and len(j["guesses"]) == 2
    assert j["count_mode"] == "weight_only"


def test_unsure_path_with_a_fake_clip(client, fake_yolo, monkeypatch):
    fake_yolo.append(_det("can", 0.81))
    monkeypatch.setattr(vision_clip, "second_opinion", lambda img, budget: {
        "status": "ok", "ms": 120, "reason": "", "probs": {"cardboard": 0.7, "can": 0.2, "pet": 0.05, None: 0.05}})
    j = _post(client).json()
    assert j["status"] == "unsure" and {g["material"] for g in j["guesses"]} == {"can", "cardboard"}
    assert j["second_opinion"]["status"] == "ok" and j["second_opinion"]["probs"]["cardboard"] == 0.7


def test_no_detection_without_clip_keeps_the_old_answer(client, fake_yolo, clip_off):
    j = _post(client).json()
    assert j["material"] is None and j["confidence"] == 0.0 and j["status"] == "none" and j["guesses"] == []


def test_missing_yolo_model_is_still_503(client, clip_off):
    r = _post(client)
    assert r.status_code == 503 and r.json()["detail"]["error"] == "vision_model_missing"


def test_vision_status_endpoint(client, clip_off):
    j = client.get(f"{API}/vision/status").json()
    assert j["yolo"] == "model_missing" and j["clip"]["status"] == "disabled"


# ---------- CLIP engine states ----------

def test_clip_not_installed_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_CLIP_FALLBACK", "auto")
    monkeypatch.setenv("VISION_CLIP_DIR", str(tmp_path))
    vision_clip.reset()
    try:
        r = vision_clip.second_opinion(None, 2.0)
        assert r["status"] == "unavailable" and "install_clip_model" in r["reason"] and r["probs"] is None
    finally:
        vision_clip.reset()


class _SlowEngine:
    def material_probs(self, img):
        time.sleep(0.5)
        return {"pet": 1.0}


def test_clip_timeout_falls_back_to_yolo_only(client, fake_yolo, monkeypatch):
    monkeypatch.setenv("VISION_CLIP_TIMEOUT_S", "0.1")
    vision_clip.reset()
    monkeypatch.setattr(vision_clip._State, "status", "ready")
    monkeypatch.setattr(vision_clip._State, "engine", _SlowEngine())
    fake_yolo.append(_det("pet", 0.9, "pet_plastic"))
    try:
        t = time.perf_counter()
        j = _post(client).json()
        assert time.perf_counter() - t < 0.45  # did not wait for the slow engine
    finally:
        vision_clip.reset()
    assert j["second_opinion"]["status"] == "timeout" and j["status"] == "sure" and j["material"] == "pet"


def test_clip_slow_warm_up_disables_it(monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_CLIP_FALLBACK", "1")
    monkeypatch.setenv("VISION_CLIP_DIR", str(tmp_path))
    monkeypatch.setenv("VISION_CLIP_TIMEOUT_S", "0.05")
    for f in ("vision_model.onnx", "prompts.json", "clip_text_embeds.json"):
        (tmp_path / f).write_text("x")

    class _Slow:
        def __init__(self, d):
            pass

        def probs(self, img):
            time.sleep(0.1)
            return {}

    monkeypatch.setattr(vision_clip, "ClipEngine", _Slow)
    vision_clip.reset()
    try:
        vision_clip.start(background=False)
        s = vision_clip.status()
        assert s["status"] == "disabled" and "budget" in s["reason"]
        assert vision_clip.second_opinion(None, 2.0)["status"] == "disabled"
    finally:
        vision_clip.reset()


def test_real_clip_if_installed(monkeypatch):
    """The real int8 CLIP (scripts/install_clip_model.py) within the 2 s budget; skipped if not installed."""
    pytest.importorskip("onnxruntime")
    d = REAL_DIR / "clip"
    if not (d / "vision_model.onnx").exists():
        pytest.skip("CLIP not installed")
    from PIL import Image

    eng = vision_clip.ClipEngine(d)
    img = Image.open(PHOTO)
    eng.probs(img)
    t = time.perf_counter()
    p = eng.material_probs(img)
    assert time.perf_counter() - t < 2.0
    assert abs(sum(p.values()) - 1.0) < 1e-3 and set(p) == vision.MATERIALS | {None}
    buf = io.BytesIO()
    Image.new("RGB", (50, 30), (200, 200, 200)).save(buf, "JPEG")
    assert eng.probs(Image.open(buf))  # tiny photo: no crash
