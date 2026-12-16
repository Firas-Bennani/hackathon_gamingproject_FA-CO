# ReLoop TN — Unity 6 Game (`MedinaStreet.unity`)

Eco-adventure 3D game set in the Tunis Medina (Bab El Bhar gateway, Sidi Bou Said blue doors, Sabat arches, Rond-Point, Mosque courtyard, and twin interactive Recycling Centers), built on **Unity 6 (`6000.7.0f1`)** with **URP**.

## Key Implemented Features
- **Tunisian Medina & Restoration World (`MedinaEnvironmentController`)**: Transitions dynamically from polluted fog/trash piles to a restored, vibrant Medina (palm trees, olive planters, clean cobblestones, upgraded twin Recycling Micro-Points).
- **Scene 0 — AAA 3D Hero Showcase (`ProfileAndIntroUI`)**: Choose Citizen (Male/Female) or Barbecha Worker (Male/Female) on an interactive 3D pedestal showcase, plus Partner/Collaborator portal.
- **Scene 1 — Intro Cinematic**: Town pollution & coastal overview -> smartphone notification -> 15s ReLoop TN campaign spot.
- **Scene 2 — Live YOLO11s ONNX Scanner (`YoloOnnxDetector` + `ScannerAndSortingUI`)**: Runs the trained `reloop_yolo11s.onnx` model (`com.unity.ai.inference`) on Webcam, 3D Scene capture, or sample photos to classify 5 waste categories (`pet_plastic`, `can`, `glass`, `cardboard`, `organic`), record Photo + GPS proof, and play the 3-second Darija/French sorting challenge.
- **Scene 3 & 4 — Anti-Littering Challenge, Pollueurs & Weekly Boss (`PollueurEnemy`, `BarbechaWorkerAI`)**: Timed zone defense, Barbecha worker handovers with transparent TND payout breakdown, heatwave/shade safety mechanics, and the Plastic Monster weekly boss fight.
- **Scene 5 — Partner Rewards & Progression (`Dev2GameplayHUD`, `AvatarCardUI`)**: Individual XP/TND progression, neighborhood restoration tracking, partner telecom/voucher redemptions, and tactical HUD.

## Opening in Unity
Open `game/` in Unity `6000.7.0f1` and load `Assets/ReLoopTN/Scenes/MedinaStreet.unity`.
*(Note: Unreferenced 4K raw TGA maps from `FloorsAndWalls_Vol_5` and `.unitypackage` archives > 100 MB are omitted from git to stay within GitHub limits.)*
