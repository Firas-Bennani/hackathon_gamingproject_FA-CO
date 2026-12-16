using System.Collections.Generic;
using ReLoopTN.Contracts;
using Unity.Scripting.LifecycleManagement;
using UnityEngine;

namespace ReLoopTN.World
{
    public enum ShadeZoneKind
    {
        VaultedArch = 0,
        TreeCanopy = 1,
        SoukAwning = 2,
        WaterPoint = 3,
        RestBench = 4
    }

    /// <summary>
    /// Marks a cool/shaded refuge or water station in the medina for heatwave protocols
    /// and worker safe-zone navigation.
    /// </summary>
    [AutoStaticsCleanup]
    public partial class ShadeZone : MonoBehaviour, IInteractable
    {
        private static readonly List<ShadeZone> ActiveZones = new List<ShadeZone>();

        [SerializeField] private string zoneName = "Sabat Shade Zone";
        [SerializeField] private ShadeZoneKind kind = ShadeZoneKind.VaultedArch;
        [SerializeField] private float radius = 2.6f;
        [SerializeField] private GameObject highlightRing;

        public string ZoneName => zoneName;
        public ShadeZoneKind Kind => kind;
        public float Radius => radius;
        public Vector3 RestPosition => transform.position;

        public string PromptText => kind == ShadeZoneKind.WaterPoint
            ? $"Drink & Cool Down ({zoneName})"
            : $"Rest in Shade ({zoneName})";

        public Transform InteractionTransform => transform;
        public bool CanInteract => true;

        public static IReadOnlyList<ShadeZone> All => ActiveZones;

        private void OnEnable()
        {
            if (!ActiveZones.Contains(this))
                ActiveZones.Add(this);

            GameEvents.OnHeatLevelChanged += HandleHeatLevelChanged;
            RefreshHighlight(HeatLevel.Normal);
        }

        private void OnDisable()
        {
            ActiveZones.Remove(this);
            GameEvents.OnHeatLevelChanged -= HandleHeatLevelChanged;
        }

        public void Configure(string displayName, ShadeZoneKind zoneKind, float zoneRadius, GameObject ring)
        {
            zoneName = displayName;
            kind = zoneKind;
            radius = zoneRadius;
            highlightRing = ring;
            RefreshHighlight(HeatLevel.Normal);
        }

        public static ShadeZone FindNearest(Vector3 worldPos)
        {
            ShadeZone nearest = null;
            float bestDistSq = float.MaxValue;
            for (int i = 0; i < ActiveZones.Count; i++)
            {
                ShadeZone zone = ActiveZones[i];
                if (zone == null) continue;
                float d = (zone.transform.position - worldPos).sqrMagnitude;
                if (d < bestDistSq)
                {
                    bestDistSq = d;
                    nearest = zone;
                }
            }
            return nearest;
        }

        public void Interact(GameObject interactor)
        {
            // Signals rest/water relief; Dev 2 heat UI & worker safety system can subscribe via GameEvents.
            GameEvents.RaiseHeatLevelChanged(HeatLevel.Normal);
        }

        private void HandleHeatLevelChanged(HeatLevel level) => RefreshHighlight(level);

        public void RefreshHighlight(HeatLevel level)
        {
            if (highlightRing != null)
                highlightRing.SetActive(level >= HeatLevel.Warm);
        }

        private void OnDrawGizmosSelected()
        {
            Gizmos.color = new Color(0.2f, 0.85f, 0.45f, 0.45f);
            Gizmos.DrawWireSphere(transform.position, radius);
        }
    }
}
