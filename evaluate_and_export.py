"""
Evaluate the trained YOLO11s model on val & test splits, find the best confidence
threshold, export to ONNX, verify ONNX Runtime parity, and save visual predictions.
"""

import glob
import json
import os
import shutil

import cv2
import numpy as np
import onnxruntime as ort

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("YOLO_CONFIG_DIR", os.path.join(BASE_DIR, ".ultralytics"))

from ultralytics import YOLO
DATA_YAML = os.path.join(BASE_DIR, "datasets", "reloop_5class_v2", "dataset.yaml")
BEST_PT = os.path.join(BASE_DIR, "runs", "reloop_yolo11s_v2", "weights", "best.pt")
MODELS_DIR = os.path.join(BASE_DIR, "models")
PRED_DIR = os.path.join(BASE_DIR, "predictions_sample")

CLASSES = ["pet_plastic", "can", "glass", "cardboard", "organic"]


def eval_split(model, split_name):
    print(f"\n=== Evaluating on {split_name.upper()} ===")
    metrics = model.val(data=DATA_YAML, split=split_name, imgsz=640, batch=16, plots=True)
    summary = {
        "mAP50": float(metrics.box.map50),
        "mAP50_95": float(metrics.box.map),
        "precision": float(metrics.box.mp),
        "recall": float(metrics.box.mr),
        "per_class": {},
    }
    for i, cname in enumerate(CLASSES):
        p, r, ap50, ap = metrics.box.class_result(i)
        summary["per_class"][cname] = {
            "precision": float(p),
            "recall": float(r),
            "mAP50": float(ap50),
            "mAP50_95": float(ap),
        }
        print(f"  {cname:12s} | P={p:.4f} | R={r:.4f} | mAP50={ap50:.4f} | mAP50-95={ap:.4f}")
    print(
        f"  OVERALL      | P={summary['precision']:.4f} | R={summary['recall']:.4f} "
        f"| mAP50={summary['mAP50']:.4f} | mAP50-95={summary['mAP50_95']:.4f}"
    )
    return summary, metrics


