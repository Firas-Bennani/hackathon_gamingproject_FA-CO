using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    public enum CameraViewMode
    {
        CollectorPOV,
        StrategyOrbit
    }

    /// <summary>
    /// Player controller locked to Employé Ramasseur (Male or Female Barbecha avatar),
    /// supporting flexible Collector POV / 360 swipe orbit, daily real<->game missions,
    /// weekly Boss difficulty scaling, equipment shop, and squad rallying vs the Boss.
    /// </summary>
    public class ReLoopSquadSandboxController : MonoBehaviour, IRealWorldValidationService
    {
        [Header("Worker Avatar (Always Employé Ramasseur)")]
        [SerializeField] private GameObject maleWorkerRig;
        [SerializeField] private GameObject femaleWorkerRig;
        [SerializeField] private WorkerGender workerGender = WorkerGender.Male;

        [Header("Movement & Flexible Camera")]
        [SerializeField] private float moveSpeed = 5.4f;
        [SerializeField] private CameraViewMode cameraMode = CameraViewMode.CollectorPOV;
        [SerializeField] private float cameraDistance = 2.9f;
        [SerializeField] private float cameraYaw;
        [SerializeField] private float cameraPitch = 20f;
        [SerializeField] private float cameraSensitivity = 0.30f;

        private CharacterController _charController;
        private float _verticalVelocity;
        private readonly RaycastHit[] _camHits = new RaycastHit[16];

        [Header("Weekly Progression & Economy")]
        [SerializeField] private WeeklyProgressionState weeklyState = new WeeklyProgressionState
        {
            CurrentDay = 1,
            MissedDays = 0,
            IndividualPoints = 0,
            CollectiveNeighborhoodScore = 18f,
            VirtualWalletTnd = 50f,
            BossPowerMultiplier = 1.0f,
            GearSwordLevel = 0,
            GearArmorLevel = 0,
            GearToolLevel = 0
        };
        [SerializeField] private int workerEquipmentLevel = 1;
        [SerializeField] private int hireWorkerCostTnd = 20;
        [SerializeField] private int equipmentUpgradeCostTnd = 25;

        [Header("References")]
        [SerializeField] private GameObject workerPrefab;
        [SerializeField] private RecyclingCenterPoint primaryCenter;

        private readonly List<BarbechaWorkerAI> _workers = new List<BarbechaWorkerAI>();
        private ProceduralCharacterMotion _activeMotion;
        private Camera _mainCam;
        private bool _workersRallied;
        private float _totalKgCollected;
        private int _monstersDefeated;
        private float _playerAttackCooldown;
        private PollueurEnemy _selectedEnemy;
        private Vector2 _virtualMoveInput;
        private Vector3? _tapMoveTarget;
        private bool _heatwaveActive;
        private Vector3 _currentVelocity;
        private Vector2 _lastTouchCamPos;
        private int _cameraTouchId = -1;
        private Vector2 _leftPressStart;
        private bool _leftDraggingCamera;
        private bool _leftPressedOutsideUi;

        // Profile, Daily Mission & Boss state
        private UserProfileType _selectedProfile = UserProfileType.WorkerBarbecha;
        private DailyMissionStage _missionStage = DailyMissionStage.GoToMapSpotInGame;
        private WasteType _requestedMissionWaste = WasteType.PET;
        private RealWorldProof _latestProof;
        private PollueurEnemy _bossEnemy;
        private int _regularTotalCount;
        private bool _bossAppeared;
        private int _missionsCompletedCount;
        private float _playerCurrentHp = 100f;
        private float _blasterCooldown;
        private float _bombCooldown;
        private float _boostActiveTimer;
        private float _boostCooldown;
        private ProfileAndIntroUI _profileUi;
        private const string SaveKey = "ReLoopTN_Dev2Save_v1";

        public event Action<string> OnStatusMessage;
        public event Action<PollueurEnemy, float, int> OnEnemyKilledDetailed;
        public void RaiseStatus(string message) => OnStatusMessage?.Invoke(message);

        public UserProfileType SelectedProfile => _selectedProfile;
        public WorkerGender ActiveWorkerGender => workerGender;
        public CameraViewMode CameraMode => cameraMode;
        public WeeklyProgressionState WeeklyState => weeklyState;
        public DailyMissionStage MissionStage => _missionStage;
        public WasteType RequestedMissionWaste => _requestedMissionWaste;
        public RealWorldProof LatestProof => _latestProof;
        public float TndBalance => weeklyState.VirtualWalletTnd;
        public int CitizenPoints => weeklyState.IndividualPoints;
        public int PlayerLevel => 1 + (CitizenPoints / 100);
        public int XpIntoLevel => CitizenPoints % 100;
        public int XpPerLevel => 100;
        public float PlayerMaxHp => 100f + weeklyState.GearArmorLevel * 25f + weeklyState.GearShieldLevel * 20f;
        public float PlayerCurrentHp => Mathf.Clamp(_playerCurrentHp, 0f, PlayerMaxHp);
        public float PlayerHpRatio => PlayerMaxHp > 0f ? Mathf.Clamp01(PlayerCurrentHp / PlayerMaxHp) : 1f;
        public float BoostMultiplier => _boostActiveTimer > 0f ? 1.5f : 1.0f;
        public float PlayerAttackDamage => (28f + weeklyState.GearSwordLevel * 12f + weeklyState.GearToolLevel * 8f) * BoostMultiplier;
        public bool IsBoostActive => _boostActiveTimer > 0f;
        public float BlasterCooldown => _blasterCooldown;
        public float BombCooldown => _bombCooldown;
        public float BoostCooldown => _boostCooldown;
        public int MissionsCompletedCount => _missionsCompletedCount;
        public int EcoLeaves => Mathf.RoundToInt(_totalKgCollected * 10f) + _monstersDefeated * 15;
        public string CitizenTitle => CitizenPoints >= 400 ? "Gardien de la Médina" : CitizenPoints >= 220 ? "Inventeur" : CitizenPoints >= 90 ? "Trieur" : "Apprenti";
        public int WorkerEquipmentLevel => workerEquipmentLevel;
        public int HireWorkerCostTnd => hireWorkerCostTnd;
        public int EquipmentUpgradeCostTnd => equipmentUpgradeCostTnd * workerEquipmentLevel;
        public int TotalWorkers => _workers.Count;
        public int RalliedWorkersCount => _workersRallied ? _workers.Count : 0;
        public bool WorkersRallied => _workersRallied;
        public float TotalKgCollected => _totalKgCollected;
        public int MonstersDefeated => _monstersDefeated;
        public RecyclingCenterPoint PrimaryCenter => primaryCenter;
        public PollueurEnemy SelectedEnemy => _selectedEnemy != null && !_selectedEnemy.IsDefeated ? _selectedEnemy : null;
        public bool HeatwaveActive => _heatwaveActive;
        public float RestorationPercent => weeklyState.CollectiveNeighborhoodScore;
        public bool BossAppeared => _bossAppeared;
        public PollueurEnemy BossEnemy => _bossEnemy;
        public int RegularPollueursTotal => _regularTotalCount;
        public int RegularPollueursDefeated => Mathf.Min(_regularTotalCount, _monstersDefeated);
        public WastePickupItem NearestCatchableWaste => FindNearestWaste(2.8f);
        public PollueurEnemy NearestAttackableEnemy => FindNearestEnemy(3.6f);
        public bool HasSavedGame => PlayerPrefs.GetInt(SaveKey + "_Has", 0) == 1;

        private void OnEnable() => GameEvents.OnCitizenPointsAwarded += HandlePointsAwarded;
        private void OnDisable() => GameEvents.OnCitizenPointsAwarded -= HandlePointsAwarded;

        private void Start()
        {
            _charController = GetComponent<CharacterController>();
            _mainCam = Camera.main;
            if (_mainCam != null) _mainCam.fieldOfView = 52f;

            foreach (var w in FindObjectsByType<BarbechaWorkerAI>())
            {
                w.Initialize(this, "Employé #" + (_workers.Count + 1), _workers.Count);
                w.SetEquipmentLevel(workerEquipmentLevel);
                _workers.Add(w);
            }

            if (primaryCenter == null)
                primaryCenter = FindAnyObjectByType<RecyclingCenterPoint>();

            InitializeBossProgression();
            SetWorkerGender(workerGender);
        }

        private void InitializeBossProgression()
        {
            _regularTotalCount = 0;
            _bossEnemy = null;
            foreach (var e in FindObjectsByType<PollueurEnemy>(FindObjectsInactive.Include))
            {
                if (e.IsBoss)
                    _bossEnemy = e;
                else if (!e.IsDefeated)
                    _regularTotalCount++;
            }

            if (_bossEnemy != null)
            {
                bool shouldStartHidden = _regularTotalCount > 0;
                _bossEnemy.gameObject.SetActive(!shouldStartHidden);
                _bossAppeared = !shouldStartHidden;
            }
        }

        private void CheckBossReveal()
        {
            if (_bossAppeared || _bossEnemy == null) return;

            int remainingRegular = 0;
            foreach (var e in FindObjectsByType<PollueurEnemy>())
            {
                if (!e.IsBoss && !e.IsDefeated) remainingRegular++;
            }

            if (remainingRegular == 0)
            {
                _bossAppeared = true;
                _bossEnemy.gameObject.SetActive(true);
                float scaledHp = 420f * weeklyState.BossPowerMultiplier;
                _bossEnemy.Configure("Plastic Monster (Boss)", WasteType.PET, true, scaledHp, 75);
                _bossEnemy.transform.localScale = Vector3.one * Mathf.Clamp(1f + weeklyState.MissedDays * 0.12f, 1f, 1.6f);
                GameplayVfxSpawner.SpawnBurst(_bossEnemy.transform.position, new Color(0.25f, 0.95f, 0.35f), 45, 5.5f, 0.24f);
                Dev2AudioManager.Instance?.PlayRallyHorn();
                SelectEnemy(_bossEnemy);
                OnStatusMessage?.Invoke($"BOSS APPARU (Puissance x{weeklyState.BossPowerMultiplier:F2}) ! Cliquez 'Rassembler' !");
            }
        }

        private void HandlePointsAwarded(int delta)
        {
            string prevTitle = CitizenTitle;
            weeklyState.IndividualPoints += delta;
            weeklyState.CollectiveNeighborhoodScore = Mathf.Clamp(weeklyState.CollectiveNeighborhoodScore + delta * 0.12f, 0f, 100f);

            RestorationState state = weeklyState.CollectiveNeighborhoodScore >= 95f ? RestorationState.Restored
                : weeklyState.CollectiveNeighborhoodScore >= 60f ? RestorationState.Clean
                : weeklyState.CollectiveNeighborhoodScore >= 30f ? RestorationState.Recovering
                : RestorationState.Polluted;

            GameEvents.RaiseRestorationUpdated(new RestorationSnapshot
            {
                Percentage = weeklyState.CollectiveNeighborhoodScore,
                State = state,
                IsHeatwaveActive = _heatwaveActive
            });

            if (CitizenTitle != prevTitle)
                GameEvents.RaiseCitizenLevelUp(CitizenTitle);
        }

        public void ConfigureReferences(GameObject maleRig, GameObject femaleRig, GameObject workerAiPrefab, RecyclingCenterPoint center)
        {
            maleWorkerRig = maleRig;
            femaleWorkerRig = femaleRig;
            workerPrefab = workerAiPrefab;
            primaryCenter = center;
        }

        public void SelectProfile(UserProfileType profile, WorkerGender gender)
        {
            _selectedProfile = profile;
            SetWorkerGender(gender);
            OnStatusMessage?.Invoke($"Profil : {profile} • Avatar : Employé Ramasseur ({gender})");
        }

        public void SetWorkerGender(WorkerGender gender)
        {
            workerGender = gender;
            RefreshRoleVisibility();
            GameObject activeRig = workerGender == WorkerGender.Male ? maleWorkerRig : (femaleWorkerRig != null ? femaleWorkerRig : maleWorkerRig);
            _activeMotion = activeRig != null ? activeRig.GetComponent<ProceduralCharacterMotion>() : null;
        }

        private void RefreshRoleVisibility()
        {
            bool hideForFirstPerson = cameraMode == CameraViewMode.CollectorPOV && cameraDistance < 0.65f;
            bool showFemale = workerGender == WorkerGender.Female && femaleWorkerRig != null;
            if (maleWorkerRig != null) maleWorkerRig.SetActive(!hideForFirstPerson && !showFemale);
            if (femaleWorkerRig != null) femaleWorkerRig.SetActive(!hideForFirstPerson && showFemale);
        }

        // Real-world proof & daily mission flow
        public RealWorldProof CaptureMockPhotoAndGps(WasteType requestedCategory)
        {
            _latestProof = new RealWorldProof
            {
                PhotoId = "IMG-" + UnityEngine.Random.Range(1000, 9999),
                Latitude = 36.7989f + UnityEngine.Random.Range(-0.002f, 0.002f),
                Longitude = 10.1711f + UnityEngine.Random.Range(-0.002f, 0.002f),
                WasteCategory = requestedCategory,
                IsValidated = true
            };
            return _latestProof;
        }

        public void SubmitProofToPlatform(RealWorldProof proof, Action<bool> onResult)
        {
            _latestProof = proof;
            if (_missionStage == DailyMissionStage.FindAndPhotoGpsInRealLife && proof.IsValidated)
                _missionStage = DailyMissionStage.ReturnAndSortInGame;
            onResult?.Invoke(proof.IsValidated);
        }

        public void AdvanceMissionArriveAtSpot()
        {
            if (_missionStage == DailyMissionStage.GoToMapSpotInGame)
            {
                _missionStage = DailyMissionStage.FindAndPhotoGpsInRealLife;
                _requestedMissionWaste = (WasteType)UnityEngine.Random.Range(0, 5);
                OnStatusMessage?.Invoke($"Mission 2 : Trouvez '{_requestedMissionWaste}' dans la réalité, prenez une photo + GPS !");
            }
        }

        public void CompleteDailyMissionDeposit()
        {
            _missionStage = DailyMissionStage.CompletedForToday;
            _missionsCompletedCount++;
            weeklyState.VirtualWalletTnd += 15f;
            GameEvents.RaiseCitizenPointsAwarded(60);
            SaveProgress();
            Dev2AudioManager.Instance?.PlayUpgrade();
            OnStatusMessage?.Invoke("Mission du jour accomplie ! +15 TND & +60 pts Citoyen !");
        }

        public void SaveProgress()
        {
            PlayerPrefs.SetInt(SaveKey + "_Has", 1);
            PlayerPrefs.SetInt(SaveKey + "_Gender", (int)workerGender);
            PlayerPrefs.SetInt(SaveKey + "_Points", weeklyState.IndividualPoints);
            PlayerPrefs.SetFloat(SaveKey + "_Score", weeklyState.CollectiveNeighborhoodScore);
            PlayerPrefs.SetFloat(SaveKey + "_Tnd", weeklyState.VirtualWalletTnd);
            PlayerPrefs.SetInt(SaveKey + "_Day", weeklyState.CurrentDay);
            PlayerPrefs.SetInt(SaveKey + "_Missed", weeklyState.MissedDays);
            PlayerPrefs.SetInt(SaveKey + "_Sword", weeklyState.GearSwordLevel);
            PlayerPrefs.SetInt(SaveKey + "_Armor", weeklyState.GearArmorLevel);
            PlayerPrefs.SetInt(SaveKey + "_Tool", weeklyState.GearToolLevel);
            PlayerPrefs.SetInt(SaveKey + "_Shield", weeklyState.GearShieldLevel);
            PlayerPrefs.SetInt(SaveKey + "_Blaster", weeklyState.GearBlasterLevel);
            PlayerPrefs.SetInt(SaveKey + "_Bomb", weeklyState.GearBombLevel);
            PlayerPrefs.SetInt(SaveKey + "_Boost", weeklyState.GearBoostLevel);
            PlayerPrefs.SetInt(SaveKey + "_Missions", _missionsCompletedCount);
            PlayerPrefs.SetFloat(SaveKey + "_Kg", _totalKgCollected);
            PlayerPrefs.Save();
        }

        public bool LoadProgress()
        {
            if (!HasSavedGame) return false;
            SetWorkerGender((WorkerGender)PlayerPrefs.GetInt(SaveKey + "_Gender", (int)WorkerGender.Male));
            weeklyState.IndividualPoints = PlayerPrefs.GetInt(SaveKey + "_Points", weeklyState.IndividualPoints);
            weeklyState.CollectiveNeighborhoodScore = PlayerPrefs.GetFloat(SaveKey + "_Score", weeklyState.CollectiveNeighborhoodScore);
            weeklyState.VirtualWalletTnd = PlayerPrefs.GetFloat(SaveKey + "_Tnd", weeklyState.VirtualWalletTnd);
            weeklyState.CurrentDay = PlayerPrefs.GetInt(SaveKey + "_Day", weeklyState.CurrentDay);
            weeklyState.MissedDays = PlayerPrefs.GetInt(SaveKey + "_Missed", weeklyState.MissedDays);
            weeklyState.BossPowerMultiplier = 1f + weeklyState.MissedDays * 0.25f;
            weeklyState.GearSwordLevel = PlayerPrefs.GetInt(SaveKey + "_Sword", weeklyState.GearSwordLevel);
            weeklyState.GearArmorLevel = PlayerPrefs.GetInt(SaveKey + "_Armor", weeklyState.GearArmorLevel);
            weeklyState.GearToolLevel = PlayerPrefs.GetInt(SaveKey + "_Tool", weeklyState.GearToolLevel);
            weeklyState.GearShieldLevel = PlayerPrefs.GetInt(SaveKey + "_Shield", weeklyState.GearShieldLevel);
            weeklyState.GearBlasterLevel = PlayerPrefs.GetInt(SaveKey + "_Blaster", weeklyState.GearBlasterLevel);
            weeklyState.GearBombLevel = PlayerPrefs.GetInt(SaveKey + "_Bomb", weeklyState.GearBombLevel);
            weeklyState.GearBoostLevel = PlayerPrefs.GetInt(SaveKey + "_Boost", weeklyState.GearBoostLevel);
            _missionsCompletedCount = PlayerPrefs.GetInt(SaveKey + "_Missions", 0);
            _totalKgCollected = PlayerPrefs.GetFloat(SaveKey + "_Kg", _totalKgCollected);
            _playerCurrentHp = PlayerMaxHp;
            OnStatusMessage?.Invoke($"Partie chargée (Jour {weeklyState.CurrentDay}/7 • {weeklyState.VirtualWalletTnd:F1} TND) !");
            return true;
        }

        public void SimulateNextDay(bool missedDay)
        {
            weeklyState.CurrentDay = weeklyState.CurrentDay >= 7 ? 1 : weeklyState.CurrentDay + 1;
            if (missedDay)
            {
                weeklyState.MissedDays++;
                weeklyState.BossPowerMultiplier = 1f + weeklyState.MissedDays * 0.25f;
                OnStatusMessage?.Invoke($"Jour manqué ! Le Boss gagne en puissance (x{weeklyState.BossPowerMultiplier:F2}) !");
            }
            else
            {
                _missionStage = DailyMissionStage.GoToMapSpotInGame;
                OnStatusMessage?.Invoke($"Jour {weeklyState.CurrentDay}/7 : Nouvelles missions quotidiennes prêtes !");
            }
        }

        // Boss Equipment Shop (Scene 4 Full 5+ Gear)
        public bool BuyBossGear(string gearKind, int costTnd)
        {
            if (weeklyState.VirtualWalletTnd < costTnd) return false;
            weeklyState.VirtualWalletTnd -= costTnd;
            if (gearKind == "sword") weeklyState.GearSwordLevel++;
            else if (gearKind == "armor") weeklyState.GearArmorLevel++;
            else if (gearKind == "shield") weeklyState.GearShieldLevel++;
            else if (gearKind == "blaster") weeklyState.GearBlasterLevel++;
            else if (gearKind == "bomb") weeklyState.GearBombLevel++;
            else if (gearKind == "boost") weeklyState.GearBoostLevel++;
            else weeklyState.GearToolLevel++;
            _playerCurrentHp = PlayerMaxHp;
            Dev2AudioManager.Instance?.PlayUpgrade();
            GameplayVfxSpawner.SpawnBurst(transform.position, new Color(1f, 0.85f, 0.2f), 20, 4f, 0.16f);
            return true;
        }

        public bool CastWaterBlaster()
        {
            if (_blasterCooldown > 0f) return false;
            PollueurEnemy target = SelectedEnemy != null && Vector3.Distance(transform.position, SelectedEnemy.transform.position) <= 10.5f
                ? SelectedEnemy
                : FindNearestEnemy(10.5f);
            if (target == null)
            {
                OnStatusMessage?.Invoke("Canon à Eau prêt — approchez à moins de 10m d'un Pollueur !");
                return false;
            }
            _blasterCooldown = Mathf.Max(1.6f, 3.2f - weeklyState.GearBlasterLevel * 0.35f);
            Vector3 dir = target.transform.position - transform.position;
            dir.y = 0f;
            if (dir.sqrMagnitude > 0.01f) transform.rotation = Quaternion.LookRotation(dir.normalized);
            _activeMotion?.TriggerAttackPulse();
            float dmg = (36f + weeklyState.GearBlasterLevel * 14f) * BoostMultiplier;
            GameplayVfxSpawner.SpawnBurst(target.transform.position + Vector3.up * 0.8f, new Color(0.18f, 0.72f, 1f), 22, 4.2f, 0.18f);
            target.TakeDamage(dmg);
            if (target.IsDefeated) NotifyMonsterDefeated(target);
            OnStatusMessage?.Invoke($"Canon à Eau ! -{dmg:F0} HP sur {target.DisplayName}");
            return true;
        }

        public bool CastEcoBomb()
        {
            if (_bombCooldown > 0f) return false;
            _bombCooldown = Mathf.Max(3.0f, 6.0f - weeklyState.GearBombLevel * 0.5f);
            float dmg = (42f + weeklyState.GearBombLevel * 16f) * BoostMultiplier;
            float radius = 7.5f + weeklyState.GearBombLevel * 0.8f;
            _activeMotion?.TriggerAttackPulse();
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * 0.6f, new Color(0.22f, 0.96f, 0.45f), 34, 5.5f, 0.22f);
            int hits = 0;
            foreach (var enemy in FindObjectsByType<PollueurEnemy>())
            {
                if (enemy == null || enemy.IsDefeated) continue;
                if (Vector3.Distance(transform.position, enemy.transform.position) <= radius)
                {
                    enemy.TakeDamage(dmg);
                    hits++;
                    if (enemy.IsDefeated) NotifyMonsterDefeated(enemy);
                }
            }
            OnStatusMessage?.Invoke(hits > 0 ? $"Éco-Bombe ! {hits} cible(s) touchée(s) (-{dmg:F0} HP)" : "Éco-Bombe déclenchée !");
            return true;
        }

        public bool ActivateEnergyBoost()
        {
            if (_boostCooldown > 0f) return false;
            _boostActiveTimer = 8.0f + weeklyState.GearBoostLevel * 1.5f;
            _boostCooldown = 14.0f;
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * 0.8f, new Color(1f, 0.86f, 0.20f), 24, 4.0f, 0.16f);
            Dev2AudioManager.Instance?.PlayUpgrade();
            OnStatusMessage?.Invoke($"Boost Énergie ACTIF ({_boostActiveTimer:F0}s) : Vitesse & Attaque +50% !");
            return true;
        }

        public void RedeemPartnerReward(int costPoints, string rewardLabel)
        {
            if (weeklyState.IndividualPoints < costPoints)
            {
                OnStatusMessage?.Invoke($"Il faut {costPoints} pts pour : {rewardLabel}");
                return;
            }
            weeklyState.IndividualPoints -= costPoints;
            Dev2AudioManager.Instance?.PlayUpgrade();
            OnStatusMessage?.Invoke($"Récompense obtenue : {rewardLabel} !");
        }

        public void SetVirtualMoveInput(Vector2 input) => _virtualMoveInput = Vector2.ClampMagnitude(input, 1f);

        public void AdjustCameraZoom(float delta)
        {
            float minD = cameraMode == CameraViewMode.CollectorPOV ? 1.5f : 2.8f;
            float maxD = cameraMode == CameraViewMode.CollectorPOV ? 6.5f : 11.0f;
            cameraDistance = Mathf.Clamp(cameraDistance + delta * 3.0f, minD, maxD);
        }

        public void ToggleCameraMode()
        {
            cameraMode = cameraMode == CameraViewMode.CollectorPOV ? CameraViewMode.StrategyOrbit : CameraViewMode.CollectorPOV;
            if (cameraMode == CameraViewMode.CollectorPOV)
            {
                cameraDistance = 2.9f;
                cameraPitch = 20f;
                OnStatusMessage?.Invoke("Caméra : Sur la tête 360° (Glisser pour tourner)");
            }
            else
            {
                cameraDistance = 5.2f;
                cameraPitch = 28f;
                OnStatusMessage?.Invoke("Caméra : Vue Stratégie Libre (Glisser pour tourner)");
            }
        }

        public void SetHeatwave(bool active)
        {
            _heatwaveActive = active;
            GameEvents.RaiseHeatwaveStateChanged(active);
            OnStatusMessage?.Invoke(active ? "Alerte Canicule ! Protégez vos employés à l'ombre." : "Température normale rétablie.");
        }

        public void TriggerWorkerRest()
        {
            _workersRallied = false;
            foreach (var w in _workers)
            {
                if (w != null) w.SetRallied(false, transform);
            }
            GameEvents.RaiseWorkerRestRequested("all_workers");
            Dev2AudioManager.Instance?.PlayRafiqClip();
            OnStatusMessage?.Invoke("Employés envoyés en zone d'ombre pour se reposer.");
        }

        public void SelectEnemy(PollueurEnemy enemy)
        {
            if (_selectedEnemy != null && _selectedEnemy != enemy)
                _selectedEnemy.SetSelected(false);

            _selectedEnemy = enemy;
            if (_selectedEnemy != null)
            {
                _selectedEnemy.SetSelected(true);
                foreach (var w in _workers)
                {
                    if (w != null) w.SetPriorityTarget(_selectedEnemy);
                }
                string msg = _selectedEnemy.IsBoss
                    ? $"Boss ciblé : {_selectedEnemy.DisplayName} — Cliquez Rassembler [R] !"
                    : $"Cible : {_selectedEnemy.DisplayName} — Approchez et attaquez [E] !";
                OnStatusMessage?.Invoke(msg);
            }
        }

        public void ToggleRallyWorkers()
        {
            if (!_bossAppeared)
            {
                OnStatusMessage?.Invoke($"Battez d'abord les petits monstres ({RegularPollueursDefeated}/{_regularTotalCount}) pour appeler l'équipe contre le Boss !");
                return;
            }

            _workersRallied = !_workersRallied;
            if (_workersRallied) Dev2AudioManager.Instance?.PlayRallyHorn();
            foreach (var w in _workers)
            {
                if (w != null) w.SetRallied(_workersRallied, transform, _bossEnemy);
            }
        }

        public bool TryUpgradeCenter()
        {
            if (primaryCenter == null) return false;
            bool ok = primaryCenter.TryUpgrade(ref weeklyState.VirtualWalletTnd);
            if (ok) Dev2AudioManager.Instance?.PlayUpgrade();
            return ok;
        }

        public bool TryUpgradeWorkerEquipment()
        {
            int cost = EquipmentUpgradeCostTnd;
            if (weeklyState.VirtualWalletTnd < cost) return false;
            weeklyState.VirtualWalletTnd -= cost;
            workerEquipmentLevel++;
            foreach (var w in _workers)
            {
                if (w != null) w.SetEquipmentLevel(workerEquipmentLevel);
            }
            GameplayVfxSpawner.SpawnBurst(transform.position, new Color(0.25f, 0.90f, 0.85f), 20, 3.8f, 0.14f);
            Dev2AudioManager.Instance?.PlayUpgrade();
            return true;
        }

        public void AdjustWastePrice(float delta) => primaryCenter?.AdjustPrice(delta);

        public bool TryHireWorker()
        {
            if (workerPrefab == null || weeklyState.VirtualWalletTnd < hireWorkerCostTnd) return false;
            weeklyState.VirtualWalletTnd -= hireWorkerCostTnd;
            Vector3 spawnPos = transform.position + new Vector3(UnityEngine.Random.Range(-1.8f, 1.8f), 0f, UnityEngine.Random.Range(-1.8f, 1.8f));
            GameObject go = Instantiate(workerPrefab, spawnPos, Quaternion.identity);
            var ai = go.GetComponent<BarbechaWorkerAI>();
            if (ai != null)
            {
                ai.Initialize(this, "Employé #" + (_workers.Count + 1), _workers.Count);
                ai.SetEquipmentLevel(workerEquipmentLevel);
                ai.SetRallied(_workersRallied && _bossAppeared, transform, _bossEnemy);
                _workers.Add(ai);
            }
            Dev2AudioManager.Instance?.PlayUpgrade();
            return true;
        }

        public bool CatchNearestWaste()
        {
            WastePickupItem nearestWaste = FindNearestWaste(2.8f);
            if (nearestWaste != null && nearestWaste.Collect())
            {
                float payout = primaryCenter != null ? primaryCenter.DepositWaste(nearestWaste.Category, nearestWaste.WeightKg) : nearestWaste.BaseValueTnd;
                NotifyGarbageDeposited(payout, nearestWaste.WeightKg);
                _activeMotion?.TriggerPickupDip();
                OnStatusMessage?.Invoke($"+{payout:F1} TND ({nearestWaste.Category} ramassé !)");
                return true;
            }

            // Fallback: allow collecting Dev 1 Medina street waste items and interacting with Dev 1 zones
            if (ReLoopTN.Integration.Dev2WorldBridge.Instance != null &&
                ReLoopTN.Integration.Dev2WorldBridge.Instance.TryInteractNearestContract(gameObject))
            {
                _activeMotion?.TriggerPickupDip();
                return true;
            }
            return false;
        }

        public bool AttackNearestEnemy()
        {
            if (_playerAttackCooldown > 0f) return false;
            PollueurEnemy target = SelectedEnemy != null && Vector3.Distance(transform.position, SelectedEnemy.transform.position) <= 3.8f
                ? SelectedEnemy
                : FindNearestEnemy(3.6f);

            if (target == null) return false;

            _playerAttackCooldown = 0.32f;
            Vector3 faceDir = target.transform.position - transform.position;
            faceDir.y = 0f;
            if (faceDir.sqrMagnitude > 0.01f) transform.rotation = Quaternion.LookRotation(faceDir.normalized);

            _activeMotion?.TriggerAttackPulse();
            target.TakeDamage(PlayerAttackDamage);
            if (target.IsDefeated) NotifyMonsterDefeated(target);
            return true;
        }

        public void InteractOrAttack()
        {
            if (CatchNearestWaste()) return;
            AttackNearestEnemy();
        }

        public void NotifyGarbageDeposited(float earnedTnd, float kg)
        {
            weeklyState.VirtualWalletTnd += earnedTnd;
            _totalKgCollected += kg;
        }

        public void NotifyMonsterDefeated(PollueurEnemy enemy)
        {
            _monstersDefeated++;
            float rewardTnd = enemy != null ? enemy.DefeatRewardTnd : 10f;
            int rewardXp = enemy != null && enemy.IsBoss ? 75 : 25;
            weeklyState.VirtualWalletTnd += rewardTnd;
            _playerCurrentHp = Mathf.Min(PlayerMaxHp, _playerCurrentHp + 15f);
            SaveProgress();
            OnEnemyKilledDetailed?.Invoke(enemy, rewardTnd, rewardXp);
            if (enemy != null && !enemy.IsBoss)
                CheckBossReveal();
        }

        private WastePickupItem FindNearestWaste(float maxDist)
        {
            WastePickupItem best = null;
            float bestDist = maxDist;
            foreach (var w in FindObjectsByType<WastePickupItem>())
            {
                if (!w.IsAvailable) continue;
                float d = Vector3.Distance(transform.position, w.transform.position);
                if (d < bestDist) { bestDist = d; best = w; }
            }
            return best;
        }

        private PollueurEnemy FindNearestEnemy(float maxDist)
        {
            PollueurEnemy best = null;
            float bestDist = maxDist;
            foreach (var e in FindObjectsByType<PollueurEnemy>())
            {
                if (e.IsDefeated) continue;
                float d = Vector3.Distance(transform.position, e.transform.position);
                if (d < bestDist) { bestDist = d; best = e; }
            }
            return best;
        }

        private void Update()
        {
            if (_profileUi == null) _profileUi = FindAnyObjectByType<ProfileAndIntroUI>();
            if (_profileUi != null && _profileUi.IsBlockingGameplay)
            {
                _activeMotion?.SetState(MotionState.Idle);
                return;
            }

            if (_playerAttackCooldown > 0f) _playerAttackCooldown -= Time.deltaTime;
            if (_blasterCooldown > 0f) _blasterCooldown -= Time.deltaTime;
            if (_bombCooldown > 0f) _bombCooldown -= Time.deltaTime;
            if (_boostActiveTimer > 0f) _boostActiveTimer -= Time.deltaTime;
            if (_boostCooldown > 0f) _boostCooldown -= Time.deltaTime;

            var kb = Keyboard.current;
            Vector2 moveInput = _virtualMoveInput;
            if (kb != null)
            {
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) moveInput.y += 1f;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) moveInput.y -= 1f;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) moveInput.x += 1f;
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) moveInput.x -= 1f;

                if (kb.rKey.wasPressedThisFrame) ToggleRallyWorkers();
                if (kb.eKey.wasPressedThisFrame || kb.spaceKey.wasPressedThisFrame) InteractOrAttack();
                if (kb.cKey.wasPressedThisFrame) ToggleCameraMode();
                if (kb.vKey.wasPressedThisFrame) CastWaterBlaster();
                if (kb.bKey.wasPressedThisFrame) CastEcoBomb();
                if (kb.gKey.wasPressedThisFrame) ActivateEnergyBoost();
                if (kb.qKey.isPressed) cameraYaw = Mathf.Repeat(cameraYaw - 110f * Time.deltaTime, 360f);
            }

            HandleCameraOrbitAndTapInput();

            var mouse = Mouse.current;
            if (mouse != null)
            {
                float scroll = mouse.scroll.ReadValue().y;
                if (Mathf.Abs(scroll) > 0.01f)
                    AdjustCameraZoom(-Mathf.Sign(scroll) * 0.14f);
            }

            if (moveInput.sqrMagnitude > 0.01f)
                _tapMoveTarget = null;

            float effectiveSpeed = moveSpeed * (_boostActiveTimer > 0f ? 1.4f : 1.0f);
            Vector3 desiredVel = Vector3.zero;
            if (moveInput.sqrMagnitude > 0.01f)
            {
                Quaternion yawRot = Quaternion.Euler(0f, cameraYaw, 0f);
                Vector3 camFwd = yawRot * Vector3.forward;
                Vector3 camRight = yawRot * Vector3.right;
                desiredVel = (camFwd * moveInput.y + camRight * moveInput.x).normalized * effectiveSpeed;
            }
            else if (_tapMoveTarget.HasValue)
            {
                Vector3 toTarget = _tapMoveTarget.Value - transform.position;
                toTarget.y = 0f;
                if (toTarget.magnitude > 0.25f)
                    desiredVel = toTarget.normalized * effectiveSpeed;
                else
                    _tapMoveTarget = null;
            }

            _currentVelocity = Vector3.Lerp(_currentVelocity, desiredVel, Time.deltaTime * 11f);

            if (_currentVelocity.sqrMagnitude > 0.04f)
            {
                if (_charController != null && _charController.enabled)
                {
                    if (_charController.isGrounded && _verticalVelocity < 0f) _verticalVelocity = -2f;
                    _verticalVelocity += -18f * Time.deltaTime;
                    Vector3 step = new Vector3(_currentVelocity.x, _verticalVelocity, _currentVelocity.z) * Time.deltaTime;
                    _charController.Move(step);
                }
                else
                {
                    Vector3 nextPos = transform.position + _currentVelocity * Time.deltaTime;
                    nextPos.x = Mathf.Clamp(nextPos.x, -54f, 62f);
                    nextPos.z = Mathf.Clamp(nextPos.z, -54f, 94f);
                    transform.position = nextPos;
                }
                if (transform.position.y < -3f) transform.position = new Vector3(transform.position.x, 0.2f, transform.position.z);

                Quaternion targetRot = Quaternion.LookRotation(_currentVelocity.normalized);
                float signedTurn = Vector3.SignedAngle(transform.forward, _currentVelocity.normalized, Vector3.up) / 45f;
                _activeMotion?.SetTurnRate(signedTurn);
                transform.rotation = Quaternion.Slerp(transform.rotation, targetRot, Time.deltaTime * 12f);
                _activeMotion?.SetState(MotionState.Walk);
            }
            else
            {
                if (_charController != null && _charController.enabled)
                {
                    if (_charController.isGrounded && _verticalVelocity < 0f) _verticalVelocity = -2f;
                    _verticalVelocity += -18f * Time.deltaTime;
                    _charController.Move(new Vector3(0f, _verticalVelocity, 0f) * Time.deltaTime);
                }
                _activeMotion?.SetState(MotionState.Idle);
            }

            UpdateFlexibleCamera();
        }

        private void HandleCameraOrbitAndTapInput()
        {
            var mouse = Mouse.current;
            if (mouse != null)
            {
                if (mouse.rightButton.isPressed || mouse.middleButton.isPressed)
                {
                    ApplyOrbitDelta(mouse.delta.ReadValue());
                }
                else
                {
                    if (mouse.leftButton.wasPressedThisFrame)
                    {
                        _leftPressedOutsideUi = EventSystem.current == null || !EventSystem.current.IsPointerOverGameObject();
                        _leftPressStart = mouse.position.ReadValue();
                        _leftDraggingCamera = false;
                    }
                    else if (mouse.leftButton.isPressed && _leftPressedOutsideUi)
                    {
                        if (!_leftDraggingCamera && Vector2.Distance(mouse.position.ReadValue(), _leftPressStart) > 10f)
                            _leftDraggingCamera = true;
                        if (_leftDraggingCamera)
                            ApplyOrbitDelta(mouse.delta.ReadValue());
                    }
                    else if (mouse.leftButton.wasReleasedThisFrame && _leftPressedOutsideUi)
                    {
                        if (!_leftDraggingCamera)
                            ProcessWorldTap(mouse.position.ReadValue());
                        _leftPressedOutsideUi = false;
                        _leftDraggingCamera = false;
                    }
                }
            }

            var touchScreen = Touchscreen.current;
            if (touchScreen != null)
            {
                foreach (var touch in touchScreen.touches)
                {
                    int id = touch.touchId.ReadValue();
                    var phase = touch.phase.ReadValue();
                    Vector2 pos = touch.position.ReadValue();

                    if (phase == UnityEngine.InputSystem.TouchPhase.Began && _cameraTouchId < 0)
                    {
                        if (EventSystem.current == null || !EventSystem.current.IsPointerOverGameObject(id))
                        {
                            _cameraTouchId = id;
                            _lastTouchCamPos = pos;
                            _leftPressStart = pos;
                            _leftDraggingCamera = false;
                        }
                    }
                    else if (id == _cameraTouchId && phase == UnityEngine.InputSystem.TouchPhase.Moved)
                    {
                        if (!_leftDraggingCamera && Vector2.Distance(pos, _leftPressStart) > 10f)
                            _leftDraggingCamera = true;
                        if (_leftDraggingCamera)
                            ApplyOrbitDelta(pos - _lastTouchCamPos);
                        _lastTouchCamPos = pos;
                    }
                    else if (id == _cameraTouchId && (phase == UnityEngine.InputSystem.TouchPhase.Ended || phase == UnityEngine.InputSystem.TouchPhase.Canceled))
                    {
                        if (!_leftDraggingCamera)
                            ProcessWorldTap(pos);
                        _cameraTouchId = -1;
                        _leftDraggingCamera = false;
                    }
                }
            }
        }

        private void ApplyOrbitDelta(Vector2 delta)
        {
            cameraYaw = Mathf.Repeat(cameraYaw + delta.x * cameraSensitivity, 360f);
            float minPitch = cameraMode == CameraViewMode.CollectorPOV ? 4f : 10f;
            float maxPitch = cameraMode == CameraViewMode.CollectorPOV ? 58f : 65f;
            cameraPitch = Mathf.Clamp(cameraPitch - delta.y * cameraSensitivity, minPitch, maxPitch);
        }

        private void ProcessWorldTap(Vector2 screenPos)
        {
            if (_mainCam == null) return;
            Ray ray = _mainCam.ScreenPointToRay(screenPos);
            if (!Physics.Raycast(ray, out RaycastHit hit, 100f)) return;

            var enemy = hit.collider.GetComponentInParent<PollueurEnemy>();
            if (enemy != null && !enemy.IsDefeated)
            {
                SelectEnemy(enemy);
                return;
            }

            var center = hit.collider.GetComponentInParent<RecyclingCenterPoint>();
            if (center != null)
            {
                if (TryUpgradeCenter())
                    OnStatusMessage?.Invoke($"Centre amélioré au niveau {center.Level} !");
                else
                    OnStatusMessage?.Invoke(center.Level >= center.MaxLevel ? "Centre déjà au niveau MAX !" : $"Il faut {center.UpgradeCostTnd} TND pour améliorer.");
                return;
            }

            var worker = hit.collider.GetComponentInParent<BarbechaWorkerAI>();
            if (worker != null)
            {
                if (_bossAppeared)
                {
                    worker.SetRallied(!worker.IsRallied, transform, _bossEnemy);
                    OnStatusMessage?.Invoke(worker.IsRallied ? "Employé rallié contre le Boss !" : "Employé retourné à la collecte.");
                }
                else
                {
                    OnStatusMessage?.Invoke("Cet employé collecte les déchets — battez les petits monstres pour appeler l'équipe contre le Boss !");
                }
                return;
            }

            _tapMoveTarget = new Vector3(hit.point.x, 0f, hit.point.z);
        }

        private void UpdateFlexibleCamera()
        {
            if (_mainCam == null) return;

            RefreshRoleVisibility();
            Quaternion orbitRot = Quaternion.Euler(cameraPitch, cameraYaw, 0f);

            // Both modes keep the camera cleanly centered over/on top of the character's head with 360-degree free orbit
            Vector3 headPivot = transform.position + Vector3.up * (cameraMode == CameraViewMode.CollectorPOV ? 1.95f : 1.75f);
            Vector3 backDir = -(orbitRot * Vector3.forward);
            float resolvedDist = cameraDistance;

            int hitCount = Physics.SphereCastNonAlloc(headPivot, 0.22f, backDir, _camHits, cameraDistance, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < hitCount; i++)
            {
                var hit = _camHits[i];
                if (hit.collider == null || hit.collider.transform.IsChildOf(transform)) continue;
                Vector3 sz = hit.collider.bounds.size;
                if (sz.y < 3.2f || (sz.x < 1.6f && sz.z < 1.6f) || hit.collider.bounds.min.y > 2.2f) continue;
                float candidate = Mathf.Max(1.4f, hit.distance - 0.30f);
                if (candidate < resolvedDist) resolvedDist = candidate;
            }

            Vector3 desiredPos = headPivot + backDir * resolvedDist;
            desiredPos.y = Mathf.Max(1.25f, desiredPos.y);

            _mainCam.transform.position = Vector3.Lerp(_mainCam.transform.position, desiredPos, 1f - Mathf.Exp(-14f * Time.deltaTime));
            _mainCam.transform.LookAt(headPivot + Vector3.down * 0.12f);
        }
    }
}
