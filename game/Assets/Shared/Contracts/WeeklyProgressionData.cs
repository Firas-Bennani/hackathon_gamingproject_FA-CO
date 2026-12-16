using System;

namespace ReLoopTN.Shared
{
    public enum DailyMissionStage
    {
        GoToMapSpotInGame = 0,
        FindAndPhotoGpsInRealLife = 1,
        ReturnAndSortInGame = 2,
        CompletedForToday = 3
    }

    [Serializable]
    public struct WeeklyProgressionState
    {
        public int CurrentDay;          // 1..7
        public int MissedDays;          // Increases Boss power
        public int IndividualPoints;
        public float CollectiveNeighborhoodScore; // 0..100
        public float VirtualWalletTnd;
        public float BossPowerMultiplier; // 1.0 + MissedDays * 0.25f
        public int GearSwordLevel;
        public int GearArmorLevel;
        public int GearToolLevel;
        public int GearShieldLevel;
        public int GearBlasterLevel;
        public int GearBombLevel;
        public int GearBoostLevel;
    }
}
