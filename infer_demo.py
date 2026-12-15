"""
Standalone ONNX inference script for ReLoop TN waste recognition.
Maps detected waste bounding boxes to ReLoop TN game metadata (Pollueur + sorting tip).

Usage:
    python infer_demo.py --source path/to/image.jpg
    python infer_demo.py --source 0   # live webcam demo
"""

import argparse
import glob
import json
import os
import time

import cv2
import numpy as np
import onnxruntime as ort

CLASSES = ["pet_plastic", "can", "glass", "cardboard", "organic"]

RELOOP_GAME_META = {
    "pet_plastic": {
        "label_fr": "Plastique (PET / HDPE)",
        "pollueur": "Plastikor",
        "bin": "Bac Jaune / Recyclage Plastique",
        "points": 10,
    },
    "can": {
        "label_fr": "Canette / Métal",
        "pollueur": "Canetor",
        "bin": "Bac Métal / Canettes",
        "points": 10,
    },
    "glass": {
        "label_fr": "Verre",
        "pollueur": "Verrax",
        "bin": "Conteneur Verre",
        "points": 10,
    },
    "cardboard": {
        "label_fr": "Carton",
        "pollueur": "Kartonix",
        "bin": "Bac Carton / Papier",
        "points": 10,
    },
    "organic": {
        "label_fr": "Déchet organique",
        "pollueur": "Organox",
        "bin": "Compost / Organique",
        "points": 10,
    },
}

DEFAULT_ONNX = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "models",
    "reloop_yolo11s.onnx",
)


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
    img_bgr = cv2.copyMakeBorder(
        img_bgr, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color
    )
    return img_bgr, r, dw, dh


