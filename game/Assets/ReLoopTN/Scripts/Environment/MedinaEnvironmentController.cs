using ReLoopTN.Contracts;
using UnityEngine;
using UnityEngine.Rendering;

namespace ReLoopTN.Environment
{
    /// <summary>
    /// Drives the Tunisian medina transition from Polluted (0.0) to Restored (1.0)
    /// and applies Heatwave visual states across lighting, fog, volumes, and shared materials.
    /// </summary>
    [ExecuteAlways]
    public class MedinaEnvironmentController : MonoBehaviour
    {
        private static readonly int BaseColorId = Shader.PropertyToID("_BaseColor");
        private static readonly int SkyTopColorId = Shader.PropertyToID("_SkyTopColor");
        private static readonly int SkyHorizonColorId = Shader.PropertyToID("_SkyHorizonColor");
        private static readonly int SkyBottomColorId = Shader.PropertyToID("_SkyBottomColor");

        [Header("State")]
        [Range(0f, 1f)]
        [SerializeField] private float restorationProgress;
        [SerializeField] private HeatLevel heatLevel = HeatLevel.Normal;
        [SerializeField] private float smoothSpeed = 2.5f;

        [Header("References")]
        [SerializeField] private MedinaEnvironmentProfile profile;
        [SerializeField] private Light directionalLight;
        [SerializeField] private Volume pollutedVolume;
        [SerializeField] private Volume restoredVolume;
        [SerializeField] private Transform pollutedPropsRoot;
        [SerializeField] private Transform restoredPropsRoot;
        [SerializeField] private Transform vegetationRoot;

        private float _displayedProgress;
        private RestorationState _lastBroadcastState = RestorationState.Polluted;
        private float _lastBroadcastProgress = -1f;

        public float RestorationProgress => restorationProgress;
        public HeatLevel CurrentHeatLevel => heatLevel;
        public RestorationState CurrentState =>
            restorationProgress >= 0.99f ? RestorationState.Restored :
            restorationProgress <= 0.01f ? RestorationState.Polluted :
            RestorationState.Recovering;

        private void OnEnable()
        {
            _displayedProgress = restorationProgress;
            ApplyVisualState(_displayedProgress);
        }

        private void OnValidate()
        {
            _displayedProgress = restorationProgress;
            ApplyVisualState(_displayedProgress);
        }

        private void Update()
        {
            if (!Application.isPlaying)
                return;

            if (!Mathf.Approximately(_displayedProgress, restorationProgress))
            {
                _displayedProgress = Mathf.MoveTowards(_displayedProgress, restorationProgress, smoothSpeed * Time.deltaTime);
                ApplyVisualState(_displayedProgress);
            }
        }

        public void SetRestorationProgress(float normalizedProgress)
        {
            float clamped = Mathf.Clamp01(normalizedProgress);
            restorationProgress = clamped;
            if (!Application.isPlaying)
            {
                _displayedProgress = clamped;
                ApplyVisualState(_displayedProgress);
            }

            RestorationState state = CurrentState;
            if (!Mathf.Approximately(_lastBroadcastProgress, clamped) || _lastBroadcastState != state)
            {
                _lastBroadcastProgress = clamped;
                _lastBroadcastState = state;
                GameEvents.RaiseRestorationChanged(clamped, state);
            }
        }

        public void AddRestorationDelta(float delta) => SetRestorationProgress(restorationProgress + delta);

        public void SetHeatLevel(HeatLevel level)
        {
            if (heatLevel == level)
                return;

            heatLevel = level;
            ApplyVisualState(_displayedProgress);
            GameEvents.RaiseHeatLevelChanged(heatLevel);
        }

        public void ConfigureReferences(
            MedinaEnvironmentProfile envProfile,
            Light sun,
            Volume pollutedVol,
            Volume restoredVol,
            Transform pollutedRoot,
            Transform restoredRoot,
            Transform vegRoot)
        {
            profile = envProfile;
            directionalLight = sun;
            pollutedVolume = pollutedVol;
            restoredVolume = restoredVol;
            pollutedPropsRoot = pollutedRoot;
            restoredPropsRoot = restoredRoot;
            vegetationRoot = vegRoot;
            ApplyVisualState(_displayedProgress);
        }

