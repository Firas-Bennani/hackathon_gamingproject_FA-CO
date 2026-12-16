using ReLoopTN.Contracts;
using ReLoopTN.Dev2;
using ReLoopTN.Environment;
using ReLoopTN.Progression;
using ReLoopTN.World;
using UnityEngine;
using ContractsEvents = ReLoopTN.Contracts.GameEvents;
using ContractsHeat = ReLoopTN.Contracts.HeatLevel;
using SharedEvents = ReLoopTN.Shared.GameEvents;
using SharedWasteType = ReLoopTN.Shared.WasteType;

namespace ReLoopTN.Integration
{
    /// <summary>
    /// Connects Dev 2's full gameplay loop (Intro, Profile, Avatar Card, Missions, Shop, Map,
    /// Barbecha Workers, Pollueurs, Recycling Micro-Point, Audio) with Dev 1's realistic
    /// Medina architecture, environmental restoration controller, heat/shade zones, and street waste.
    /// </summary>
    public class Dev2WorldBridge : MonoBehaviour
    {
        public static Dev2WorldBridge Instance { get; private set; }

        [SerializeField] private float contractInteractRadius = 3.0f;

        private MedinaEnvironmentController _envCtrl;
        private HeatwaveWorldController _heatCtrl;
        private CitizenProgressionSystem _progression;
        private ReLoopSquadSandboxController _squadCtrl;
        private readonly Collider[] _overlapBuffer = new Collider[24];
        private bool _syncingState;

        private void Awake()
        {
            Instance = this;
        }

        private void Start()
        {
            _envCtrl = FindAnyObjectByType<MedinaEnvironmentController>();
            _heatCtrl = FindAnyObjectByType<HeatwaveWorldController>();
            _progression = FindAnyObjectByType<CitizenProgressionSystem>();
            _squadCtrl = FindAnyObjectByType<ReLoopSquadSandboxController>();

            if (FindAnyObjectByType<Dev2AudioManager>() == null)
            {
                var audioGo = new GameObject("Dev2_AudioManager");
                audioGo.AddComponent<Dev2AudioManager>();
            }

            // Initialize Medina lighting/fog/materials to match starting neighborhood score
            if (_envCtrl != null && _squadCtrl != null)
                _envCtrl.SetRestorationProgress(Mathf.Clamp01(_squadCtrl.RestorationPercent / 100f));
        }

        private void OnEnable()
        {
            SharedEvents.OnRestorationUpdated += HandleSharedRestorationUpdated;
            SharedEvents.OnHeatwaveStateChanged += HandleSharedHeatwaveChanged;
            SharedEvents.OnCitizenPointsAwarded += HandleSharedPointsAwarded;
            ContractsEvents.OnWasteScanned += HandleDev1WasteScanned;
        }

        private void OnDisable()
        {
            SharedEvents.OnRestorationUpdated -= HandleSharedRestorationUpdated;
            SharedEvents.OnHeatwaveStateChanged -= HandleSharedHeatwaveChanged;
            SharedEvents.OnCitizenPointsAwarded -= HandleSharedPointsAwarded;
            ContractsEvents.OnWasteScanned -= HandleDev1WasteScanned;
        }

        public bool TryInteractNearestContract(GameObject interactor)
        {
            if (interactor == null) return false;

            int count = Physics.OverlapSphereNonAlloc(
                interactor.transform.position + Vector3.up * 0.7f,
                contractInteractRadius,
                _overlapBuffer,
                ~0,
                QueryTriggerInteraction.Collide);

            IInteractable best = null;
            float bestDistSq = float.MaxValue;

            for (int i = 0; i < count; i++)
            {
                Collider col = _overlapBuffer[i];
                if (col == null || col.transform.IsChildOf(interactor.transform))
                    continue;

                if (col.TryGetComponent<IInteractable>(out var candidate) && candidate.CanInteract)
                {
                    float d = (candidate.InteractionTransform.position - interactor.transform.position).sqrMagnitude;
                    if (d < bestDistSq)
                    {
                        bestDistSq = d;
                        best = candidate;
                    }
                }
            }

            if (best == null)
                return false;

            best.Interact(interactor);
            Dev2AudioManager.Instance?.PlayPickup();
            GameplayVfxSpawner.SpawnBurst(best.InteractionTransform.position, new Color(0.25f, 0.90f, 0.45f), 10, 2.8f, 0.12f);

            if (best is ReLoopTN.World.WastePickupItem dev1Waste)
            {
                SharedWasteType mapped = (SharedWasteType)(int)dev1Waste.WasteType;
                float kg = 1.4f;
                float payout = _squadCtrl != null && _squadCtrl.PrimaryCenter != null
                    ? _squadCtrl.PrimaryCenter.DepositWaste(mapped, kg)
                    : 2.5f;

                _squadCtrl?.NotifyGarbageDeposited(payout, kg);
                _squadCtrl?.RaiseStatus($"+{payout:F1} TND ({dev1Waste.WasteType.GetDisplayName()} collecté !)");
                SharedEvents.RaiseWasteScanned(new ReLoopTN.Shared.WasteScanResult
                {
                    Category = mapped,
                    Confidence = 0.94f,
                    Label = dev1Waste.WasteType.GetDisplayName(),
                    IsMockResult = true
                });
            }
            else if (best is ShadeZone)
            {
                _squadCtrl?.RaiseStatus("Zone fraîcheur / point d'eau : récupération de l'équipe !");
            }

            return true;
        }

        // Stubs kept for backwards compatibility if any UI button references them
        public void TriggerAttackNearestPollueur() => _squadCtrl?.AttackNearestEnemy();
        public void ToggleScannerAndSorting() { }
        public void OpenSortingMiniGame() { }
        public void NotifySharedInteraction(GameObject targetGo, ReLoopTN.Shared.IInteractable shared) { }

        private void HandleSharedRestorationUpdated(ReLoopTN.Shared.RestorationSnapshot snapshot)
        {
            if (_syncingState || _envCtrl == null) return;
            _syncingState = true;
            _envCtrl.SetRestorationProgress(Mathf.Clamp01(snapshot.Percentage / 100f));
            _syncingState = false;
        }

        private void HandleSharedHeatwaveChanged(bool isHeatwave)
        {
            _envCtrl?.SetHeatLevel(isHeatwave ? ContractsHeat.Extreme : ContractsHeat.Normal);
            if (_heatCtrl != null && _heatCtrl.CurrentHeat >= ContractsHeat.Dangerous != isHeatwave)
                _heatCtrl.ToggleHeatwaveDemo();
        }

        private void HandleSharedPointsAwarded(int delta)
        {
            if (delta > 0)
                _progression?.AwardPoints(delta);
        }

        private void HandleDev1WasteScanned(ReLoopTN.Contracts.WasteScanResult result)
        {
            if (_squadCtrl == null) return;
            SharedEvents.RaiseCitizenPointsAwarded(10);
        }
    }
}