def detect_onnx(sess, img_bgr, conf_thres=0.30, iou_thres=0.45):
    H, W = img_bgr.shape[:2]
    lb, r, dw, dh = letterbox(img_bgr, (640, 640))
    rgb = cv2.cvtColor(lb, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    blob = np.transpose(rgb, (2, 0, 1))[None, ...]

    inp_name = sess.get_inputs()[0].name
    preds = sess.run(None, {inp_name: blob})[0][0].T  # (8400, 4 + nc)

    scores = preds[:, 4:]
    cids = np.argmax(scores, axis=1)
    confs = scores[np.arange(len(scores)), cids]
    keep = confs >= conf_thres
    if not np.any(keep):
        return []

    boxes = preds[keep, :4]
    confs = confs[keep]
    cids = cids[keep]

    xyxy = np.zeros_like(boxes)
    xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2.0
    xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2.0
    xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2.0
    xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2.0

    # cv2.dnn.NMSBoxes expects [x, y, w, h]
    xywh_tl = np.column_stack([xyxy[:, 0], xyxy[:, 1], boxes[:, 2], boxes[:, 3]])
    idxs = cv2.dnn.NMSBoxes(xywh_tl.tolist(), confs.tolist(), conf_thres, iou_thres)
    if len(idxs) == 0:
        return []

    detections = []
    for idx in np.array(idxs).flatten():
        x1 = max(0, int(round((xyxy[idx, 0] - dw) / r)))
        y1 = max(0, int(round((xyxy[idx, 1] - dh) / r)))
        x2 = min(W, int(round((xyxy[idx, 2] - dw) / r)))
        y2 = min(H, int(round((xyxy[idx, 3] - dh) / r)))
        cname = CLASSES[int(cids[idx])]
        meta = RELOOP_GAME_META[cname]
        detections.append(
            {
                "class_id": int(cids[idx]),
                "class_name": cname,
                "confidence": round(float(confs[idx]), 4),
                "bbox_xyxy": [x1, y1, x2, y2],
                **meta,
            }
        )
    return detections


def draw_detections(img_bgr, detections):
    out = img_bgr.copy()
    palette = {
        "pet_plastic": (255, 170, 0),
        "can": (0, 200, 255),
        "glass": (0, 220, 120),
        "cardboard": (60, 140, 230),
        "organic": (80, 180, 50),
    }
    for d in detections:
        x1, y1, x2, y2 = d["bbox_xyxy"]
        color = palette.get(d["class_name"], (255, 255, 255))
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"{d['class_name']} ({d['pollueur']}) {d['confidence']:.2f}"
        cv2.putText(
            out,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
            cv2.LINE_AA,
        )
    return out


def run_video_stream(sess, source, conf_thres, iou_thres, save_path=None, show=True):
    if isinstance(source, int) and os.name == "nt":
        cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(source)
    else:
        cap = cv2.VideoCapture(source)

    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir la caméra ou la vidéo : {source}")

    writer = None
    if save_path:
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(save_path, fourcc, fps, (w, h))

    print("Caméra/vidéo active. Appuyez sur 'q' ou 'Echap' pour quitter.")
    try:
        while True:
            t0 = time.perf_counter()
            ok, frame = cap.read()
            if not ok:
                break
            dets = detect_onnx(sess, frame, conf_thres, iou_thres)
            vis = draw_detections(frame, dets)
            fps_now = 1.0 / max(1e-6, time.perf_counter() - t0)
            cv2.putText(
                vis,
                f"FPS: {fps_now:.1f} | Objets: {len(dets)}",
                (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.75,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            if writer is not None:
                writer.write(vis)
            if show:
                cv2.imshow("ReLoop TN - YOLO Scanner", vis)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()


def resolve_image_path(path):
    if os.path.isfile(path):
        return path
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".jfif", ".JPG", ".PNG", ".JPEG"):
        if os.path.isfile(path + ext):
            return path + ext
    return path


def load_image_bgr(path):
    resolved = resolve_image_path(path)
    if not os.path.isfile(resolved):
        return None, resolved
    data = np.fromfile(resolved, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        try:
            from PIL import Image
            pil_img = Image.open(resolved).convert("RGB")
            img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception:
            return None, resolved
    return img, resolved


def main():
    parser = argparse.ArgumentParser(description="ReLoop TN ONNX waste detector")
    parser.add_argument("--model", default=DEFAULT_ONNX, help="Path to .onnx model")
    parser.add_argument(
        "--source",
        required=True,
        help="Image path, folder of images, video path, or webcam index (e.g. 0)",
    )
    parser.add_argument("--conf", type=float, default=0.30, help="Confidence threshold")
    parser.add_argument("--iou", type=float, default=0.45, help="NMS IoU threshold")
    parser.add_argument("--save", default=None, help="Output file or folder path")
    parser.add_argument("--show", action="store_true", help="Display annotated image window")
    args = parser.parse_args()

    sess = ort.InferenceSession(args.model, providers=["CPUExecutionProvider"])

    if args.source.isdigit():
        run_video_stream(sess, int(args.source), args.conf, args.iou, args.save, show=True)
    elif os.path.isdir(args.source):
        exts = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
        img_paths = sorted(p for ext in exts for p in glob.glob(os.path.join(args.source, ext)))
        if not img_paths:
            raise FileNotFoundError(f"Aucune image trouvée dans le dossier : {args.source}")
        if args.save:
            os.makedirs(args.save, exist_ok=True)
        for img_path in img_paths:
            img, _ = load_image_bgr(img_path)
            if img is None:
                continue
            dets = detect_onnx(sess, img, args.conf, args.iou)
            print(f"\n=== {os.path.basename(img_path)} ===")
            print(json.dumps(dets, indent=2, ensure_ascii=False))
            vis = draw_detections(img, dets)
            if args.save:
                cv2.imwrite(os.path.join(args.save, f"pred_{os.path.basename(img_path)}"), vis)
            if args.show:
                cv2.imshow("ReLoop TN - YOLO Scanner", vis)
                if (cv2.waitKey(0) & 0xFF) in (ord("q"), 27):
                    break
        if args.show:
            cv2.destroyAllWindows()
    elif os.path.splitext(args.source)[1].lower() in (".mp4", ".avi", ".mov", ".mkv", ".webm"):
        run_video_stream(sess, args.source, args.conf, args.iou, args.save, show=not args.save or args.show)
    else:
        img, resolved_path = load_image_bgr(args.source)
        if img is None:
            raise FileNotFoundError(
                f"Impossible de lire l'image : {args.source} (vérifiez le chemin ou l'extension, ex: .jpg / .png)"
            )
        dets = detect_onnx(sess, img, args.conf, args.iou)
        print(json.dumps(dets, indent=2, ensure_ascii=False))
        vis = draw_detections(img, dets)
        if args.save:
            cv2.imwrite(args.save, vis)
        if args.show:
            cv2.imshow("ReLoop TN - YOLO Scanner", vis)
            cv2.waitKey(0)
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
