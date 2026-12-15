using System;

namespace ReLoopTN.Shared
{
    [Serializable]
    public struct PriceBreakdown
    {
        public float TotalAmountTnd;
        public float WorkerSharePercent;           // 80%
        public float SocialProtectionPercent;      // 5%
        public float EquipmentSafetyPercent;       // 3%
        public float PlatformSharePercent;         // 12%

        public static PriceBreakdown CreateDefault(float totalTnd) => new PriceBreakdown
        {
            TotalAmountTnd = totalTnd,
            WorkerSharePercent = 80f,
            SocialProtectionPercent = 5f,
            EquipmentSafetyPercent = 3f,
            PlatformSharePercent = 12f
        };
    }

    [Serializable]
    public struct WorkerProfile
    {
        public string WorkerId;
        public string DisplayName;
        public string ZoneName;
        public string QrBadgeCode;
        public bool IsInShadeSafeZone;
    }

    [Serializable]
    public struct HandoverMission
    {
        public string MissionId;
        public WorkerProfile AssignedWorker;
        public WasteType WasteCategory;
        public float EstimatedWeightKg;
        public bool IsMicroPointHandover;
        public PriceBreakdown Breakdown;
        public bool IsCompleted;
    }

    /// <summary>
    /// Contract for Rafiq worker handover, QR validation, and safety/rest flow (mocked locally until backend integration).
    /// </summary>
    public interface IRafiqMissionService
    {
        WorkerProfile[] GetAvailableWorkers();
        HandoverMission CreateMission(string workerId, WasteType wasteType, float weightKg, bool useMicroPoint);
        bool ValidateQrCode(string missionId, string qrCode);
        void RequestWorkerRest(string workerId, string reason);
    }
}
