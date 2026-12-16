using System;
using System.Collections.Generic;
using UnityEngine;

namespace ReLoopTN.Environment
{
    [Serializable]
    public struct MaterialStateTint
    {
        public Material material;
        public Color pollutedTint;
        public Color restoredTint;
    }

    [CreateAssetMenu(fileName = "MedinaEnvironmentProfile", menuName = "ReLoop TN/Environment Profile")]
    public class MedinaEnvironmentProfile : ScriptableObject
    {
        [Header("Shared Architecture Materials")]
        public Material wallMaterial;
        public Material groundMaterial;
        public Material blueDoorMaterial;
        public Material ochreTrimMaterial;
        public Material accentMaterial;
        public Material vegetationMaterial;
        public Material skyboxMaterial;

        [Header("Additional Textured / Asset-Store Materials")]
        public List<MaterialStateTint> additionalMaterials = new List<MaterialStateTint>();

        [Header("Polluted Palette")]
        public Color pollutedWall = MedinaPalette.PollutedWall;
        public Color pollutedGround = MedinaPalette.PollutedGround;
        public Color pollutedBlueDoor = MedinaPalette.PollutedBlueDoor;
        public Color pollutedOchreTrim = MedinaPalette.PollutedOchreTrim;
        public Color pollutedAccent = MedinaPalette.PollutedAccent;
        public Color pollutedVegetation = MedinaPalette.PollutedVegetation;
        public Color pollutedSunColor = MedinaPalette.PollutedSun;
        public float pollutedSunIntensity = 1.35f;
        public Color pollutedFogColor = MedinaPalette.PollutedFog;
        public float pollutedFogDensity = 0.022f;
        public Color pollutedSkyTop = MedinaPalette.PollutedSkyTop;
        public Color pollutedSkyHorizon = MedinaPalette.PollutedSkyHorizon;
        public Color pollutedAmbientSky = MedinaPalette.PollutedAmbientSky;
        public Color pollutedAmbientEquator = MedinaPalette.PollutedAmbientEquator;
        public Color pollutedAmbientGround = MedinaPalette.PollutedAmbientGround;

        [Header("Restored Palette")]
        public Color restoredWall = MedinaPalette.RestoredWall;
        public Color restoredGround = MedinaPalette.RestoredGround;
        public Color restoredBlueDoor = MedinaPalette.RestoredBlueDoor;
        public Color restoredOchreTrim = MedinaPalette.RestoredOchreTrim;
        public Color restoredAccent = MedinaPalette.RestoredAccent;
        public Color restoredVegetation = MedinaPalette.RestoredVegetation;
        public Color restoredSunColor = MedinaPalette.RestoredSun;
        public float restoredSunIntensity = 1.55f;
        public Color restoredFogColor = MedinaPalette.RestoredFog;
        public float restoredFogDensity = 0.0045f;
        public Color restoredSkyTop = MedinaPalette.RestoredSkyTop;
        public Color restoredSkyHorizon = MedinaPalette.RestoredSkyHorizon;
        public Color restoredAmbientSky = MedinaPalette.RestoredAmbientSky;
        public Color restoredAmbientEquator = MedinaPalette.RestoredAmbientEquator;
        public Color restoredAmbientGround = MedinaPalette.RestoredAmbientGround;
    }
}
