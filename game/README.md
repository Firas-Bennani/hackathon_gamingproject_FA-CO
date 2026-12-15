# ReLoop TN — Unity Game (`game/`)

**Engine:** Unity 6 (`6000.7.0f1`) — Universal Render Pipeline (URP)  
**Target Platforms:** PC (Development) & Android (Mobile)  
**Scope:** Dev 2 Characters, Civilian NPCs, Pollueurs & Plastic Monster Boss, 68m Medina Avenue, Recycling Micro-Point, Modern Mobile HUD, Game Start Screen, Tactical Avatar Card, and Interactive 3D Strategic Map.

## Opening in Unity
1. Open the `game/` directory as a Unity project with Unity `6000.7.0f1`.
2. Open the main playable Dev 2 scene:
   - `Assets/Dev2/Scenes/PollueursTesting.unity`
3. Press **Play**:
   - **Game Start Screen:** `START GAME` (Profile selection & 4-step Intro), `CONTINUER` (if saved), `OPTIONS`, `QUITTER`.
   - **Controls:** Touch Joystick / `WASD`, drag/swipe to rotate camera, `[C]` toggle Collector POV / Strategy Orbit, `[E]` / `RAMASSER` / `ATTAQUER`, `[R]` Rally Barbecha workers against Boss, `[P]` Tactical Avatar Card (also auto-opens on enemy defeat), `[M]` Full 3D Strategic Map, `[I]` Inventory.

## Architecture & Integration Contracts
Shared interfaces prepared under `Assets/Shared/Contracts/` for external AI/backend & Dev 1 integration:
- `WasteType.cs`, `RestorationState.cs`, `WeeklyProgressionData.cs`
- `IInteractable.cs`, `IWasteScannerService.cs`, `IRafiqMissionService.cs`, `IRealWorldValidationService.cs`
- `GameEvents.cs`
