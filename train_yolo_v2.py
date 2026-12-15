"""
Fine-tune YOLO11s v2 from v1 best.pt on the improved reloop_5class_v2 dataset
to generalize cardboard alongside pet_plastic, can, glass, and organic.
"""

import os
import torch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("YOLO_CONFIG_DIR", os.path.join(BASE_DIR, ".ultralytics"))

from ultralytics import YOLO

DATA_YAML = os.path.join(BASE_DIR, "datasets", "reloop_5class_v2", "dataset.yaml")
PROJECT_DIR = os.path.join(BASE_DIR, "runs")
V1_BEST = os.path.join(PROJECT_DIR, "reloop_yolo11s_v1", "weights", "best.pt")


def main():
    print("PyTorch:", torch.__version__, "CUDA:", torch.cuda.is_available())
    model = YOLO(V1_BEST)

    results = model.train(
        data=DATA_YAML,
        epochs=20,
        patience=10,
        imgsz=640,
        batch=16,
        device=0 if torch.cuda.is_available() else "cpu",
        workers=4,
        amp=True,
        cache=False,
        project=PROJECT_DIR,
        name="reloop_yolo11s_v2",
        exist_ok=True,
        optimizer="AdamW",
        lr0=0.0006,
        lrf=0.01,
        cos_lr=True,
        weight_decay=0.0005,
        warmup_epochs=1.5,
        box=7.5,
        cls=0.8,
        dfl=1.5,
        mosaic=0.85,
        close_mosaic=5,
        mixup=0.10,
        copy_paste=0.20,
        degrees=15.0,
        translate=0.10,
        scale=0.50,
        shear=2.0,
        perspective=0.0002,
        fliplr=0.50,
        flipud=0.15,
        hsv_h=0.02,
        hsv_s=0.65,
        hsv_v=0.45,
        erasing=0.20,
        plots=True,
        save=True,
        val=True,
        seed=42,
    )
    print("v2 Training complete! Save dir:", results.save_dir)


if __name__ == "__main__":
    main()
