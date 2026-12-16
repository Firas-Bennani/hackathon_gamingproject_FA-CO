# ReMedina game — status (16 Dec, end of the game sprint)

Unity 6.7 LTS (6000.7.0f1, URP), project `game/` in the game repo (branch `game-integration`).
Scenes: `S1_RoleSelect → S2_Intro → S3_Neighbourhood → S4_Villain → S5_Boss → S6_Victory → S7_Rewards → (New week) S3`,
`S1 → Worker → W_WorkerMode`, `S1 → Collaborator → <server>/dashboard/`. Amal's scenes stay in the build after them.

## Tested in play mode (editor, backend at http://127.0.0.1:8000, game view 1920x1080 and 2400x1080)
| Scene | What was checked | Result |
|---|---|---|
| Core | auto-boot on any scene, music loop, SOUND ON/OFF (saved), settings gear: server URL field, *Test connection* (`GET /health`) | OK |
| Core | WebSocket `ws://…/ws/neighbourhood/bab-souika` connects; polling fallback on `/api/v1/admin/ws-events` | WS OK (polling path written, not forced in test) |
| S1 | role cards (citizen / worker / collaborator) | OK — `screenshots/S1_RoleSelect.jpg` |
| S2 | intro cinematic + skip | OK — `S2_Intro.jpg` |
| S3 | T1 camera (editor = sample photo) → `/vision/classify` = `pet`, status `sure`; T2 selfie + GPS (demo coords) → `/scans` + `/bags` online; HUD "You / Bab Souika" points | OK — `S3_*.jpg`; T3 walk / T4 bin tested by game-scenes-1 |
| S4 | intro, joystick walk (legs + arms swing via Amal's AC_CitizenPlayer clips) | OK — `S4_*.jpg`; full fight tested by game-scenes-2 |
| S5 | shop + boss weakening read from `/neighbourhoods/bab-souika` | OK — `S5_Boss.jpg` |
| S6 | restored medina, people, birds | OK — `S6_Victory.jpg` |
| S7 | rewards catalogue from `/rewards`, redeem 1 GB data (100 pts) for seed persona `cit-yasmine` → `DEMO-…` code | OK — `S7_Rewards.jpg` (backend demo reset afterwards) |
| W | female worker avatar, Amal's sorting mini-game, +10 pts | OK — `W_WorkerMode.jpg` |
| Phone aspect | S3 at 2400x1080: HUD, mission panel, joystick, TopBar all readable / not overlapping | OK — `S3_phone_2400x1080.jpg` |

Offline: with the server down every call returns quickly to the scene (8 s timeout, 20 s for images); task points are
kept locally with the toast "Offline — saved locally"; the demo never blocks.

## Builds
- Windows: `builds/Windows/ReMedina.exe` (repo root, git-ignored) — `ReMedinaBuild.BuildWindows` (menu ReMedina/Build Windows).
- Android: NOT built here (no Android Build Support in this Unity). Everything is prepared: `Assets/Plugins/Android/AndroidManifest.xml`
  (INTERNET, CAMERA, FINE/COARSE LOCATION, `usesCleartextTraffic=true`, sensorLandscape), `PlayerSettings.insecureHttpOption = AlwaysAllowed`,
  product `ReMedina`, id `com.remedina.game`, IL2CPP, ARM64, min SDK 26 (Unity 6.7 does not accept 24), landscape left/right only.
  1. Unity Hub → Installs → 6000.7.0f1 → *Add modules* → tick **Android Build Support** with its sub-items
     **OpenJDK** and **Android SDK & NDK Tools**.
  2. `"C:/Program Files/Unity/Hub/Editor/6000.7.0f1/Editor/Unity.exe" -batchmode -quit -projectPath C:/ReMedina/repo/game -executeMethod ReMedinaBuild.BuildAndroid -logFile C:/ReMedina/repo/builds/android_build.log`
     (close the editor first) → `builds/ReMedina.apk`.
  3. Phone and laptop on the same Wi-Fi; uvicorn with `--host 0.0.0.0`; firewall TCP 8000 allowed. Default server URL in the APK =
     `StreamingAssets/remedina_config.json` (`http://192.168.100.3:8000`); change it in game with the gear button.

## Still to test on a device
- Real camera (`WebCamTexture`, back camera for the waste, front camera for the selfie; preview rotation) and permission prompts.
- Real GPS (`Input.location`) — falls back to Bab Souika demo coordinates after 8 s.
- HTTP to the laptop over Wi-Fi (cleartext), WebSocket over Wi-Fi.
- Touch: joystick + camera look pad, big buttons, performance of the MedinaStreet copies (S3/S4/W are heavy; in the editor
  they ran slowly while the editor was in the background).

## Known issues / notes
- Static Dev2 GLB characters (NPCs, Amal's Dev2 workers, Pollueurs) are single meshes without a skeleton: they get
  procedural motion (bob, weight shift, breathing, turn banking via Amal's ProceduralCharacterMotion driven by real speed),
  not limb swing. Player and worker avatars (RM_Citizen_*/RM_Worker_*, variants of Amal's ReLoopTN citizens) walk with
  arms/legs swinging (Idle/Walk/Run clips).
- The female avatars use a simple sphere headscarf (primitive), no dedicated female model existed apart from Amal's.
- The backend has no "task" endpoint: game task points (+10) are local; backend credited points (bags confirmed by a
  worker) are added to the player wallet on each scene load.
- S1 background art reads "ReMadina" (image from Amal's assets), not "ReMedina".
- Pressing *New week* against the live backend resets the boss: call `POST /api/v1/admin/demo/reset` before the demo.