        public void ApplyVisualState(float t)
        {
            if (profile == null)
                return;

            t = Mathf.Clamp01(t);

            SetBaseColor(profile.wallMaterial, Color.Lerp(profile.pollutedWall, profile.restoredWall, t));
            SetBaseColor(profile.groundMaterial, Color.Lerp(profile.pollutedGround, profile.restoredGround, t));
            SetBaseColor(profile.blueDoorMaterial, Color.Lerp(profile.pollutedBlueDoor, profile.restoredBlueDoor, t));
            SetBaseColor(profile.ochreTrimMaterial, Color.Lerp(profile.pollutedOchreTrim, profile.restoredOchreTrim, t));
            SetBaseColor(profile.accentMaterial, Color.Lerp(profile.pollutedAccent, profile.restoredAccent, t));
            SetBaseColor(profile.vegetationMaterial, Color.Lerp(profile.pollutedVegetation, profile.restoredVegetation, t));

            if (profile.additionalMaterials != null)
            {
                for (int i = 0; i < profile.additionalMaterials.Count; i++)
                {
                    var entry = profile.additionalMaterials[i];
                    if (entry.material != null)
                        SetBaseColor(entry.material, Color.Lerp(entry.pollutedTint, entry.restoredTint, t));
                }
            }

            float heatWeight = heatLevel switch
            {
                HeatLevel.Warm => 0.35f,
                HeatLevel.Dangerous => 0.7f,
                HeatLevel.Extreme => 1.0f,
                _ => 0f
            };

            if (directionalLight != null)
            {
                Color baseSun = Color.Lerp(profile.pollutedSunColor, profile.restoredSunColor, t);
                directionalLight.color = Color.Lerp(baseSun, MedinaPalette.HeatwaveSun, heatWeight * 0.65f);
                directionalLight.intensity = Mathf.Lerp(profile.pollutedSunIntensity, profile.restoredSunIntensity, t) + heatWeight * 0.35f;
            }

            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = Color.Lerp(profile.pollutedAmbientSky, profile.restoredAmbientSky, t);
            RenderSettings.ambientEquatorColor = Color.Lerp(profile.pollutedAmbientEquator, profile.restoredAmbientEquator, t);
            RenderSettings.ambientGroundColor = Color.Lerp(profile.pollutedAmbientGround, profile.restoredAmbientGround, t);

            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            Color baseFog = Color.Lerp(profile.pollutedFogColor, profile.restoredFogColor, t);
            RenderSettings.fogColor = Color.Lerp(baseFog, MedinaPalette.HeatwaveFog, heatWeight * 0.45f);
            RenderSettings.fogDensity = Mathf.Lerp(profile.pollutedFogDensity, profile.restoredFogDensity, t) + heatWeight * 0.004f;

            if (profile.skyboxMaterial != null)
            {
                RenderSettings.skybox = profile.skyboxMaterial;
                profile.skyboxMaterial.SetColor(SkyTopColorId, Color.Lerp(profile.pollutedSkyTop, profile.restoredSkyTop, t));
                profile.skyboxMaterial.SetColor(SkyHorizonColorId, Color.Lerp(profile.pollutedSkyHorizon, profile.restoredSkyHorizon, t));
                profile.skyboxMaterial.SetColor(SkyBottomColorId, Color.Lerp(profile.pollutedAmbientGround, profile.restoredAmbientGround, t));
            }

            if (pollutedVolume != null)
                pollutedVolume.weight = 1f - t;
            if (restoredVolume != null)
                restoredVolume.weight = t;

            UpdatePropGroup(pollutedPropsRoot, 1f - Mathf.InverseLerp(0.15f, 0.85f, t), hideBelow: 0.05f);
            UpdatePropGroup(restoredPropsRoot, Mathf.InverseLerp(0.25f, 0.95f, t), hideBelow: 0.02f);
            UpdatePropGroup(vegetationRoot, Mathf.Lerp(0.2f, 1.0f, t), hideBelow: 0f);
        }

        private static void SetBaseColor(Material mat, Color color)
        {
            if (mat != null)
                mat.SetColor(BaseColorId, color);
        }

        private static void UpdatePropGroup(Transform root, float scaleFactor, float hideBelow)
        {
            if (root == null)
                return;

            bool shouldShow = scaleFactor > hideBelow;
            for (int i = 0; i < root.childCount; i++)
            {
                Transform child = root.GetChild(i);
                if (child.gameObject.activeSelf != shouldShow)
                    child.gameObject.SetActive(shouldShow);

                if (shouldShow)
                    child.localScale = Vector3.one * Mathf.Max(0.01f, scaleFactor);
            }
        }
    }
}
