using System;
using Unity.Scripting.LifecycleManagement;

namespace ReLoopTN.Contracts
{
    /// <summary>
    /// Central decoupled event bus connecting Dev 1 world systems with Dev 2 NPCs, Pollueurs, UI, and Audio.
    /// </summary>
    [AutoStaticsCleanup]
    public static partial class GameEvents
    {
        public static event Action<WasteType, UnityEngine.Vector3> OnWasteCollected;
        public static event Action<WasteScanResult> OnWasteScanned;
        public static event Action<WasteType, bool> OnSortCompleted;
        public static event Action<MissionBreakdown> OnHandoverConfirmed;
        public static event Action<float, RestorationState> OnRestorationChanged;
        public static event Action<HeatLevel> OnHeatLevelChanged;
        public static event Action<int, int> OnPointsChanged; // totalPoints, delta
        public static event Action<PlayerRank> OnRankChanged;
        public static event Action<CitizenCharacterId> OnCitizenSelected;
        public static event Action<IInteractable> OnInteractableFocused;

        public static void RaiseWasteCollected(WasteType type, UnityEngine.Vector3 worldPos) => OnWasteCollected?.Invoke(type, worldPos);
        public static void RaiseWasteScanned(WasteScanResult result) => OnWasteScanned?.Invoke(result);
        public static void RaiseSortCompleted(WasteType type, bool success) => OnSortCompleted?.Invoke(type, success);
        public static void RaiseHandoverConfirmed(MissionBreakdown breakdown) => OnHandoverConfirmed?.Invoke(breakdown);
        public static void RaiseRestorationChanged(float progress, RestorationState state) => OnRestorationChanged?.Invoke(progress, state);
        public static void RaiseHeatLevelChanged(HeatLevel level) => OnHeatLevelChanged?.Invoke(level);
        public static void RaisePointsChanged(int totalPoints, int delta) => OnPointsChanged?.Invoke(totalPoints, delta);
        public static void RaiseRankChanged(PlayerRank rank) => OnRankChanged?.Invoke(rank);
        public static void RaiseCitizenSelected(CitizenCharacterId id) => OnCitizenSelected?.Invoke(id);
        public static void RaiseInteractableFocused(IInteractable target) => OnInteractableFocused?.Invoke(target);
    }
}
