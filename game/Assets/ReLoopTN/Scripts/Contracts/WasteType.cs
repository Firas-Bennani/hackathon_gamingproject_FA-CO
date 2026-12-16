using System;

namespace ReLoopTN.Contracts
{
    public enum WasteType
    {
        PET = 0,
        Aluminium = 1,
        Glass = 2,
        Cardboard = 3,
        Organic = 4
    }

    public static class WasteTypeExtensions
    {
        public static string GetDisplayName(this WasteType type) => type switch
        {
            WasteType.PET => "PET Plastic",
            WasteType.Aluminium => "Aluminium Can",
            WasteType.Glass => "Glass",
            WasteType.Cardboard => "Cardboard",
            WasteType.Organic => "Organic Waste",
            _ => type.ToString()
        };

        public static string GetPollueurName(this WasteType type) => type switch
        {
            WasteType.PET => "Plastikor",
            WasteType.Aluminium => "Canetor",
            WasteType.Glass => "Verrax",
            WasteType.Cardboard => "Kartonix",
            WasteType.Organic => "Organox",
            _ => "Pollueur"
        };
    }
}