def letterbox(img_bgr, new_shape=(640, 640), color=(114, 114, 114)):
    h, w = img_bgr.shape[:2]
    r = min(new_shape[0] / h, new_shape[1] / w)
    new_unpad = (int(round(w * r)), int(round(h * r)))
    dw = (new_shape[1] - new_unpad[0]) / 2.0
    dh = (new_shape[0] - new_unpad[1]) / 2.0
    if (w, h) != new_unpad:
        img_bgr = cv2.resize(img_bgr, new_unpad, interpolation=cv2.INTER_LINEAR)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    img_bgr = cv2.copyMakeBorder(img_bgr, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
    return img_bgr, r, (dw, dh)


def verify_onnx_parity(pt_model, onnx_path, sample_images):
    sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    inp_name = sess.get_inputs()[0].name
    print(f"\n=== Verifying ONNX Runtime parity ({os.path.basename(onnx_path)}) ===")
    for img_path in sample_images:
        img = cv2.imread(img_path)
        lb, ratio, (dw, dh) = letterbox(img, (640, 640))
        rgb = cv2.cvtColor(lb, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None, ...]
        out = sess.run(None, {inp_name: blob})[0][0]  # shape (4+nc, 8400) -> transpose
        preds = out.T
        scores = preds[:, 4:]
        cids = np.argmax(scores, axis=1)
        confs = scores[np.arange(len(scores)), cids]
        keep = confs >= 0.30
        ort_top = []
        if np.any(keep):
            boxes_xywh = preds[keep, :4]
            confs_k = confs[keep]
            cids_k = cids[keep]
            xyxy = np.zeros_like(boxes_xywh)
            xyxy[:, 0] = boxes_xywh[:, 0] - boxes_xywh[:, 2] / 2
            xyxy[:, 1] = boxes_xywh[:, 1] - boxes_xywh[:, 3] / 2
            xyxy[:, 2] = boxes_xywh[:, 0] + boxes_xywh[:, 2] / 2
            xyxy[:, 3] = boxes_xywh[:, 1] + boxes_xywh[:, 3] / 2
            xywh_tl = np.column_stack([xyxy[:, 0], xyxy[:, 1], boxes_xywh[:, 2], boxes_xywh[:, 3]])
            idxs = cv2.dnn.NMSBoxes(xywh_tl.tolist(), confs_k.tolist(), 0.30, 0.45)
            if len(idxs) > 0:
                for idx in np.array(idxs).flatten():
                    ort_top.append((CLASSES[int(cids_k[idx])], round(float(confs_k[idx]), 3)))

        pt_res = pt_model.predict(img_path, imgsz=640, conf=0.30, iou=0.45, verbose=False)[0]
        pt_top = [
            (CLASSES[int(b.cls[0])], round(float(b.conf[0]), 3))
            for b in pt_res.boxes
        ]
        print(f"  {os.path.basename(img_path):28s} | PT={pt_top} | ORT={ort_top}")


def main():
    os.makedirs(MODELS_DIR, exist_ok=True)
    os.makedirs(PRED_DIR, exist_ok=True)

    model = YOLO(BEST_PT)
    val_summary, val_metrics = eval_split(model, "val")
    test_summary, _ = eval_split(model, "test")

    # Save best F1 confidence threshold from validation curve if available
    best_conf = 0.30
    try:
        f1_curve = val_metrics.box.f1_curve
        if f1_curve is not None and len(f1_curve) > 0:
            mean_f1 = f1_curve.mean(axis=0)
            best_idx = int(np.argmax(mean_f1))
            best_conf = round(float(val_metrics.box.px[best_idx]), 3)
            print(f"\nOptimal validation F1 confidence threshold: {best_conf:.3f} (mean F1={mean_f1[best_idx]:.4f})")
    except Exception as e:
        print("Could not extract F1 curve conf:", e)

    # Copy weights and export ONNX (opset 13 for broad mobile/Android/UE5 compatibility)
    dst_pt = os.path.join(MODELS_DIR, "reloop_yolo11s_best.pt")
    shutil.copy2(BEST_PT, dst_pt)

    exported_onnx = model.export(format="onnx", imgsz=640, opset=13, simplify=True, dynamic=False)
    dst_onnx = os.path.join(MODELS_DIR, "reloop_yolo11s.onnx")
    shutil.copy2(exported_onnx, dst_onnx)
    print(f"Exported ONNX saved to: {dst_onnx} ({os.path.getsize(dst_onnx) / 1e6:.2f} MB)")

    # Save sample visual predictions from test set (covering all classes)
    test_imgs_dir = os.path.join(BASE_DIR, "datasets", "reloop_5class", "images", "test")
    all_test = sorted(glob.glob(os.path.join(test_imgs_dir, "*.jpg")))
    samples = []
    for prefix in ("d2_test_", "p2_test_", "org_test_"):
        samples.extend([p for p in all_test if os.path.basename(p).startswith(prefix)][:3])

    for sp in samples:
        res = model.predict(sp, imgsz=640, conf=max(0.25, best_conf), iou=0.45, verbose=False)[0]
        plotted = res.plot()
        cv2.imwrite(os.path.join(PRED_DIR, f"pred_{os.path.basename(sp)}"), plotted)

    verify_onnx_parity(model, dst_onnx, samples[:6])

    report = {
        "model": "yolo11s",
        "imgsz": 640,
        "classes": CLASSES,
        "recommended_conf": max(0.25, best_conf),
        "val": val_summary,
        "test": test_summary,
        "weights_pt": dst_pt,
        "weights_onnx": dst_onnx,
    }
    report_path = os.path.join(MODELS_DIR, "evaluation_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("Saved evaluation report:", report_path)


if __name__ == "__main__":
    main()
