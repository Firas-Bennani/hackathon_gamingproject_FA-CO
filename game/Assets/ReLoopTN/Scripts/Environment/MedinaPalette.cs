using UnityEngine;

namespace ReLoopTN.Environment
{
    /// <summary>
    /// Single source of truth for ReLoop TN's Art Bible palette (Polluted vs Restored states,
    /// characters, waste categories, and UI/world indicators).
    /// </summary>
    public static class MedinaPalette
    {
        // --- Polluted State ---
        public static readonly Color PollutedWall = Hex("#85878B");
        public static readonly Color PollutedGround = Hex("#626066");
        public static readonly Color PollutedBlueDoor = Hex("#535966");
        public static readonly Color PollutedOchreTrim = Hex("#827B7D");
        public static readonly Color PollutedAccent = Hex("#68626B");
        public static readonly Color PollutedVegetation = Hex("#657359");
        public static readonly Color PollutedFog = Hex("#72806A");
        public static readonly Color PollutedSun = Hex("#C6CEC8");
        public static readonly Color PollutedSkyTop = Hex("#5C546B");
        public static readonly Color PollutedSkyHorizon = Hex("#7E8A76");
        public static readonly Color PollutedAmbientSky = Hex("#7A7088");
        public static readonly Color PollutedAmbientEquator = Hex("#6B7468");
        public static readonly Color PollutedAmbientGround = Hex("#3D3B42");

        // --- Restored State ---
        public static readonly Color RestoredWall = Hex("#F4F1EA");
        public static readonly Color RestoredGround = Hex("#D4A359");
        public static readonly Color RestoredBlueDoor = Hex("#1E60A8");
        public static readonly Color RestoredOchreTrim = Hex("#C98A4B");
        public static readonly Color RestoredAccent = Hex("#D99B26");
        public static readonly Color RestoredVegetation = Hex("#4E8C44");
        public static readonly Color RestoredFog = Hex("#DCEAF2");
        public static readonly Color RestoredSun = Hex("#FFF0D4");
        public static readonly Color RestoredSkyTop = Hex("#3A8FD4");
        public static readonly Color RestoredSkyHorizon = Hex("#BFE2F5");
        public static readonly Color RestoredAmbientSky = Hex("#82BBE3");
        public static readonly Color RestoredAmbientEquator = Hex("#EDE0C8");
        public static readonly Color RestoredAmbientGround = Hex("#9E7B52");

        // --- Heatwave Tint ---
        public static readonly Color HeatwaveSun = Hex("#FFB870");
        public static readonly Color HeatwaveFog = Hex("#E8BA8B");

        // --- Characters (Citizen Heroes) ---
        public static readonly Color CitizenSkinFemale = Hex("#D69E78");
        public static readonly Color CitizenSkinMale = Hex("#C98D67");
        public static readonly Color CitizenHoodieGreen = Hex("#2F9E5B");
        public static readonly Color CitizenHoodieTeal = Hex("#228B7D");
        public static readonly Color CitizenBackpack = Hex("#1F6B43");
        public static readonly Color CitizenJeans = Hex("#2C4363");
        public static readonly Color CitizenHairDark = Hex("#241D1B");
        public static readonly Color CitizenSneakers = Hex("#F2EFE9");
        public static readonly Color CitizenAccentYellow = Hex("#F2B830");

        // --- Waste & World Markers ---
        public static readonly Color WastePET = Hex("#2EA8F2");
        public static readonly Color WasteCan = Hex("#C4CDD6");
        public static readonly Color WasteGlass = Hex("#49B882");
        public static readonly Color WasteCardboard = Hex("#B8844A");
        public static readonly Color WasteOrganic = Hex("#7A9E3E");
        public static readonly Color HologramBlue = Hex("#36B7FF");
        public static readonly Color ShadeZoneGreen = Hex("#35C76A");
        public static readonly Color WaterZoneCyan = Hex("#39C4E8");

        public static Color Hex(string hex)
        {
            return ColorUtility.TryParseHtmlString(hex, out Color c) ? c : Color.magenta;
        }
    }
}
