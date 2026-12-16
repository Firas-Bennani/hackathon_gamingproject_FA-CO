using ReLoopTN.Contracts;
using ReLoopTN.Environment;
using UnityEngine;

namespace ReLoopTN.World
{
    /// <summary>
    /// Controls world heatwave cycles/triggers, notifies Rafiq mission service,
    /// and exposes nearest shade-zone queries for worker safe-zone navigation.
    /// </summary>
    public class HeatwaveWorldController : MonoBehaviour
    {
        [SerializeField] private MedinaEnvironmentController environmentController;
        [SerializeField] private HeatLevel currentHeat = HeatLevel.Normal;
        [SerializeField] private float currentTemperatureC = 28f;

        private IRafiqMissionService _rafiqService;

        public HeatLevel CurrentHeat => currentHeat;
        public float CurrentTemperatureC => currentTemperatureC;

        private void Awake()
        {
            if (environmentController == null)
                environmentController = FindAnyObjectByType<MedinaEnvironmentController>();

            _rafiqService = new MockRafiqMissionService();
        }

        public void SetHeatLevel(HeatLevel level)
        {
            currentHeat = level;
            currentTemperatureC = level switch
            {
                HeatLevel.Normal => 27f,
                HeatLevel.Warm => 35f,
                HeatLevel.Dangerous => 41f,
                HeatLevel.Extreme => 44f,
                _ => 28f
            };

            if (environmentController != null)
                environmentController.SetHeatLevel(level);

            _rafiqService?.NotifyHeatLevelChanged(level);
            GameEvents.RaiseHeatLevelChanged(level);
        }

        public void ToggleHeatwaveDemo()
        {
            SetHeatLevel(currentHeat >= HeatLevel.Dangerous ? HeatLevel.Normal : HeatLevel.Extreme);
        }

        public bool TryGetNearestSafeShadePosition(Vector3 fromPosition, out Vector3 safePosition, out string zoneName)
        {
            ShadeZone zone = ShadeZone.FindNearest(fromPosition);
            if (zone != null)
            {
                safePosition = zone.RestPosition;
                zoneName = zone.ZoneName;
                return true;
            }

            safePosition = fromPosition;
            zoneName = string.Empty;
            return false;
        }
    }
}
