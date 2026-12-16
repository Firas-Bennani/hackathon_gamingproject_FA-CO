using ReLoopTN.Contracts;
using ReLoopTN.Environment;
using ReLoopTN.Progression;
using UnityEngine;

namespace ReLoopTN.World
{
    /// <summary>
    /// Interactive handover spot in the medina: either a Barbecha Worker Pickup zone (x1.5)
    /// or a walking-distance Micro-Point drop-off (x1.2). Confirms mission & revives the medina.
    /// </summary>
    public class HandoverLocation : MonoBehaviour, IInteractable
    {
        [SerializeField] private string locationName = "Barbecha Pickup Point";
        [SerializeField] private HandoverOption option = HandoverOption.BarbechaPickup;
        [SerializeField] private float restorationPerItem = 0.20f; // 5 items = 100% revival!
        [SerializeField] private WasteSpawnSystem wasteSpawner;
        [SerializeField] private MedinaEnvironmentController environmentController;
        [SerializeField] private CitizenProgressionSystem progressionSystem;

        private IRafiqMissionService _rafiqService;

        public HandoverOption Option => option;
        public Transform InteractionTransform => transform;

        public string PromptText
        {
            get
            {
                int count = wasteSpawner != null ? wasteSpawner.CarriedCount : 0;
                string bonus = option == HandoverOption.BarbechaPickup ? "x1.5 Barbecha Bonus" : "x1.2 Micro-Point";
                return count > 0
                    ? $"Hand Over Waste ({count}) at {locationName} [{bonus}]"
                    : $"{locationName} (Collect waste in street first)";
            }
        }

        public bool CanInteract => true;

        private void Awake()
        {
            _rafiqService = new MockRafiqMissionService();
            ResolveRefs();
        }

        public void Configure(string displayName, HandoverOption handoverOption, WasteSpawnSystem spawner, MedinaEnvironmentController envCtrl, CitizenProgressionSystem prog)
        {
            locationName = displayName;
            option = handoverOption;
            wasteSpawner = spawner;
            environmentController = envCtrl;
            progressionSystem = prog;
        }

        private void ResolveRefs()
        {
            if (wasteSpawner == null) wasteSpawner = FindAnyObjectByType<WasteSpawnSystem>();
            if (environmentController == null) environmentController = FindAnyObjectByType<MedinaEnvironmentController>();
            if (progressionSystem == null) progressionSystem = FindAnyObjectByType<CitizenProgressionSystem>();
        }

        public void Interact(GameObject interactor)
        {
            ResolveRefs();
            if (wasteSpawner == null || !wasteSpawner.TryConsumeOneWaste(out WasteType type))
                return;

            _rafiqService.RequestHandover(type, option, breakdown =>
            {
                progressionSystem?.RecordHandoverPoints(option, cleanSortedQuality: true);
                environmentController?.AddRestorationDelta(restorationPerItem);
                GameEvents.RaiseHandoverConfirmed(breakdown);
            });
        }
    }
}
