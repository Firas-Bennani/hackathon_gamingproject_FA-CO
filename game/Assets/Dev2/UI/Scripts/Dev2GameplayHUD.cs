using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Modern ReLoop TN HUD (1280x720 scaled, mobile & PC friendly):
    /// - Game Start welcome screen -> Profile Selector -> 4-step Intro
    /// - Top-left Avatar Badge + Daily Missions card, top currency pills, top-right Radar Minimap
    /// - Toggleable Tactical Avatar Card ([P] + Menu) that also auto-appears on Monster/Boss kill
    /// - Full Isometric 3D Interactive Map ([M]), Inventory ([I]), District Progression, Combat Telemetry
    /// </summary>
    public class Dev2GameplayHUD : MonoBehaviour
    {
        [SerializeField] private ReLoopSquadSandboxController controller;
        [SerializeField] private bool showProfileScreenOnStart = true;

        // Top Bar & Left Player / Mission Cards
        private Text _playerBadgeText;
        private Image _playerXpFill;
        private Text _currencyTndText;
        private Text _currencyEcoText;
        private Text _currencyPtsText;
        private Text _miniMissionText;
        private GameObject _miniMissionCard;

        // Combat & Objective Banners
        private Text _objectiveText;
        private GameObject _objectiveRoot;
        private Text _bossText;
        private Image _bossFill;
        private GameObject _bossBarRoot;
        private GameObject _combatCardRoot;
        private Text _combatText;
        private Image _combatEnemyFill;

        // Bottom Dock & Action Controls
        private Text _rallyBtnText;
        private Text _genderBtnText;
        private Text _cameraModeBtnText;
        private Text _upgradeCenterText;
        private Text _upgradeGearText;
        private Text _priceSplitText;
        private Text _toastText;
        private Text _catchBtnText;
        private Text _attackBtnText;
        private GameObject _gameplayHudLayer;
        private GameObject _toastRoot;
        private GameObject _manageDrawer;
        private GameObject _pauseMenuModal;
        private GameObject _celebrationModal;
        private Button _catchGarbageBtn;
        private Button _attackMonsterBtn;

        // Sub-systems
        private MobileTouchJoystick _joystick;
        private ScannerAndSortingUI _scannerSorting;
        private HandoverAndHeatUI _handoverHeat;
        private ProfileAndIntroUI _profileIntro;
        private DailyMissionAndShopUI _missionsShop;
        private AvatarCardUI _avatarCard;
        private StrategicMapAndInventoryUI _mapInventory;

        private float _toastTimer;
        private bool _celebrationShown;

        private void OnEnable()
        {
            GameEvents.OnPollueurDefeated += HandleEnemyDefeated;
            GameEvents.OnCitizenLevelUp += HandleLevelUp;
            if (controller != null) controller.OnStatusMessage += ShowToast;
        }

        private void OnDisable()
        {
            GameEvents.OnPollueurDefeated -= HandleEnemyDefeated;
            GameEvents.OnCitizenLevelUp -= HandleLevelUp;
            if (controller != null) controller.OnStatusMessage -= ShowToast;
        }

        private void Start()
        {
            if (controller == null)
            {
                controller = FindAnyObjectByType<ReLoopSquadSandboxController>();
                if (controller != null) controller.OnStatusMessage += ShowToast;
            }

            if (FindAnyObjectByType<Dev2AudioManager>() == null)
            {
                var audioGo = new GameObject("Dev2_AudioManager");
                audioGo.AddComponent<Dev2AudioManager>();
            }

            EnsureEventSystem();
            BuildModernMobileHud();
        }

        private void HandleEnemyDefeated(string enemyName)
        {
            ShowToast($"{enemyName} vaincu ! (+TND & Points Citoyen)");
            if (controller != null && controller.BossEnemy != null && controller.BossEnemy.IsDefeated && !_celebrationShown && _celebrationModal != null)
            {
                _celebrationShown = true;
                _celebrationModal.SetActive(true);
            }
        }

        private void HandleLevelUp(string newTitle) => ShowToast($"Niveau supérieur : {newTitle} !");

        public void ShowToast(string message)
        {
            if (_toastText == null || _toastRoot == null) return;
            _toastText.text = message;
            _toastRoot.SetActive(true);
            _toastTimer = 3.2f;
        }

        private void EnsureEventSystem()
        {
            if (FindAnyObjectByType<EventSystem>() != null) return;
            var esGo = new GameObject("EventSystem");
            esGo.AddComponent<EventSystem>();
            esGo.AddComponent<InputSystemUIInputModule>();
        }

        private void BuildModernMobileHud()
        {
            var canvasGo = new GameObject("Dev2_MobileHUD_Canvas");
            canvasGo.transform.SetParent(transform, false);
            var canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            var scaler = canvasGo.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1280, 720);
            scaler.matchWidthOrHeight = 0.5f;
            canvasGo.AddComponent<GraphicRaycaster>();

            var hudLayerGo = new GameObject("GameplayHudLayer");
            hudLayerGo.transform.SetParent(canvasGo.transform, false);
            var hrt = hudLayerGo.AddComponent<RectTransform>();
            hrt.anchorMin = Vector2.zero; hrt.anchorMax = Vector2.one;
            hrt.offsetMin = Vector2.zero; hrt.offsetMax = Vector2.zero;
            _gameplayHudLayer = hudLayerGo;
            Transform hudRoot = hudLayerGo.transform;

            // 1. Sleek Top-Left Player Avatar Pill (Ref Image 5) — clickable to open Avatar Card!
            var avatarPill = Dev2UiBuilder.CreatePanel(hudRoot, "PlayerAvatarPill", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(14, -10), new Vector2(270, 56), new Color(0.05f, 0.08f, 0.13f, 0.90f));
            var avatarBtn = avatarPill.AddComponent<Button>();
            avatarBtn.onClick.AddListener(() => _avatarCard?.ToggleFromMenu());

            var avatarCircle = Dev2UiBuilder.CreatePanel(avatarPill.transform, "AvatarCircle", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(8, 0), new Vector2(42, 42), new Color(0.14f, 0.60f, 0.36f), true, false);
            avatarCircle.GetComponent<Image>().sprite = Dev2UiBuilder.CircleSprite;
            Dev2UiBuilder.CreateText(avatarCircle.transform, 14, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Color.white, "EMP").fontStyle = FontStyle.Bold;

            _playerBadgeText = Dev2UiBuilder.CreateText(avatarPill.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0.38f), new Vector2(1, 1), new Vector2(58, 0), new Vector2(-8, -5), Color.white, "ReLooper • Niv.1");
            _playerBadgeText.fontStyle = FontStyle.Bold;
            _playerXpFill = Dev2UiBuilder.CreateProgressBar(avatarPill.transform, "TopXpBar", new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(24, 8), new Vector2(-70, 10), new Color(0.12f, 0.16f, 0.22f), new Color(0.24f, 0.88f, 0.44f));

            // 2. Top-Center Sleek Currency Pills (TND / Eco / Points) (Ref Image 5)
            BuildCurrencyPills(hudRoot);

            // 3. Top-Right Utility Icon Buttons (Scan, QR, Chaleur, Vue, Carte, Menu)
            Dev2UiBuilder.CreateButton(hudRoot, "Scan", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-418, -12), new Vector2(68, 42), new Color(0.14f, 0.48f, 0.74f, 0.94f), () => _scannerSorting?.OpenScanner(), 13);
            Dev2UiBuilder.CreateButton(hudRoot, "QR", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-344, -12), new Vector2(50, 42), new Color(0.22f, 0.38f, 0.66f, 0.94f), () => _handoverHeat?.OpenHandover(), 13);
            Dev2UiBuilder.CreateButton(hudRoot, "Chaleur", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-264, -12), new Vector2(74, 42), new Color(0.80f, 0.42f, 0.12f, 0.94f), () => _handoverHeat?.OpenHeatSafety(), 13);
            var camBtn = Dev2UiBuilder.CreateButton(hudRoot, "Vue [C]", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-162, -12), new Vector2(96, 42), new Color(0.16f, 0.48f, 0.48f, 0.94f), () => controller?.ToggleCameraMode(), 13);
            _cameraModeBtnText = camBtn.GetComponentInChildren<Text>();
            Dev2UiBuilder.CreateButton(hudRoot, "+", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-124, -12), new Vector2(32, 42), new Color(0.20f, 0.26f, 0.34f, 0.94f), () => controller?.AdjustCameraZoom(-0.14f), 17);
            Dev2UiBuilder.CreateButton(hudRoot, "-", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-88, -12), new Vector2(32, 42), new Color(0.20f, 0.26f, 0.34f, 0.94f), () => controller?.AdjustCameraZoom(0.14f), 17);
            Dev2UiBuilder.CreateButton(hudRoot, "Menu", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-14, -12), new Vector2(68, 42), new Color(0.28f, 0.32f, 0.40f, 0.95f), TogglePauseMenu, 14);

            // 4. Compact Top-Left Daily Missions Tracker Card (Ref Image 5)
            _miniMissionCard = Dev2UiBuilder.CreatePanel(hudRoot, "DailyMissionsMiniCard", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(14, -74), new Vector2(268, 128), new Color(0.05f, 0.08f, 0.13f, 0.84f));
            Dev2UiBuilder.CreateText(_miniMissionCard.transform, 15, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(0.75f, 1), new Vector2(12, -30), new Vector2(-4, -8), new Color(1f, 0.84f, 0.26f), "! Missions du jour").fontStyle = FontStyle.Bold;
            Dev2UiBuilder.CreateButton(_miniMissionCard.transform, "Ouvrir", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-8, -6), new Vector2(62, 24), new Color(0.16f, 0.56f, 0.38f), () => _missionsShop?.OpenMissions(), 11);
            _miniMissionText = Dev2UiBuilder.CreateText(_miniMissionCard.transform, 13, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(1, 1), new Vector2(12, 8), new Vector2(-10, -34), new Color(0.90f, 0.96f, 1f));

            // 5. Objective Banner / Combat Telemetry / Boss HP Bar
            _objectiveRoot = Dev2UiBuilder.CreatePanel(hudRoot, "ObjectivePill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -66), new Vector2(540, 34), new Color(0.05f, 0.14f, 0.18f, 0.88f));
            _objectiveText = Dev2UiBuilder.CreateText(_objectiveRoot.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(12, 2), new Vector2(-12, -2), new Color(0.78f, 0.98f, 1f));
            _objectiveText.fontStyle = FontStyle.Bold;

            _bossBarRoot = Dev2UiBuilder.CreatePanel(hudRoot, "BossHpPanel", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -66), new Vector2(460, 52), new Color(0.20f, 0.04f, 0.06f, 0.95f));
            _bossText = Dev2UiBuilder.CreateText(_bossBarRoot.transform, 16, TextAnchor.UpperCenter, new Vector2(0, 0.45f), new Vector2(1, 1), new Vector2(10, 0), new Vector2(-10, -4), new Color(1f, 0.90f, 0.90f));
            _bossText.fontStyle = FontStyle.Bold;
            _bossFill = Dev2UiBuilder.CreateProgressBar(_bossBarRoot.transform, "BossFillBar", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 8), new Vector2(420, 14), new Color(0.26f, 0.08f, 0.08f), new Color(0.92f, 0.24f, 0.24f));
            _bossBarRoot.SetActive(false);

            // Targeted Pollueur Combat Telemetry Card (Section 3)
            _combatCardRoot = Dev2UiBuilder.CreatePanel(hudRoot, "EnemyCombatCard", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -106), new Vector2(420, 56), new Color(0.14f, 0.06f, 0.08f, 0.92f));
            _combatText = Dev2UiBuilder.CreateText(_combatCardRoot.transform, 14, TextAnchor.UpperCenter, new Vector2(0, 0.44f), new Vector2(1, 1), new Vector2(10, 0), new Vector2(-10, -4), new Color(1f, 0.92f, 0.80f));
            _combatText.fontStyle = FontStyle.Bold;
            _combatEnemyFill = Dev2UiBuilder.CreateProgressBar(_combatCardRoot.transform, "EnemyHpBar", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 8), new Vector2(380, 12), new Color(0.24f, 0.10f, 0.10f), new Color(0.95f, 0.46f, 0.18f));
            _combatCardRoot.SetActive(false);

            // 6. Bottom-Left Circular Touch Joystick (Ref Image 5)
            var joyBg = Dev2UiBuilder.CreatePanel(hudRoot, "TouchJoystickBg", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(24, 24), new Vector2(124, 124), new Color(0.06f, 0.10f, 0.15f, 0.66f), false, false);
            joyBg.GetComponent<Image>().sprite = Dev2UiBuilder.CircleSprite;
            var joyHandle = Dev2UiBuilder.CreatePanel(joyBg.transform, "TouchJoystickHandle", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(54, 54), new Color(0.24f, 0.86f, 0.54f, 0.94f), false, false);
            joyHandle.GetComponent<Image>().sprite = Dev2UiBuilder.CircleSprite;
            _joystick = joyBg.AddComponent<MobileTouchJoystick>();
            _joystick.Initialize(joyBg.GetComponent<RectTransform>(), joyHandle.GetComponent<RectTransform>(), 44f);

            // 7. Right-Side Glowing Circular Action Buttons (Ref Image 5)
            _catchGarbageBtn = Dev2UiBuilder.CreateCircleButton(
                hudRoot,
                "RAMASSER\nDéchet",
                new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0),
                new Vector2(-24, 96), 112f,
                new Color(0.10f, 0.56f, 0.30f, 0.96f),
                new Color(0.32f, 1f, 0.62f, 0.98f),
                () => controller?.CatchNearestWaste(),
                15);
            _catchBtnText = _catchGarbageBtn.GetComponentInChildren<Text>();
            _catchGarbageBtn.gameObject.SetActive(false);

            _attackMonsterBtn = Dev2UiBuilder.CreateCircleButton(
                hudRoot,
                "ATTAQUER\nMonstre",
                new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0),
                new Vector2(-24, 218), 104f,
                new Color(0.76f, 0.18f, 0.20f, 0.96f),
                new Color(1f, 0.46f, 0.42f, 0.98f),
                () => controller?.AttackNearestEnemy(),
                14);
            _attackBtnText = _attackMonsterBtn.GetComponentInChildren<Text>();
            _attackMonsterBtn.gameObject.SetActive(false);

            // 8. Modern Bottom-Center Dock (Ref Image 5 + Avatar Card + H/F + Rally + Centre)
            var dock = Dev2UiBuilder.CreatePanel(hudRoot, "BottomActionDock", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 12), new Vector2(780, 62), new Color(0.04f, 0.07f, 0.12f, 0.92f));

            Dev2UiBuilder.CreateButton(dock.transform, "[+] Inventaire", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(12, 0), new Vector2(114, 44), new Color(0.14f, 0.22f, 0.30f), () => _mapInventory?.OpenInventory(), 13, false);
            Dev2UiBuilder.CreateButton(dock.transform, "★ Progrès", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(132, 0), new Vector2(106, 44), new Color(0.14f, 0.22f, 0.30f), () => _mapInventory?.OpenProgression(), 13, false);
            Dev2UiBuilder.CreateButton(dock.transform, "♦ Avatar [P]", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(244, 0), new Vector2(112, 44), new Color(0.16f, 0.46f, 0.72f), () => _avatarCard?.ToggleFromMenu(), 13, false);

            var genderBtn = Dev2UiBuilder.CreateButton(dock.transform, "H/F", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(362, 0), new Vector2(88, 44), new Color(0.18f, 0.48f, 0.54f), () =>
            {
                if (controller == null) return;
                var next = controller.ActiveWorkerGender == WorkerGender.Male ? WorkerGender.Female : WorkerGender.Male;
                controller.SetWorkerGender(next);
                ShowToast(next == WorkerGender.Male ? "Avatar : Employé Homme" : "Avatar : Employée Femme");
            }, 13, false);
            _genderBtnText = genderBtn.GetComponentInChildren<Text>();

            var rallyBtn = Dev2UiBuilder.CreateButton(dock.transform, "Rassembler [R]", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(456, 0), new Vector2(188, 44), new Color(0.86f, 0.42f, 0.10f), () =>
            {
                controller?.ToggleRallyWorkers();
                if (controller != null && controller.BossAppeared)
                    ShowToast(controller.WorkersRallied ? "Équipe rassemblée contre le Boss !" : "Employés retournés collecter.");
            }, 13);
            _rallyBtnText = rallyBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(dock.transform, "Centre ▲", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-12, 0), new Vector2(114, 44), new Color(0.16f, 0.60f, 0.40f), () =>
            {
                if (_manageDrawer != null) _manageDrawer.SetActive(!_manageDrawer.activeSelf);
            }, 14);

            // 9. Collapsible Center & Equipment Drawer
            _manageDrawer = Dev2UiBuilder.CreatePanel(hudRoot, "ManageDrawer", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 82), new Vector2(430, 244), new Color(0.05f, 0.09f, 0.13f, 0.96f));
            var cBtn = Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Améliorer Centre", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -14), new Vector2(392, 42), new Color(0.14f, 0.48f, 0.65f), () =>
            {
                if (controller != null && controller.TryUpgradeCenter())
                    ShowToast($"Centre amélioré au niveau {controller.PrimaryCenter.Level} !");
                else
                    ShowToast("Solde TND insuffisant ou niveau max.");
            }, 15);
            _upgradeCenterText = cBtn.GetComponentInChildren<Text>();

            var gBtn = Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Équiper Employés", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -64), new Vector2(392, 42), new Color(0.24f, 0.56f, 0.30f), () =>
            {
                if (controller != null && controller.TryUpgradeWorkerEquipment())
                    ShowToast($"Équipement employé niveau {controller.WorkerEquipmentLevel} !");
                else
                    ShowToast("Solde TND insuffisant pour équiper.");
            }, 15);
            _upgradeGearText = gBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Recruter (20 TND)", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(18, -114), new Vector2(188, 40), new Color(0.20f, 0.56f, 0.46f), () =>
            {
                if (controller != null && controller.TryHireWorker()) ShowToast("Nouvel employé recruté !");
                else ShowToast("Il faut 20 TND pour recruter.");
            }, 14);
            Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Prix +0.5 TND/kg", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-18, -114), new Vector2(188, 40), new Color(0.66f, 0.48f, 0.16f), () =>
            {
                controller?.AdjustWastePrice(0.5f);
                ShowToast("Tarif augmenté (+0.5 TND/kg) !");
            }, 14);

            _priceSplitText = Dev2UiBuilder.CreateText(_manageDrawer.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(1, 0.34f), new Vector2(18, 10), new Vector2(-18, -4), new Color(0.84f, 0.95f, 0.86f));
            _manageDrawer.SetActive(false);

            // 10. Toast Banner
            _toastRoot = Dev2UiBuilder.CreatePanel(canvasGo.transform, "ToastBanner", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 82), new Vector2(620, 40), new Color(0.05f, 0.14f, 0.10f, 0.94f));
            _toastText = Dev2UiBuilder.CreateText(_toastRoot.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(12, 2), new Vector2(-12, -2), new Color(0.86f, 1f, 0.88f));
            _toastText.fontStyle = FontStyle.Bold;
            _toastRoot.SetActive(false);

            // 11. Modals & Connected Modules
            BuildPauseAndCelebration(canvasGo.transform);

            _scannerSorting = gameObject.AddComponent<ScannerAndSortingUI>();
            _scannerSorting.Build(canvasGo.transform);

            _handoverHeat = gameObject.AddComponent<HandoverAndHeatUI>();
            _handoverHeat.Build(canvasGo.transform, controller);

            _missionsShop = gameObject.AddComponent<DailyMissionAndShopUI>();
            _missionsShop.Build(canvasGo.transform, controller);

            _mapInventory = gameObject.AddComponent<StrategicMapAndInventoryUI>();
            _mapInventory.Build(
                hudRoot,
                canvasGo.transform,
                controller,
                () => _missionsShop?.OpenShop(),
                () => _missionsShop?.OpenPartnerRewards(),
                () => _missionsShop?.OpenMissions());

            _avatarCard = gameObject.AddComponent<AvatarCardUI>();
            _avatarCard.Build(canvasGo.transform, controller, () => _mapInventory?.OpenInventory());

            _profileIntro = gameObject.AddComponent<ProfileAndIntroUI>();
            _profileIntro.Build(canvasGo.transform, controller, showProfileScreenOnStart);
        }

        private void BuildCurrencyPills(Transform root)
        {
            var tndPill = Dev2UiBuilder.CreatePanel(root, "TndPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-248, -12), new Vector2(138, 40), new Color(0.05f, 0.08f, 0.13f, 0.90f));
            _currencyTndText = Dev2UiBuilder.CreateText(tndPill.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(8, 2), new Vector2(-8, -2), new Color(1f, 0.86f, 0.30f), "50.0 TND");
            _currencyTndText.fontStyle = FontStyle.Bold;

            var ecoPill = Dev2UiBuilder.CreatePanel(root, "EcoPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-98, -12), new Vector2(138, 40), new Color(0.05f, 0.08f, 0.13f, 0.90f));
            _currencyEcoText = Dev2UiBuilder.CreateText(ecoPill.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(8, 2), new Vector2(-8, -2), new Color(0.45f, 0.98f, 0.56f), "♻ 0 Éco");
            _currencyEcoText.fontStyle = FontStyle.Bold;

            var ptsPill = Dev2UiBuilder.CreatePanel(root, "PtsPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(52, -12), new Vector2(138, 40), new Color(0.05f, 0.08f, 0.13f, 0.90f));
            _currencyPtsText = Dev2UiBuilder.CreateText(ptsPill.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(8, 2), new Vector2(-8, -2), new Color(0.75f, 0.92f, 1f), "★ 0 pts");
            _currencyPtsText.fontStyle = FontStyle.Bold;
        }

        private void BuildPauseAndCelebration(Transform root)
        {
            _pauseMenuModal = Dev2UiBuilder.CreatePanel(root, "PauseMenuModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(460, 440), new Color(0.05f, 0.08f, 0.12f, 0.97f));
            Dev2UiBuilder.CreateText(_pauseMenuModal.transform, 26, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -60), new Vector2(-16, -16), Color.white, "RELOOP TN — MENU").fontStyle = FontStyle.Bold;

            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "▶ Reprendre", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 108), new Vector2(320, 44), new Color(0.18f, 0.72f, 0.30f), TogglePauseMenu, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "♦ Voir Carte Avatar [P]", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 56), new Vector2(320, 44), new Color(0.16f, 0.50f, 0.78f), () => { TogglePauseMenu(); _avatarCard?.ToggleFromMenu(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "◈ Carte Stratégique [M]", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 4), new Vector2(320, 44), new Color(0.14f, 0.58f, 0.44f), () => { TogglePauseMenu(); _mapInventory?.ToggleFullMap(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "[+] Inventaire & Boutique", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -48), new Vector2(320, 44), new Color(0.68f, 0.46f, 0.14f), () => { TogglePauseMenu(); _mapInventory?.OpenInventory(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "♥ Écran d'Accueil (Game Start)", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -100), new Vector2(320, 44), new Color(0.24f, 0.38f, 0.58f), () => { controller?.SaveProgress(); TogglePauseMenu(); _profileIntro?.OpenStartScreen(); }, 16);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "♪ Son On / Off", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -152), new Vector2(320, 44), new Color(0.28f, 0.34f, 0.42f), () =>
            {
                if (Dev2AudioManager.Instance != null)
                {
                    Dev2AudioManager.Instance.SetMuted(!Dev2AudioManager.Instance.IsMuted);
                    ShowToast(Dev2AudioManager.Instance.IsMuted ? "Audio coupé." : "Audio activé.");
                }
            }, 17);
            _pauseMenuModal.SetActive(false);

            _celebrationModal = Dev2UiBuilder.CreatePanel(root, "CelebrationModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(580, 300), new Color(0.06f, 0.22f, 0.12f, 0.97f));
            Dev2UiBuilder.CreateText(_celebrationModal.transform, 28, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(20, -68), new Vector2(-20, -18), new Color(0.85f, 1f, 0.65f), "MÉDINA RESTAURÉE !").fontStyle = FontStyle.Bold;
            Dev2UiBuilder.CreateText(_celebrationModal.transform, 19, TextAnchor.MiddleCenter, new Vector2(0, 0.34f), new Vector2(1, 0.74f), new Vector2(24, 0), new Vector2(-24, 0), Color.white, "Le Plastic Monster est vaincu ! Choisissez comment utiliser vos récompenses.");
            Dev2UiBuilder.CreateButton(_celebrationModal.transform, "Récompenses & Partenaires", new Vector2(0.34f, 0), new Vector2(0.34f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(260, 48), new Color(0.16f, 0.54f, 0.76f), () => { _celebrationModal.SetActive(false); _missionsShop?.OpenPartnerRewards(); }, 17);
            Dev2UiBuilder.CreateButton(_celebrationModal.transform, "Continuer", new Vector2(0.76f, 0), new Vector2(0.76f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(180, 48), new Color(0.18f, 0.70f, 0.32f), () => _celebrationModal.SetActive(false), 17);
            _celebrationModal.SetActive(false);
        }

        private void TogglePauseMenu()
        {
            if (_pauseMenuModal == null) return;
            bool next = !_pauseMenuModal.activeSelf;
            _pauseMenuModal.SetActive(next);
            Time.timeScale = next ? 0f : 1f;
        }

        private void Update()
        {
            if (_toastTimer > 0f)
            {
                _toastTimer -= Time.unscaledDeltaTime;
                if (_toastTimer <= 0f && _toastRoot != null) _toastRoot.SetActive(false);
            }

            if (controller == null) return;

            bool showGameplayHud = (_profileIntro == null || !_profileIntro.IsBlockingGameplay)
                                   && (_mapInventory == null || !_mapInventory.IsFullMapOpen);
            if (_gameplayHudLayer != null && _gameplayHudLayer.activeSelf != showGameplayHud)
                _gameplayHudLayer.SetActive(showGameplayHud);

            // Shortcuts when not blocked by Start/Profile screen
            var kb = Keyboard.current;
            if (kb != null && (_profileIntro == null || !_profileIntro.IsBlockingGameplay))
            {
                if (kb.mKey.wasPressedThisFrame) _mapInventory?.ToggleFullMap();
                if (kb.pKey.wasPressedThisFrame) _avatarCard?.ToggleFromMenu();
                if (kb.iKey.wasPressedThisFrame) _mapInventory?.OpenInventory();
            }

            if (_joystick != null)
                controller.SetVirtualMoveInput(_joystick.Direction);

            // Top-left Avatar & top currency pills
            if (_playerBadgeText != null)
                _playerBadgeText.text = $"ReLooper • Niv.{controller.PlayerLevel} ({controller.CitizenTitle})";
            if (_playerXpFill != null)
                _playerXpFill.fillAmount = (float)controller.XpIntoLevel / controller.XpPerLevel;

            if (_currencyTndText != null) _currencyTndText.text = $"{controller.TndBalance:F1} TND";
            if (_currencyEcoText != null) _currencyEcoText.text = $"♻ {controller.EcoLeaves} Éco";
            if (_currencyPtsText != null) _currencyPtsText.text = $"★ {controller.CitizenPoints} pts";

            if (_miniMissionText != null)
            {
                _miniMissionText.text =
                    $"• Nettoyer la Médina\n   Pollueurs : {controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}\n" +
                    $"• Mission Jour {controller.WeeklyState.CurrentDay}/7 :\n   {controller.MissionStage}\n" +
                    $"• Médina : {controller.RestorationPercent:F0}% restaurée";
            }

            if (_cameraModeBtnText != null)
                _cameraModeBtnText.text = controller.CameraMode == CameraViewMode.CollectorPOV ? "Ramasseur" : "Stratégie";

            if (_genderBtnText != null)
                _genderBtnText.text = controller.ActiveWorkerGender == WorkerGender.Male ? "♂ Homme" : "♀ Femme";

            _rallyBtnText.text = !controller.BossAppeared
                ? $"Rassembler [{controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}]"
                : (controller.WorkersRallied ? $"Attaque ({controller.RalliedWorkersCount}) [R]" : "Rassembler BOSS [R]");

            WastePickupItem nearWaste = controller.NearestCatchableWaste;
            if (_catchGarbageBtn != null)
            {
                bool showCatch = nearWaste != null;
                _catchGarbageBtn.gameObject.SetActive(showCatch);
                if (showCatch)
                {
                    _catchBtnText.text = $"RAMASSER\n({nearWaste.Category})";
                    float pulse = 1f + Mathf.Sin(Time.time * 6f) * 0.045f;
                    _catchGarbageBtn.transform.localScale = Vector3.one * pulse;
                }
            }

            PollueurEnemy nearEnemy = controller.NearestAttackableEnemy;
            if (_attackMonsterBtn != null)
            {
                bool showAtk = nearEnemy != null;
                _attackMonsterBtn.gameObject.SetActive(showAtk);
                if (showAtk)
                    _attackBtnText.text = $"ATTAQUER\n{nearEnemy.DisplayName}";
            }

            // Combat Telemetry Card for selected/nearby Pollueur
            PollueurEnemy activeTarget = controller.SelectedEnemy ?? nearEnemy;
            if (_combatCardRoot != null)
            {
                bool showCombat = activeTarget != null && !activeTarget.IsDefeated && !activeTarget.IsBoss;
                _combatCardRoot.SetActive(showCombat);
                if (showCombat)
                {
                    _combatText.text = $"⚔ {activeTarget.DisplayName} [{activeTarget.MaterialType}] • {Mathf.CeilToInt(activeTarget.CurrentHp)}/{Mathf.CeilToInt(activeTarget.MaxHp)} HP • Dégâts: {controller.PlayerAttackDamage:F0}";
                    _combatEnemyFill.fillAmount = activeTarget.HpRatio;
                }
            }

            var center = controller.PrimaryCenter;
            if (center != null)
            {
                _upgradeCenterText.text = center.Level >= center.MaxLevel
                    ? $"Centre MAX (Lv.{center.Level}) - {center.EffectivePricePerKg:F1} TND/kg"
                    : $"Améliorer Centre Lv.{center.Level}->{center.Level + 1} ({center.UpgradeCostTnd} TND)";

                PriceBreakdown split = center.GetLatestPriceBreakdown(1f);
                _priceSplitText.text = $"Tarif : {center.EffectivePricePerKg:F2} TND/kg\nSplit : {split.WorkerSharePercent}% Empl. • {split.SocialProtectionPercent}% Soc. • {split.EquipmentSafetyPercent}% Équip. • {split.PlatformSharePercent}% ReLoop";
            }

            _upgradeGearText.text = $"Équiper Employés Lv.{controller.WorkerEquipmentLevel} ({controller.EquipmentUpgradeCostTnd} TND)";

            if (controller.BossAppeared && controller.BossEnemy != null && !controller.BossEnemy.IsDefeated)
            {
                _objectiveRoot?.SetActive(false);
                _bossBarRoot?.SetActive(true);
                _bossText.text = $"{controller.BossEnemy.DisplayName} (x{controller.WeeklyState.BossPowerMultiplier:F1})  —  {Mathf.CeilToInt(controller.BossEnemy.CurrentHp)} / {Mathf.CeilToInt(controller.BossEnemy.MaxHp)} HP";
                _bossFill.fillAmount = controller.BossEnemy.HpRatio;
            }
            else if (!controller.BossAppeared)
            {
                _bossBarRoot?.SetActive(false);
                _objectiveRoot?.SetActive(true);
                _objectiveText.text = $"Objectif : Battez les 5 petits Pollueurs ({controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}) pour révéler le Boss !";
            }
            else
            {
                _bossBarRoot?.SetActive(false);
                _objectiveRoot?.SetActive(false);
            }
        }
    }
}
