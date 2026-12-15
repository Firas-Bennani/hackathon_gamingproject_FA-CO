"""
Build a unified, balanced, leak-free 5-class YOLO detection dataset for ReLoop TN.

Classes:
    0: pet_plastic  (dataset2 PET + HDPEM, project2 plastic)
    1: can          (dataset2 AluCan, project2 metal)
    2: glass        (dataset2 Glass, project2 glass)
    3: cardboard    (project2 Cardboard + polygon-cutout composites)
    4: organic      (project2 biodegradable + foreground-segmented dataset1 O composites)
"""

import glob
import math
import os
import random
import re
import shutil
from collections import Counter, defaultdict

import cv2
import numpy as np
import yaml
from sklearn.model_selection import train_test_split

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "raw_data")
OUT_DIR = os.path.join(BASE_DIR, "datasets", "reloop_5class")

CLASSES = ["pet_plastic", "can", "glass", "cardboard", "organic"]

# Dataset2 mapping: 0=AluCan, 1=Glass, 2=HDPEM, 3=PET
D2_MAP = {0: 1, 1: 2, 2: 0, 3: 0}

# Project2 mapping (from 13 classes):
# 0:Cardboard -> 3, 1:biodegradable -> 4, 3:glass -> 2, 4:metal -> 1, 7:plastic -> 0
P2_MAP = {0: 3, 1: 4, 3: 2, 4: 1, 7: 0}


def ensure_dirs():
    if os.path.exists(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    for split in ("train", "val", "test"):
        os.makedirs(os.path.join(OUT_DIR, "images", split), exist_ok=True)
        os.makedirs(os.path.join(OUT_DIR, "labels", split), exist_ok=True)


def clamp_yolo_box(xc, yc, w, h, min_size=0.012):
    x1 = max(0.0, min(1.0, xc - w / 2.0))
    y1 = max(0.0, min(1.0, yc - h / 2.0))
    x2 = max(0.0, min(1.0, xc + w / 2.0))
    y2 = max(0.0, min(1.0, yc + h / 2.0))
    nw = x2 - x1
    nh = y2 - y1
    if nw < min_size or nh < min_size:
        return None
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0, nw, nh)


def parse_polygon_to_bbox(parts):
    coords = [float(v) for v in parts[1:]]
    if len(coords) == 4:
        return clamp_yolo_box(coords[0], coords[1], coords[2], coords[3])
    xs = coords[0::2]
    ys = coords[1::2]
    if len(xs) < 3 or len(xs) != len(ys):
        return None
    x1 = max(0.0, min(1.0, min(xs)))
    y1 = max(0.0, min(1.0, min(ys)))
    x2 = max(0.0, min(1.0, max(xs)))
    y2 = max(0.0, min(1.0, max(ys)))
    nw = x2 - x1
    nh = y2 - y1
    if nw < 0.012 or nh < 0.012:
        return None
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0, nw, nh)


def box_iou_xyxy(a, b):
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / (area_a + area_b - inter + 1e-9)


