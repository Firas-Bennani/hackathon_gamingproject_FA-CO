"""
Train and tune YOLO11s on the unified 5-class ReLoop TN waste dataset.
Tuned for RTX 3050 (6 GB VRAM) and mobile/phone camera deployment (ONNX).
"""

import os
import torch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("YOLO_CONFIG_DIR", os.path.join(BASE_DIR, ".ultralytics"))

from ultralytics import YOLO

DATA_YAML = os.path.join(BASE_DIR, "datasets", "reloop_5class", "dataset.yaml")
PROJECT_DIR = os.path.join(BASE_DIR, "runs")
BASE_WEIGHTS = os.path.join(BASE_DIR, "yolo11s.pt")


def main():
    print("PyTorch:", torch.__version__)
    print("CUDA available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        print("GPU:", torch.cuda.get_device_name(0))

    model = YOLO(BASE_WEIGHTS)

    results = model.train(
        data=DATA_YAML,
        epochs=50,
        patience=12,
        imgsz=640,
        batch=16,
        device=0 if torch.cuda.is_available() else "cpu",
        workers=4,
        amp=True,
        cache=False,
        project=PROJECT_DIR,
        name="reloop_yolo11s_v1",
        exist_ok=True,
        # Optimizer & LR schedule tuned for multi-source waste detection
        optimizer="AdamW",
        lr0=0.0015,
        lrf=0.01,
        cos_lr=True,
        weight_decay=0.0005,
        warmup_epochs=3.0,
        # Loss weights (slightly higher cls weight for crisp 5-class separation)
        box=7.5,
        cls=0.7,
        dfl=1.5,
        # Augmentations for handheld phone camera / crushed & dirty waste
        mosaic=1.0,
        close_mosaic=8,
        mixup=0.10,
        copy_paste=0.15,
        degrees=15.0,
        translate=0.10,
        scale=0.50,
        shear=2.0,
        perspective=0.0002,
        fliplr=0.50,
        flipud=0.15,
        hsv_h=0.018,
        hsv_s=0.60,
        hsv_v=0.45,
        erasing=0.20,
        plots=True,
        save=True,
        val=True,
        seed=42,
    )
    print("Training complete! Save dir:", results.save_dir)


if __name__ == "__main__":
    main()
