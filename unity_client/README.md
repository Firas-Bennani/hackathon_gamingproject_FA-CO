# ReMedina Unity client (copies)

These files are **copies** of the networking part of the game's Core
(`game/Assets/ReMedina/Core` in the game repo, branch `game-integration`). **The game's Core is the source of truth**;
re-copy after any change there (`cp game/Assets/ReMedina/Core/{ReMedinaApi,ReMedinaEvents,Dto,Session}.cs unity_client/`).

| File | What |
|---|---|
| `ReMedinaApi.cs` | `UnityWebRequest` client: `Get`, `PostJson`, `PostImage` (multipart) + typed helpers (`ClassifyWaste`, `CreateBag`, `ReportTask`, `GetProgress`, `GetBossProgress`, `GetRewards`, `Redeem`, `NewWeek`). Timeouts 8 s (20 s for images). Callbacks on the main thread, never throws. `ApiPaths` lists every backend path. |
| `ReMedinaEvents.cs` | Live neighbourhood events: WebSocket `ws://<server>/ws/neighbourhood/<nb>` with a 2 s HTTP polling fallback on `GET /api/v1/admin/ws-events`. |
| `Dto.cs` | `JsonUtility` DTOs (`ClassifyResult`, `PointsResult`, `BagDto`, ...). |
| `Session.cs` | Player state in `PlayerPrefs`; default server URL from `StreamingAssets/remedina_config.json`. |
| `ExampleUsage.cs` | How a scene uses `RM.Api`, `RM.Events`, `PhoneCamera`, `PhoneGps`. |

They also need the rest of Core (`RM.cs` bootstrap, `UiKit.cs` for the offline toast, `PhoneDevices.cs`).

## Offline behaviour (the demo never blocks)
- `ReportTask` / `GetProgress` never call `err`: when the server is unreachable they compute local points
  (+10 per task), show the toast "Offline — saved locally" and call `ok` with `offline = true`.
- `CreateBag` offline returns `{"bag_id":"local-…","offline":true}`.

## WebSocket library
The brief suggested NativeWebSocket (git package). We use `System.Net.WebSockets.ClientWebSocket` instead (built into
.NET, works in the editor, Windows and Android IL2CPP; no package to install). Messages are queued from the receive
thread and raised on the main thread through `RM.Events.OnEvent(type, json)`.

## Android / HTTP
Plain HTTP to the laptop needs `PlayerSettings.insecureHttpOption = AlwaysAllowed` and
`android:usesCleartextTraffic="true"` (both set in the game: `ReMedinaBuild.ApplyPlayerSettings`,
`Assets/Plugins/Android/AndroidManifest.xml`).
