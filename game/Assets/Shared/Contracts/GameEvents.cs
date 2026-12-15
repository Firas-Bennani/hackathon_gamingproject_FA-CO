using System;
using Unity.Scripting.LifecycleManagement;

namespace ReLoopTN.Shared
{
    /// <summary>
    /// Decoupled event bus shared between Dev 1 (World/Player) and Dev 2 (Characters/Enemies/UI/Audio).
    /// </summary>
    [AutoStaticsCleanup]
    public static partial class GameEvents
    {
        public static event Action<WasteScanResult> OnWasteScanned;
        public static event Action<WasteType, bool, int> OnWasteSorted;
        public static event Action<WasteType> OnPollueurSpawned;
        public static event Action<string> OnPollueurDefeated;
        public static event Action<RestorationSnapshot> OnRestorationUpdated;
        public static event Action<HandoverMission> OnMissionCreated;
        public static event Action<HandoverMission> OnMissionCompleted;
        public static event Action<bool> OnHeatwaveStateChanged;
        public static event Action<string> OnWorkerRestRequested;
        public static event Action<int> OnCitizenPointsAwarded;
        public static event Action<string> OnCitizenLevelUp;

        public static void RaiseWasteScanned(WasteScanResult result) => OnWasteScanned?.Invoke(result);
        public static void RaiseWasteSorted(WasteType type, bool isCorrect, int deltaPoints) => OnWasteSorted?.Invoke(type, isCorrect, deltaPoints);
        public static void RaisePollueurSpawned(WasteType material) => OnPollueurSpawned?.Invoke(material);
        public static void RaisePollueurDefeated(string enemyId) => OnPollueurDefeated?.Invoke(enemyId);
        public static void RaiseRestorationUpdated(RestorationSnapshot snapshot) => OnRestorationUpdated?.Invoke(snapshot);
        public static void RaiseMissionCreated(HandoverMission mission) => OnMissionCreated?.Invoke(mission);
        public static void RaiseMissionCompleted(HandoverMission mission) => OnMissionCompleted?.Invoke(mission);
        public static void RaiseHeatwaveStateChanged(bool isActive) => OnHeatwaveStateChanged?.Invoke(isActive);
        public static void RaiseWorkerRestRequested(string workerId) => OnWorkerRestRequested?.Invoke(workerId);
        public static void RaiseCitizenPointsAwarded(int points) => OnCitizenPointsAwarded?.Invoke(points);
        public static void RaiseCitizenLevelUp(string newTitle) => OnCitizenLevelUp?.Invoke(newTitle);
    }
}
