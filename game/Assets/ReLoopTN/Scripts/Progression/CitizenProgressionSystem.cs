using System;
using ReLoopTN.Contracts;
using ReLoopTN.Environment;
using UnityEngine;

namespace ReLoopTN.Progression
{
    [Serializable]
    public struct SevenDayStreakData
    {
        public int consecutiveDays;
        public bool[] completedDays; // Length 7

        public static SevenDayStreakData CreateDefault()
        {
            var data = new SevenDayStreakData
            {
                consecutiveDays = 1,
                completedDays = new bool[7]
            };
            data.completedDays[0] = true;
            return data;
        }
    }

    /// <summary>
    /// Tracks Citizen Points, Player Ranks (Apprentice -> Guardian of the Medina),
    /// 7-day sorting streak, household daily points cap, and neighbourhood restoration %.
    /// </summary>
    public class CitizenProgressionSystem : MonoBehaviour
    {
        [Header("Progression Rules (from ReLoop TN Dossier)")]
        [SerializeField] private int basePointsPerObject = 10;
        [SerializeField] private int householdDailyPointsCap = 120;
        [SerializeField] private int sevenDayStreakBonus = 50;

        [Header("Live State")]
        [SerializeField] private int totalPoints;
        [SerializeField] private int pointsEarnedToday;
        [SerializeField] private PlayerRank currentRank = PlayerRank.Apprentice;
        [SerializeField] private SevenDayStreakData streakData = SevenDayStreakData.CreateDefault();
        [SerializeField] private float restorationPercent;

        public int TotalPoints => totalPoints;
        public int PointsEarnedToday => pointsEarnedToday;
        public int HouseholdDailyCap => householdDailyPointsCap;
        public PlayerRank CurrentRank => currentRank;
        public SevenDayStreakData StreakData => streakData;
        public float RestorationPercent => restorationPercent;

        private void OnEnable()
        {
            GameEvents.OnRestorationChanged += HandleRestorationChanged;
        }

        private void OnDisable()
        {
            GameEvents.OnRestorationChanged -= HandleRestorationChanged;
        }

        private void HandleRestorationChanged(float normalized, RestorationState state)
        {
            restorationPercent = Mathf.Clamp(normalized * 100f, 0f, 100f);
        }

        public int RecordHandoverPoints(HandoverOption option, bool cleanSortedQuality)
        {
            float mult = option == HandoverOption.BarbechaPickup ? 1.5f : 1.2f;
            if (cleanSortedQuality)
                mult += 0.2f;

            int rawPoints = Mathf.RoundToInt(basePointsPerObject * mult);
            return AwardPoints(rawPoints);
        }

        public int AwardPoints(int requestedPoints)
        {
            if (requestedPoints <= 0)
                return 0;

            int remainingDaily = Mathf.Max(0, householdDailyPointsCap - pointsEarnedToday);
            int granted = Mathf.Min(requestedPoints, remainingDaily);
            if (granted <= 0)
                return 0;

            totalPoints += granted;
            pointsEarnedToday += granted;
            GameEvents.RaisePointsChanged(totalPoints, granted);

            PlayerRank nextRank = CalculateRank(totalPoints);
            if (nextRank != currentRank)
            {
                currentRank = nextRank;
                GameEvents.RaiseRankChanged(currentRank);
            }

            return granted;
        }

        public void AdvanceStreakDay()
        {
            if (streakData.completedDays == null || streakData.completedDays.Length != 7)
                streakData = SevenDayStreakData.CreateDefault();

            int idx = Mathf.Clamp(streakData.consecutiveDays, 0, 6);
            streakData.completedDays[idx] = true;
            streakData.consecutiveDays = Mathf.Min(7, streakData.consecutiveDays + 1);

            if (streakData.consecutiveDays == 7)
                AwardPoints(sevenDayStreakBonus);
        }

        public void ResetDailyCap() => pointsEarnedToday = 0;

        public static PlayerRank CalculateRank(int points)
        {
            if (points >= 250) return PlayerRank.GuardianOfTheMedina;
            if (points >= 120) return PlayerRank.Inventor;
            if (points >= 40) return PlayerRank.Sorter;
            return PlayerRank.Apprentice;
        }

        public static string GetRankDisplayName(PlayerRank rank) => rank switch
        {
            PlayerRank.Apprentice => "Apprentice",
            PlayerRank.Sorter => "Sorter",
            PlayerRank.Inventor => "Inventor",
            PlayerRank.GuardianOfTheMedina => "Guardian of the Medina",
            _ => rank.ToString()
        };
    }
}