def write_yolo_sample(split, stem, img_bgr, boxes):
    img_out = os.path.join(OUT_DIR, "images", split, f"{stem}.jpg")
    lbl_out = os.path.join(OUT_DIR, "labels", split, f"{stem}.txt")
    cv2.imwrite(img_out, img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(lbl_out, "w", encoding="utf-8") as f:
        for cid, xc, yc, w, h in boxes:
            f.write(f"{cid} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}\n")


def extract_largest_bg_patch(img_bgr, boxes, out_size=(640, 640)):
    """Crop the largest clean background region outside all bounding boxes."""
    H, W = img_bgr.shape[:2]
    best_rect = None
    best_area = 0
    # Consider candidate strips around the union of all boxes
    if not boxes:
        best_rect = (0, 0, W, H)
    else:
        ux1 = min(int((xc - w / 2) * W) for _, xc, yc, w, h in boxes)
        uy1 = min(int((yc - h / 2) * H) for _, xc, yc, w, h in boxes)
        ux2 = max(int((xc + w / 2) * W) for _, xc, yc, w, h in boxes)
        uy2 = max(int((yc + h / 2) * H) for _, xc, yc, w, h in boxes)
        candidates = [
            (0, 0, max(0, ux1 - 4), H),
            (min(W, ux2 + 4), 0, W, H),
            (0, 0, W, max(0, uy1 - 4)),
            (0, min(H, uy2 + 4), W, H),
        ]
        for x1, y1, x2, y2 in candidates:
            cw, ch = x2 - x1, y2 - y1
            if cw >= 120 and ch >= 120 and cw * ch > best_area:
                best_area = cw * ch
                best_rect = (x1, y1, x2, y2)
    if best_rect is None:
        return None
    x1, y1, x2, y2 = best_rect
    crop = img_bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    return cv2.resize(crop, out_size, interpolation=cv2.INTER_LINEAR)


def extract_polygon_cutouts(p2_items, target_raw_cids):
    """Extract RGBA cutouts from project2 polygon annotations."""
    cutouts = defaultdict(list)
    for img_path, lbl_path in p2_items:
        img = cv2.imread(img_path)
        if img is None:
            continue
        H, W = img.shape[:2]
        with open(lbl_path, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) < 7:
                    continue
                raw_cid = int(parts[0])
                if raw_cid not in target_raw_cids:
                    continue
                coords = [float(v) for v in parts[1:]]
                pts = np.array(
                    [[coords[i] * W, coords[i + 1] * H] for i in range(0, len(coords) - 1, 2)],
                    dtype=np.int32,
                )
                if len(pts) < 3:
                    continue
                x, y, bw, bh = cv2.boundingRect(pts)
                if bw < 28 or bh < 28:
                    continue
                mask = np.zeros((H, W), dtype=np.uint8)
                cv2.fillPoly(mask, [pts], 255)
                crop_bgr = img[y : y + bh, x : x + bw]
                crop_mask = mask[y : y + bh, x : x + bw]
                if np.count_nonzero(crop_mask) < 400:
                    continue
                crop_mask = cv2.GaussianBlur(crop_mask, (3, 3), 0)
                rgba = np.dstack([crop_bgr, crop_mask])
                cutouts[target_raw_cids[raw_cid]].append(rgba)
    return cutouts


def segment_clean_organic_cutout(img_path):
    """Segment a single isolated object from a dataset1 O image with a clean uniform border."""
    img = cv2.imread(img_path)
    if img is None:
        return None
    H, W = img.shape[:2]
    if H < 80 or W < 80:
        return None
    b = 5
    border = np.concatenate(
        [
            img[:b, :, :].reshape(-1, 3),
            img[-b:, :, :].reshape(-1, 3),
            img[:, :b, :].reshape(-1, 3),
            img[:, -b:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    # Require relatively bright and uniform studio background on borders
    if border.mean() < 205 or border.std() > 30:
        return None

    bg_color = np.median(border, axis=0).astype(np.float32)
    diff = np.linalg.norm(img.astype(np.float32) - bg_color, axis=2)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    fg_raw = ((diff > 24) | (hsv[:, :, 1] > 32)).astype(np.uint8) * 255

    # Floodfill from borders on inverse mask so interior white regions (e.g. kiwi center) stay solid
    inv = cv2.bitwise_not(fg_raw)
    ff_mask = np.zeros((H + 2, W + 2), dtype=np.uint8)
    bg_flood = inv.copy()
    for sx, sy in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]:
        if bg_flood[sy, sx] == 255:
            cv2.floodFill(bg_flood, ff_mask, (sx, sy), 128)
    # Pixels labeled 128 are true exterior background; everything else is foreground
    fg = np.where(bg_flood == 128, 0, 255).astype(np.uint8)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel, iterations=1)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, kernel, iterations=2)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_labels <= 1:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    best_idx = 1 + int(np.argmax(areas))
    area = stats[best_idx, cv2.CC_STAT_AREA]
    area_ratio = area / float(H * W)
    if area_ratio < 0.08 or area_ratio > 0.85:
        return None

    x = stats[best_idx, cv2.CC_STAT_LEFT]
    y = stats[best_idx, cv2.CC_STAT_TOP]
    bw = stats[best_idx, cv2.CC_STAT_WIDTH]
    bh = stats[best_idx, cv2.CC_STAT_HEIGHT]
    if bw < 40 or bh < 40:
        return None

    obj_mask = np.where(labels == best_idx, 255, 0).astype(np.uint8)
    # Slight erosion then blur removes white halo
    obj_mask = cv2.erode(obj_mask, kernel, iterations=1)
    obj_mask = cv2.GaussianBlur(obj_mask, (5, 5), 0)

    crop_bgr = img[y : y + bh, x : x + bw]
    crop_a = obj_mask[y : y + bh, x : x + bw]
    return np.dstack([crop_bgr, crop_a])


def rotate_rgba(rgba, angle_deg):
    h, w = rgba.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    M = cv2.getRotationMatrix2D((cx, cy), angle_deg, 1.0)
    cos = abs(M[0, 0])
    sin = abs(M[0, 1])
    nw = int(h * sin + w * cos)
    nh = int(h * cos + w * sin)
    M[0, 2] += (nw / 2.0) - cx
    M[1, 2] += (nh / 2.0) - cy
    return cv2.warpAffine(rgba, M, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))


