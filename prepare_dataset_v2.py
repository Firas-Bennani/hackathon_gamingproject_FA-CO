"""
Build v2 of the 5-class ReLoop TN YOLO dataset to fix cardboard generalization:
- Merges project2 Cardboard (0) + paper (5) -> class 3 (cardboard) for 3x more real cardboard/paper instances.
- Oversamples real project2 train scenes (10x) so dense multi-object street contexts are well represented.
- Applies perspective warp, sub-crop, and color jitter to cardboard cutouts to prevent logo memorization.
"""

import glob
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
OUT_DIR = os.path.join(BASE_DIR, "datasets", "reloop_5class_v2")

CLASSES = ["pet_plastic", "can", "glass", "cardboard", "organic"]

# Dataset2 mapping: 0=AluCan, 1=Glass, 2=HDPEM, 3=PET
D2_MAP = {0: 1, 1: 2, 2: 0, 3: 0}

# Project2 mapping: 0:Cardboard->3, 1:biodegradable->4, 3:glass->2, 4:metal->1, 5:paper->3, 7:plastic->0
P2_MAP = {0: 3, 1: 4, 3: 2, 4: 1, 5: 3, 7: 0}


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
    H, W = img_bgr.shape[:2]
    best_rect = None
    best_area = 0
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
                if bw < 24 or bh < 24:
                    continue
                mask = np.zeros((H, W), dtype=np.uint8)
                cv2.fillPoly(mask, [pts], 255)
                crop_bgr = img[y : y + bh, x : x + bw]
                crop_mask = mask[y : y + bh, x : x + bw]
                if np.count_nonzero(crop_mask) < 350:
                    continue
                crop_mask = cv2.GaussianBlur(crop_mask, (3, 3), 0)
                rgba = np.dstack([crop_bgr, crop_mask])
                cutouts[target_raw_cids[raw_cid]].append(rgba)
    return cutouts


def segment_clean_organic_cutout(img_path):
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
    if border.mean() < 205 or border.std() > 30:
        return None

    bg_color = np.median(border, axis=0).astype(np.float32)
    diff = np.linalg.norm(img.astype(np.float32) - bg_color, axis=2)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    fg_raw = ((diff > 24) | (hsv[:, :, 1] > 32)).astype(np.uint8) * 255

    inv = cv2.bitwise_not(fg_raw)
    ff_mask = np.zeros((H + 2, W + 2), dtype=np.uint8)
    bg_flood = inv.copy()
    for sx, sy in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]:
        if bg_flood[sy, sx] == 255:
            cv2.floodFill(bg_flood, ff_mask, (sx, sy), 128)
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
    obj_mask = cv2.erode(obj_mask, kernel, iterations=1)
    obj_mask = cv2.GaussianBlur(obj_mask, (5, 5), 0)

    crop_bgr = img[y : y + bh, x : x + bw]
    crop_a = obj_mask[y : y + bh, x : x + bw]
    return np.dstack([crop_bgr, crop_a])


