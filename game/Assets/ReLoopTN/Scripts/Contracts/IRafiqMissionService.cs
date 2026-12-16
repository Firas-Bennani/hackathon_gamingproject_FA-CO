using System;

namespace ReLoopTN.Contracts
{
    [Serializable]
    public struct MissionBreakdown
    {
        public string MissionId;
        public WasteType WasteType;
        public HandoverOption HandoverOption;
        public string WorkerName;
        public float TotalValueTnd;
        public float WorkerSharePercent;     // 80%
        public float SocialFundPercent;      // 5%
        public float EquipmentFundPercent;   // 3%
        public float PlatformFeePercent;     // 12%
        public string DarijaSummary;
    }

    /// <summary>
    /// Contract for Rafiq AI copilot & mission validation (mocked locally, connected to FastAPI/n8n in orchestration).
    /// </summary>
    public interface IRafiqMissionService
    {
        void RequestHandover(WasteType wasteType, HandoverOption option, Action<MissionBreakdown> onConfirmed);
        void NotifyHeatLevelChanged(HeatLevel heatLevel);
    }
}
