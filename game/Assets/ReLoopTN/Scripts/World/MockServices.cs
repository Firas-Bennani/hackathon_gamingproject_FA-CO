using System;
using ReLoopTN.Contracts;

namespace ReLoopTN.World
{
    public sealed class MockWasteScannerService : IWasteScannerService
    {
        public void RequestScan(WasteType expectedOrMockType, Action<WasteScanResult> onComplete)
        {
            string tip = expectedOrMockType switch
            {
                WasteType.PET => "Empty & crush the PET bottle — best handed to a Barbecha!",
                WasteType.Aluminium => "Rinse aluminium cans; high value at micro-points.",
                WasteType.Glass => "Keep glass intact in a separate bag so collectors stay safe.",
                WasteType.Cardboard => "Keep cardboard dry & folded flat.",
                WasteType.Organic => "Send organic scraps to composting — never mix with plastics.",
                _ => "Sort cleanly for +20% quality bonus!"
            };

            onComplete?.Invoke(new WasteScanResult
            {
                WasteType = expectedOrMockType,
                Confidence = 0.96f,
                SortingTip = tip,
                IsMock = true
            });
        }
    }

    public sealed class MockRafiqMissionService : IRafiqMissionService
    {
        public void RequestHandover(WasteType wasteType, HandoverOption option, Action<MissionBreakdown> onConfirmed)
        {
            float baseTnd = wasteType switch
            {
                WasteType.PET => 1.20f,
                WasteType.Aluminium => 1.80f,
                WasteType.Cardboard => 0.75f,
                WasteType.Glass => 0.90f,
                WasteType.Organic => 0.60f,
                _ => 1.00f
            };

            var breakdown = new MissionBreakdown
            {
                MissionId = $"MOCK-{Guid.NewGuid().ToString("N")[..6].ToUpperInvariant()}",
                WasteType = wasteType,
                HandoverOption = option,
                WorkerName = option == HandoverOption.BarbechaPickup ? "Am Salah (Barbecha)" : "Micro-Point Bab Bhar",
                TotalValueTnd = baseTnd,
                WorkerSharePercent = 80f,
                SocialFundPercent = 5f,
                EquipmentFundPercent = 3f,
                PlatformFeePercent = 12f,
                DarijaSummary = "Sbe7 el khir! Mission mrigla, l'prix wadhah w 80% lel khaddem."
            };

            onConfirmed?.Invoke(breakdown);
        }

        public void NotifyHeatLevelChanged(HeatLevel heatLevel)
        {
            // Mock hook: external Rafiq agent will trigger Darija SMS/voice alerts during orchestration.
        }
    }
}