def paste_cutout_onto_scene(scene_bgr, cutout_rgba, existing_boxes_norm, class_id, max_tries=25):
    """Paste an RGBA cutout into a non-overlapping position on scene_bgr."""
    H, W = scene_bgr.shape[:2]
    rgba = cutout_rgba.copy()
    if random.random() < 0.5:
        rgba = cv2.flip(rgba, 1)
    angle = random.uniform(-35.0, 35.0)
    rgba = rotate_rgba(rgba, angle)

    # Slight brightness/contrast jitter for realistic blending
    bgr = rgba[:, :, :3].astype(np.float32)
    alpha = rgba[:, :, 3].astype(np.float32) / 255.0
    alpha_gain = random.uniform(0.82, 1.15)
    beta_shift = random.uniform(-14.0, 14.0)
    bgr = np.clip(bgr * alpha_gain + beta_shift, 0, 255)

    # Target object width relative to image width (matches real dataset2 object scale ~0.16..0.40)
    target_w = int(W * random.uniform(0.16, 0.38))
    ch, cw = bgr.shape[:2]
    if cw == 0 or ch == 0:
        return None
    scale = target_w / float(cw)
    new_w = max(24, int(cw * scale))
    new_h = max(24, int(ch * scale))
    if new_w >= int(W * 0.65) or new_h >= int(H * 0.65):
        fit = min((W * 0.55) / new_w, (H * 0.55) / new_h)
        new_w = max(24, int(new_w * fit))
        new_h = max(24, int(new_h * fit))

    bgr_r = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    alpha_r = cv2.resize(alpha, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    # Tight bbox from alpha > 0.25
    ys, xs = np.where(alpha_r > 0.25)
    if len(xs) < 40:
        return None
    tx1, tx2 = int(xs.min()), int(xs.max()) + 1
    ty1, ty2 = int(ys.min()), int(ys.max()) + 1

    existing_xyxy = [
        (xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2)
        for _, xc, yc, w, h in existing_boxes_norm
    ]

    for _ in range(max_tries):
        px = random.randint(4, max(4, W - new_w - 4))
        py = random.randint(4, max(4, H - new_h - 4))
        cand_xyxy = (
            (px + tx1) / float(W),
            (py + ty1) / float(H),
            (px + tx2) / float(W),
            (py + ty2) / float(H),
        )
        if any(box_iou_xyxy(cand_xyxy, eb) > 0.02 for eb in existing_xyxy):
            continue

        # Subtle soft drop shadow offset by (+4, +5)
        sx = min(W - new_w, px + 4)
        sy = min(H - new_h, py + 5)
        shadow_alpha = cv2.GaussianBlur(alpha_r, (9, 9), 0) * 0.25
        roi_s = scene_bgr[sy : sy + new_h, sx : sx + new_w].astype(np.float32)
        scene_bgr[sy : sy + new_h, sx : sx + new_w] = np.clip(
            roi_s * (1.0 - shadow_alpha[:, :, None]), 0, 255
        ).astype(np.uint8)

        # Alpha blend foreground
        roi = scene_bgr[py : py + new_h, px : px + new_w].astype(np.float32)
        a3 = alpha_r[:, :, None]
        blended = bgr_r * a3 + roi * (1.0 - a3)
        scene_bgr[py : py + new_h, px : px + new_w] = np.clip(blended, 0, 255).astype(np.uint8)

        xc = (cand_xyxy[0] + cand_xyxy[2]) / 2.0
        yc = (cand_xyxy[1] + cand_xyxy[3]) / 2.0
        bw = cand_xyxy[2] - cand_xyxy[0]
        bh = cand_xyxy[3] - cand_xyxy[1]
        return (class_id, xc, yc, bw, bh)

    return None


def main():
    ensure_dirs()
    stats = defaultdict(Counter)

    # ------------------------------------------------------------------
    # 1. Load and split dataset2 (4,811 real bbox images)
    # ------------------------------------------------------------------
    d2_dir = os.path.join(RAW_DIR, "dataset2", "Images_of_Waste", "YOLO_imgs")
    d2_records = []
    for txt_path in sorted(glob.glob(os.path.join(d2_dir, "*.txt"))):
        stem = os.path.splitext(os.path.basename(txt_path))[0]
        img_path = os.path.join(d2_dir, f"{stem}.jpg")
        if not os.path.exists(img_path):
            continue
        boxes = []
        with open(txt_path, "r", encoding="utf-8") as f:
            for line in f:
                p = line.strip().split()
                if len(p) != 5:
                    continue
                raw_cid = int(p[0])
                if raw_cid not in D2_MAP:
                    continue
                clamped = clamp_yolo_box(float(p[1]), float(p[2]), float(p[3]), float(p[4]))
                if clamped is not None:
                    boxes.append((D2_MAP[raw_cid], *clamped))
        if boxes:
            prefix = re.sub(r"[0-9,._-]+$", "", stem)
            d2_records.append((img_path, boxes, prefix))

    prefixes = [r[2] for r in d2_records]
    d2_train, d2_tmp = train_test_split(
        d2_records, test_size=0.20, random_state=SEED, stratify=prefixes
    )
    tmp_prefixes = [r[2] for r in d2_tmp]
    d2_val, d2_test = train_test_split(
        d2_tmp, test_size=0.50, random_state=SEED, stratify=tmp_prefixes
    )
    print(f"dataset2 split: train={len(d2_train)}, val={len(d2_val)}, test={len(d2_test)}")

    # ------------------------------------------------------------------
    # 2. Load and split project2 (50 real polygon images)
    # ------------------------------------------------------------------
    p2_dir = os.path.join(RAW_DIR, "project2")
    p2_all = []
    for split_folder in ("train", "valid", "test"):
        for lbl_path in sorted(glob.glob(os.path.join(p2_dir, split_folder, "labels", "*.txt"))):
            stem = os.path.splitext(os.path.basename(lbl_path))[0]
            img_path = os.path.join(p2_dir, split_folder, "images", f"{stem}.jpg")
            if not os.path.exists(img_path):
                continue
            boxes = []
            raw_cids = set()
            with open(lbl_path, "r", encoding="utf-8") as f:
                for line in f:
                    p = line.strip().split()
                    if len(p) < 5:
                        continue
                    raw_cid = int(p[0])
                    raw_cids.add(raw_cid)
                    if raw_cid in P2_MAP:
                        b = parse_polygon_to_bbox(p)
                        if b is not None:
                            boxes.append((P2_MAP[raw_cid], *b))
            if boxes:
                p2_all.append((img_path, lbl_path, boxes, raw_cids))

    # Deterministic stratified split ensuring Cardboard (0) & biodegradable (1) appear in train/val/test
    random.Random(SEED).shuffle(p2_all)
    p2_card_bio = [x for x in p2_all if (0 in x[3] or 1 in x[3])]
    p2_other = [x for x in p2_all if not (0 in x[3] or 1 in x[3])]

    p2_val = p2_card_bio[:3] + p2_other[:5]
    p2_test = p2_card_bio[3:6] + p2_other[5:10]
    p2_train = p2_card_bio[6:] + p2_other[10:]
    print(f"project2 split: train={len(p2_train)}, val={len(p2_val)}, test={len(p2_test)}")

    # Extract polygon cutouts ONLY from project2 TRAIN (Cardboard -> 3, biodegradable -> 4)
    p2_cutouts = extract_polygon_cutouts(
        [(x[0], x[1]) for x in p2_train], target_raw_cids={0: 3, 1: 4}
    )
    print(
        f"Extracted project2 train polygon cutouts: cardboard={len(p2_cutouts[3])}, organic={len(p2_cutouts[4])}"
    )

    # ------------------------------------------------------------------
    # 3. Extract clean organic cutouts from dataset1 (TRAIN/O vs TEST/O)
    # ------------------------------------------------------------------
    d1_train_o_paths = sorted(glob.glob(os.path.join(RAW_DIR, "dataset1", "DATASET", "TRAIN", "O", "*")))
    d1_test_o_paths = sorted(glob.glob(os.path.join(RAW_DIR, "dataset1", "DATASET", "TEST", "O", "*")))
    random.Random(SEED).shuffle(d1_train_o_paths)
    random.Random(SEED).shuffle(d1_test_o_paths)

    train_org_cutouts = list(p2_cutouts[4])
    for p in d1_train_o_paths:
        cut = segment_clean_organic_cutout(p)
        if cut is not None:
            train_org_cutouts.append(cut)
        if len(train_org_cutouts) >= 1200:
            break

    test_org_cutouts = []
    for p in d1_test_o_paths:
        cut = segment_clean_organic_cutout(p)
        if cut is not None:
            test_org_cutouts.append(cut)
        if len(test_org_cutouts) >= 320:
            break

    val_org_cutouts = test_org_cutouts[:160]
    test_org_cutouts_eval = test_org_cutouts[160:]
    print(
        f"Segmented organic cutouts: train={len(train_org_cutouts)}, val={len(val_org_cutouts)}, test={len(test_org_cutouts_eval)}"
    )

    # ------------------------------------------------------------------
    # 4. Write val & test pure real images + extract clean split-matched backgrounds
    # ------------------------------------------------------------------
    bg_pools = {"train": [], "val": [], "test": []}

    for split_name, records in [("train", d2_train), ("val", d2_val), ("test", d2_test)]:
        for idx, (img_path, boxes, _) in enumerate(records):
            img = cv2.imread(img_path)
            if img is None:
                continue
            if len(bg_pools[split_name]) < (900 if split_name == "train" else 200):
                bg = extract_largest_bg_patch(img, boxes)
                if bg is not None:
                    bg_pools[split_name].append(bg)

            # For train: augment ~1,200 dataset2 images by pasting 1-2 cardboard/organic items
            out_boxes = list(boxes)
            if split_name == "train" and idx < 1200:
                n_paste = random.choice([1, 1, 2])
                for _ in range(n_paste):
                    # Favor cardboard slightly so class counts balance well
                    if random.random() < 0.55 and p2_cutouts[3]:
                        cut = random.choice(p2_cutouts[3])
                        res = paste_cutout_onto_scene(img, cut, out_boxes, 3)
                    else:
                        cut = random.choice(train_org_cutouts)
                        res = paste_cutout_onto_scene(img, cut, out_boxes, 4)
                    if res is not None:
                        out_boxes.append(res)

            stem = f"d2_{split_name}_{idx:05d}"
            write_yolo_sample(split_name, stem, img, out_boxes)
            for b in out_boxes:
                stats[split_name][CLASSES[b[0]]] += 1

    # Write pure project2 images
    for split_name, records in [("train", p2_train), ("val", p2_val), ("test", p2_test)]:
        for idx, (img_path, _, boxes, _) in enumerate(records):
            img = cv2.imread(img_path)
            if img is None:
                continue
            stem = f"p2_{split_name}_{idx:03d}"
            write_yolo_sample(split_name, stem, img, boxes)
            for b in boxes:
                stats[split_name][CLASSES[b[0]]] += 1

    # ------------------------------------------------------------------
    # 5. Generate multi-object real-background scenes for cardboard & organic
    # ------------------------------------------------------------------
    # Train scenes: ~800 scenes with cardboard + organic (and some mixed)
    for i in range(800):
        bg = random.choice(bg_pools["train"]).copy()
        scene_boxes = []
        n_obj = random.choice([1, 2, 2, 3])
        for j in range(n_obj):
            if i < 400:
                cid = 3 if (j == 0 or random.random() < 0.65) else 4
            else:
                cid = 4 if (j == 0 or random.random() < 0.65) else 3
            cut = random.choice(p2_cutouts[3] if cid == 3 else train_org_cutouts)
            res = paste_cutout_onto_scene(bg, cut, scene_boxes, cid)
            if res is not None:
                scene_boxes.append(res)
        if scene_boxes:
            write_yolo_sample("train", f"comp_train_{i:04d}", bg, scene_boxes)
            for b in scene_boxes:
                stats["train"][CLASSES[b[0]]] += 1

    # Val & Test organic scenes (strictly from TEST/O + val/test backgrounds)
    for split_name, cutouts_pool in [("val", val_org_cutouts), ("test", test_org_cutouts_eval)]:
        for i in range(140):
            bg = random.choice(bg_pools[split_name]).copy()
            scene_boxes = []
            n_obj = random.choice([1, 1, 2])
            for _ in range(n_obj):
                cut = random.choice(cutouts_pool)
                res = paste_cutout_onto_scene(bg, cut, scene_boxes, 4)
                if res is not None:
                    scene_boxes.append(res)
            if scene_boxes:
                write_yolo_sample(split_name, f"org_{split_name}_{i:04d}", bg, scene_boxes)
                for b in scene_boxes:
                    stats[split_name][CLASSES[b[0]]] += 1

    # Write dataset.yaml
    data_yaml = {
        "path": OUT_DIR,
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(CLASSES),
        "names": CLASSES,
    }
    yaml_path = os.path.join(OUT_DIR, "dataset.yaml")
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data_yaml, f, sort_keys=False)

    print("\n=== DATASET BUILD COMPLETE ===")
    for split in ("train", "val", "test"):
        n_imgs = len(os.listdir(os.path.join(OUT_DIR, "images", split)))
        print(f"{split.upper()} ({n_imgs} images): {dict(stats[split])}")


if __name__ == "__main__":
    main()
