<!-- ReMedina: submission notice added on top; the original README follows unchanged -->
> **Everything is submitted on GitHub, on this branch `integration`:** Unity game (`game/`, start with `Assets/ReMedina/Scenes/S1_RoleSelect.unity`), backend, Rafiq, n8n, collaborator platform (`dashboard/`), docs and the submission folder (`submission/GDD.md`, `DEMO_SCRIPT.md`, `CHECKLIST.md`).

# ReLoop TN — Détection de déchets YOLO11s (5 classes)

Classes détectées :
- `0`: `pet_plastic` → **Plastikor** (Plastique PET / HDPE)
- `1`: `can` → **Canetor** (Canette / Métal)
- `2`: `glass` → **Verrax** (Verre)
- `3`: `cardboard` → **Kartonix** (Carton / Papier)
- `4`: `organic` → **Organox** (Déchet organique)

## Modèles exportés
- `models/reloop_yolo11s.onnx` (ONNX opset 13, 640x640, mobile / UE5 / CPU)
- `models/reloop_yolo11s_best.pt` (PyTorch CUDA / GPU)
- `models/evaluation_report.json` (métriques complètes `val` & `test`)

## Exécution rapide (depuis ce dossier)

```powershell
cd C:\Users\Admin\Desktop\Gaming_Hack\reloop_yolo
```

### 1. Avec le script ONNX (`infer_demo.py`)

```powershell
# Une image test (affichage fenêtre + JSON)
.\.venv\Scripts\python.exe infer_demo.py --source "datasets\reloop_5class_v2\images\test\d2_test_00002.jpg" --conf 0.30 --show

# Une image test avec sauvegarde
.\.venv\Scripts\python.exe infer_demo.py --source "C:\chemin\image.jpg" --conf 0.30 --save "resultat.jpg" --show

# Un dossier complet d'images test
.\.venv\Scripts\python.exe infer_demo.py --source "C:\chemin\dossier_images" --conf 0.30 --save "C:\chemin\dossier_sortie"

# Caméra PC en direct (webcam 0 ; appuyez sur 'q' ou 'Echap' pour quitter)
.\.venv\Scripts\python.exe infer_demo.py --source 0 --conf 0.30

# Fichier vidéo (.mp4, .avi, .mov)
.\.venv\Scripts\python.exe infer_demo.py --source "C:\chemin\video.mp4" --conf 0.30 --save "video_annotee.mp4" --show
```

### 2. Avec Ultralytics CLI sur GPU RTX 3050 (`.pt`)

```powershell
# Image ou dossier d'images
.\.venv\Scripts\yolo.exe predict model="models\reloop_yolo11s_best.pt" source="C:\chemin\image_ou_dossier" imgsz=640 conf=0.30 device=0 show=True save=True

# Caméra PC en direct
.\.venv\Scripts\yolo.exe predict model="models\reloop_yolo11s_best.pt" source=0 imgsz=640 conf=0.30 device=0 show=True

# Fichier vidéo
.\.venv\Scripts\yolo.exe predict model="models\reloop_yolo11s_best.pt" source="C:\chemin\video.mp4" imgsz=640 conf=0.30 device=0 show=True save=True
```