def rotate_and_warp_rgba(rgba, angle_deg, apply_perspective=False):
    h, w = rgba.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    M = cv2.getRotationMatrix2D((cx, cy), angle_deg, 1.0)
    cos = abs(M[0, 0])
    sin = abs(M[0, 1])
    nw = max(1, int(h * sin + w * cos))
    nh = max(1, int(h * cos + w * sin))
    M[0, 2] += (nw / 2.0) - cx
    M[1, 2] += (nh / 2.0) - cy
    warped = cv2.warpAffine(rgba, M, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    if apply_perspective and nw > 20 and nh > 20:
        src = np.float32([[0, 0], [nw, 0], [nw, nh], [0, nh]])
        dx, dy = nw * 0.14, nh * 0.14
        dst = np.float32(
            [
                [random.uniform(0, dx), random.uniform(0, dy)],
                [nw - random.uniform(0, dx), random.uniform(0, dy)],
                [nw - random.uniform(0, dx), nh - random.uniform(0, dy)],
                [random.uniform(0, dx), nh - random.uniform(0, dy)],
            ]
        )
        PM = cv2.getPerspectiveTransform(src, dst)
        warped = cv2.warpPerspective(warped, PM, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    return warped


def paste_cutout_onto_scene(scene_bgr, cutout_rgba, existing_boxes_norm, class_id, max_tries=25):
    H, W = scene_bgr.shape[:2]
    rgba = cutout_rgba.copy()
    if random.random() < 0.5:
        rgba = cv2.flip(rgba, 1)
    if random.random() < 0.35:
        rgba = cv2.flip(rgba, 0)

    # For cardboard cutouts: diversify perspective & color temperature so it doesn't memorize sprites
    is_cb = class_id == 3
    angle = random.uniform(-45.0, 45.0)
    rgba = rotate_and_warp_rgba(rgba, angle, apply_perspective=is_cb and random.random() < 0.6)

    bgr = rgba[:, :, :3].astype(np.float32)
    alpha = rgba[:, :, 3].astype(np.float32) / 255.0
    if is_cb and random.random() < 0.55:
        # Shift toward warm kraft-brown / desaturated tones
        gray = cv2.cvtColor(bgr.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
        kraft = np.stack([gray * 0.72, gray * 0.86, gray * 1.05], axis=2)
        blend_w = random.uniform(0.3, 0.75)
        bgr = bgr * (1.0 - blend_w) + kraft * blend_w

    alpha_gain = random.uniform(0.75, 1.22)
    beta_shift = random.uniform(-18.0, 18.0)
    bgr = np.clip(bgr * alpha_gain + beta_shift, 0, 255)

    scale_min, scale_max = (0.12, 0.36) if is_cb else (0.16, 0.38)
    target_w = int(W * random.uniform(scale_min, scale_max))
    ch, cw = bgr.shape[:2]
    if cw == 0 or ch == 0:
        return None
    scale = target_w / float(cw)
    new_w = max(22, int(cw * scale))
    new_h = max(22, int(ch * scale))
    if new_w >= int(W * 0.65) or new_h >= int(H * 0.65):
        fit = min((W * 0.55) / new_w, (H * 0.55) / new_h)
        new_w = max(22, int(new_w * fit))
        new_h = max(22, int(new_h * fit))

    bgr_r = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    alpha_r = cv2.resize(alpha, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    ys, xs = np.where(alpha_r > 0.25)
    if len(xs) < 35:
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
        if any(box_iou_xyxy(cand_xyxy, eb) > 0.03 for eb in existing_xyxy):
            continue

        sx = min(W - new_w, px + 4)
        sy = min(H - new_h, py + 5)
        shadow_alpha = cv2.GaussianBlur(alpha_r, (9, 9), 0) * 0.25
        roi_s = scene_bgr[sy : sy + new_h, sx : sx + new_w].astype(np.float32)
        scene_bgr[sy : sy + new_h, sx : sx + new_w] = np.clip(
            roi_s * (1.0 - shadow_alpha[:, :, None]), 0, 255
        ).astype(np.uint8)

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

    # 1. dataset2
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
    d2_train, d2_tmp = train_test_split(d2_records, test_size=0.20, random_state=SEED, stratify=prefixes)
    tmp_prefixes = [r[2] for r in d2_tmp]
    d2_val, d2_test = train_test_split(d2_tmp, test_size=0.50, random_state=SEED, stratify=tmp_prefixes)

    # 2. project2 (now with paper->cardboard as well)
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

    random.Random(SEED).shuffle(p2_all)
    p2_card_bio = [x for x in p2_all if (0 in x[3] or 1 in x[3] or 5 in x[3])]
    p2_other = [x for x in p2_all if not (0 in x[3] or 1 in x[3] or 5 in x[3])]
    p2_val = p2_card_bio[:4] + p2_other[:4]
    p2_test = p2_card_bio[4:8] + p2_other[4:8]
    p2_train = p2_card_bio[8:] + p2_other[8:]

    # Extract cutouts from project2 train (Cardboard+paper -> 3, biodegradable -> 4)
    p2_cutouts = extract_polygon_cutouts(
        [(x[0], x[1]) for x in p2_train], target_raw_cids={0: 3, 5: 3, 1: 4}
    )
    print(f"p2 train cutouts: cardboard+paper={len(p2_cutouts[3])}, organic={len(p2_cutouts[4])}")

    # 3. dataset1 organic cutouts
    d1_train_o = sorted(glob.glob(os.path.join(RAW_DIR, "dataset1", "DATASET", "TRAIN", "O", "*")))
    d1_test_o = sorted(glob.glob(os.path.join(RAW_DIR, "dataset1", "DATASET", "TEST", "O", "*")))
    random.Random(SEED).shuffle(d1_train_o)
    random.Random(SEED).shuffle(d1_test_o)

    train_org_cutouts = list(p2_cutouts[4])
    for p in d1_train_o:
        cut = segment_clean_organic_cutout(p)
        if cut is not None:
            train_org_cutouts.append(cut)
        if len(train_org_cutouts) >= 1200:
            break

    test_org_cutouts = []
    for p in d1_test_o:
        cut = segment_clean_organic_cutout(p)
        if cut is not None:
            test_org_cutouts.append(cut)
        if len(test_org_cutouts) >= 320:
            break
    val_org_cutouts = test_org_cutouts[:160]
    test_org_cutouts_eval = test_org_cutouts[160:]

    # 4. Write dataset2 images (+ paste organic/cardboard onto 900 train images)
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

            out_boxes = list(boxes)
            if split_name == "train" and idx < 900:
                n_paste = random.choice([1, 1, 2])
                for _ in range(n_paste):
                    if random.random() < 0.45 and p2_cutouts[3]:
                        cut = random.choice(p2_cutouts[3])
                        res = paste_cutout_onto_scene(img, cut, out_boxes, 3)
                    else:
                        cut = random.choice(train_org_cutouts)
                        res = paste_cutout_onto_scene(img, cut, out_boxes, 4)
                    if res is not None:
                        out_boxes.append(res)

            write_yolo_sample(split_name, f"d2_{split_name}_{idx:05d}", img, out_boxes)
            for b in out_boxes:
                stats[split_name][CLASSES[b[0]]] += 1

    # 5. Write project2 (oversample train 10x with flips/brightness variations!)
    for idx, (img_path, _, boxes, _) in enumerate(p2_train):
        img = cv2.imread(img_path)
        if img is None:
            continue
        for rep in range(10):
            aug = img.copy()
            aug_boxes = list(boxes)
            if rep % 2 == 1:
                aug = cv2.flip(aug, 1)
                aug_boxes = [(c, 1.0 - xc, yc, w, h) for c, xc, yc, w, h in aug_boxes]
            if rep >= 2:
                gain = random.uniform(0.85, 1.18)
                beta = random.uniform(-12, 12)
                aug = np.clip(aug.astype(np.float32) * gain + beta, 0, 255).astype(np.uint8)
            write_yolo_sample("train", f"p2_train_{idx:03d}_r{rep}", aug, aug_boxes)
            for b in aug_boxes:
                stats["train"][CLASSES[b[0]]] += 1

    for split_name, records in [("val", p2_val), ("test", p2_test)]:
        for idx, (img_path, _, boxes, _) in enumerate(records):
            img = cv2.imread(img_path)
            if img is None:
                continue
            write_yolo_sample(split_name, f"p2_{split_name}_{idx:03d}", img, boxes)
            for b in boxes:
                stats[split_name][CLASSES[b[0]]] += 1

    # 6. Dedicated composite scenes
    for i in range(650):
        bg = random.choice(bg_pools["train"]).copy()
        scene_boxes = []
        n_obj = random.choice([1, 2, 2, 3])
        for j in range(n_obj):
            cid = 3 if (i < 300 and (j == 0 or random.random() < 0.6)) else 4
            cut = random.choice(p2_cutouts[3] if cid == 3 else train_org_cutouts)
            res = paste_cutout_onto_scene(bg, cut, scene_boxes, cid)
            if res is not None:
                scene_boxes.append(res)
        if scene_boxes:
            write_yolo_sample("train", f"comp_train_{i:04d}", bg, scene_boxes)
            for b in scene_boxes:
                stats["train"][CLASSES[b[0]]] += 1

    for split_name, cutouts_pool in [("val", val_org_cutouts), ("test", test_org_cutouts_eval)]:
        for i in range(140):
            bg = random.choice(bg_pools[split_name]).copy()
            scene_boxes = []
            for _ in range(random.choice([1, 1, 2])):
                cut = random.choice(cutouts_pool)
                res = paste_cutout_onto_scene(bg, cut, scene_boxes, 4)
                if res is not None:
                    scene_boxes.append(res)
            if scene_boxes:
                write_yolo_sample(split_name, f"org_{split_name}_{i:04d}", bg, scene_boxes)
                for b in scene_boxes:
                    stats[split_name][CLASSES[b[0]]] += 1

    data_yaml = {
        "path": OUT_DIR,
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(CLASSES),
        "names": CLASSES,
    }
    with open(os.path.join(OUT_DIR, "dataset.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump(data_yaml, f, sort_keys=False)

    print("\n=== V2 DATASET BUILD COMPLETE ===")
    for split in ("train", "val", "test"):
        n_imgs = len(os.listdir(os.path.join(OUT_DIR, "images", split)))
        print(f"{split.upper()} ({n_imgs} images): {dict(stats[split])}")


if __name__ == "__main__":
    main()
