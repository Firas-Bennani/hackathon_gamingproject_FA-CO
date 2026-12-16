# ReLoop TN — Dev 1 Deliverables & Integration Notes

## 1. Scenes Owned by Dev 1
- `Assets/ReLoopTN/Scenes/MedinaStreet.unity` — Main Tunisian medina street, side market alley, public plaza, lighting, Volumes, `ShadeZones`, `WasteSpawnSystem`, `HandoverZones`, `MedinaEnvironmentController`, `CharacterSelectionManager`, and `Dev1HudAndDemoUI`.
- `Assets/ReLoopTN/Scenes/PlayerTesting.unity` — Lightweight test courtyard for citizen movement, animations, and interaction testing.

*(Note: `Assets/Scenes/SampleScene.unity` and `Assets/Settings/*` were preserved untouched.)*

## 2. Shared Contracts (`Assets/ReLoopTN/Scripts/Contracts/`)
Dev 2 should reference these directly (and replace the mock implementations during final integration):
- `WasteType` (`PET`, `Aluminium`, `Glass`, `Cardboard`, `Organic`)
- `RestorationState` (`Polluted`, `Recovering`, `Restored`), `PlayerRank`, `HeatLevel`, `CitizenCharacterId`, `HandoverOption`
- `IInteractable` (`PromptText`, `InteractionTransform`, `CanInteract`, `Interact(GameObject)`)
- `IWasteScannerService` (currently mocked by `MockWasteScannerService` in `WasteSpawnSystem`)
- `IRafiqMissionService` (currently mocked by `MockRafiqMissionService` in `HandoverLocation` and `HeatwaveWorldController`)
- `GameEvents` static event bus:
  - `OnWasteCollected(WasteType, Vector3)`
  - `OnWasteScanned(WasteScanResult)`
  - `OnSortCompleted(WasteType, bool)`
  - `OnHandoverConfirmed(MissionBreakdown)`
  - `OnRestorationChanged(float progress01, RestorationState)`
  - `OnHeatLevelChanged(HeatLevel)`
  - `OnPointsChanged(int total, int delta)`
  - `OnRankChanged(PlayerRank)`
  - `OnCitizenSelected(CitizenCharacterId)`
  - `OnInteractableFocused(IInteractable)`

## 3. How Dev 2 Integrates Props, NPCs, Pollueurs & UI
1. **Props & Foliage**: Drop Dev 2's pollution clutter under `MedinaEnvironment/PollutedPropsRoot`, restored decor under `MedinaEnvironment/RestoredPropsRoot`, and trees/plants under `MedinaEnvironment/VegetationRoot` — `MedinaEnvironmentController` automatically hides/scales them based on `restorationProgress` (`0..1`).
2. **Micro-Point & Workers**:
   - Place `MicroPoint.prefab` at `HandoverZones/Handover_MicroPointZone` (which already carries `HandoverLocation`).
   - Worker NPCs can call `HeatwaveWorldController.TryGetNearestSafeShadePosition(pos, out safePos, out zoneName)` or `ShadeZone.FindNearest(pos)` when `GameEvents.OnHeatLevelChanged` fires `HeatLevel.Dangerous` / `Extreme`.
3. **Pollueurs & Sorting Mini-Game**: Subscribe to `GameEvents.OnWasteScanned` to spawn the matching Pollueur (`WasteType.GetPollueurName()`) and open the 3-second swipe sorting UI.
4. **HUD & Menus**: Replace or extend `Dev1HudAndDemoUI` once Dev 2's full UI prefabs and Audio Manager are merged.
