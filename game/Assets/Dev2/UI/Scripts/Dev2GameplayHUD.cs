using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Unified Gamified Medina Eco-Adventure HUD:
    /// - Warm Tunisian Sidi Bou Said Navy, Gold Ochre & Eco Emerald cards
    /// - Player Medallion + Quest Tracker + Resource Pills + Non-overlapping Top Actions + Radar Minimap
    /// - Active Scene 4 Combat Skills (Canon [V], Bombe [B], Boost [G]) + Scene 3 Zone Challenge
    /// - Full Modals: Start Screen, Intro, Tactical Card, Missions, Shop, Rewards, Map, Inventory, Scanner, Handover, Heat
    /// </summary>
    public class Dev2GameplayHUD : MonoBehaviour
    {
        [SerializeField] private ReLoopSquadSandboxController controller;
        [SerializeField] private bool showProfileScreenOnStart = true;

        private Text _playerBadgeText;
        private Text _playerAvatarCodeText;
        private Image _playerXpFill;
        private Text _currencyTndText;
        private Text _currencyEcoText;
        private Text _currencyPtsText;
        private Text _miniMissionText;
        private GameObject _miniMissionCard;

        private Text _objectiveText;
        private GameObject _objectiveRoot;
        private Text _bossText;
        private Image _bossFill;
        private GameObject _bossBarRoot;
        private GameObject _combatCardRoot;
        private Text _combatText;
        private Image _combatEnemyFill;

        private Text _rallyBtnText;
        private Text _genderBtnText;
        private Text _cameraModeBtnText;
        private Text _upgradeCenterText;
        private Text _upgradeGearText;
        private Text _priceSplitText;
        private Text _toastText;
        private Text _catchBtnText;
        private Text _attackBtnText;
        private Text _blasterBtnText;
        private Text _bombBtnText;
        private Text _boostBtnText;

        private GameObject _gameplayHudLayer;
        private GameObject _toastRoot;
        private GameObject _manageDrawer;
        private GameObject _pauseMenuModal;
        private GameObject _celebrationModal;
        private Button _catchGarbageBtn;
        private Button _attackMonsterBtn;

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
            if (FindAnyObjectByType<ReLoopTN.Integration.ReMedinaGameBridge>() == null)
                gameObject.AddComponent<ReLoopTN.Integration.ReMedinaGameBridge>();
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

        private void HandleLevelUp(string newTitle) => ShowToast($"Nouveau Rang : {newTitle} !");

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

            // 1. Top-Left Framed Player Badge + Gold Medallion (click opens Hero Card)
            var avatarPill = Dev2UiBuilder.CreatePanel(hudRoot, "PlayerAvatarPill", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(12, -10), new Vector2(248, 56), Dev2UiBuilder.MedinaNavyCard);
            var avatarBtn = avatarPill.AddComponent<Button>();
            avatarBtn.onClick.AddListener(() => _avatarCard?.ToggleFromMenu());

            var med = Dev2UiBuilder.CreateMedallion(avatarPill.transform, "H", Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaGoldAccent, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(8, 0), 42f, 15);
            _playerAvatarCodeText = med.GetComponentInChildren<Text>();

            _playerBadgeText = Dev2UiBuilder.CreateText(avatarPill.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0.42f), new Vector2(1, 1), new Vector2(58, 0), new Vector2(-10, -6), Dev2UiBuilder.MedinaCreamText, "Niv.1 · Apprenti", true);
            _playerBadgeText.fontStyle = FontStyle.Bold;
            _playerXpFill = Dev2UiBuilder.CreateProgressBar(avatarPill.transform, "TopXpBar", new Vector2(0, 0), new Vector2(1, 0), new Vector2(0.5f, 0), new Vector2(24, 9), new Vector2(-72, 11), new Color(0.10f, 0.16f, 0.24f), Dev2UiBuilder.MedinaGoldAccent);

            // 2. Top Resource Pills (TND / Éco / Pts)
            BuildCurrencyPills(hudRoot);

            // 3. Top-Right Action Bar (cleanly spaced, zero overlap)
            Dev2UiBuilder.CreateButton(hudRoot, "Scanner IA", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-430, -10), new Vector2(92, 42), Dev2UiBuilder.MedinaBlueAccent, () => _scannerSorting?.OpenScanner(), 13);
            Dev2UiBuilder.CreateButton(hudRoot, "QR", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-374, -10), new Vector2(50, 42), new Color(0.22f, 0.40f, 0.68f), () => _handoverHeat?.OpenHandover(), 13);
            Dev2UiBuilder.CreateButton(hudRoot, "Canicule", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-290, -10), new Vector2(78, 42), Dev2UiBuilder.MedinaTerracotta, () => _handoverHeat?.OpenHeatSafety(), 12);
            var camBtn = Dev2UiBuilder.CreateButton(hudRoot, "Vue [C]", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-190, -10), new Vector2(94, 42), new Color(0.14f, 0.50f, 0.48f), () => controller?.ToggleCameraMode(), 12);
            _cameraModeBtnText = camBtn.GetComponentInChildren<Text>();
            Dev2UiBuilder.CreateButton(hudRoot, "+", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-148, -10), new Vector2(36, 42), Dev2UiBuilder.MedinaTealCard, () => controller?.AdjustCameraZoom(-0.14f), 17);
            Dev2UiBuilder.CreateButton(hudRoot, "-", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-106, -10), new Vector2(36, 42), Dev2UiBuilder.MedinaTealCard, () => controller?.AdjustCameraZoom(0.14f), 17);
            Dev2UiBuilder.CreateButton(hudRoot, "Menu", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-14, -10), new Vector2(84, 42), new Color(0.24f, 0.32f, 0.42f), TogglePauseMenu, 14);

            // 4. Top-Left Daily Missions Quest Card
            _miniMissionCard = Dev2UiBuilder.CreatePanel(hudRoot, "DailyMissionsMiniCard", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(14, -74), new Vector2(276, 134), Dev2UiBuilder.MedinaTealCard);
            Dev2UiBuilder.CreateText(_miniMissionCard.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(0.72f, 1), new Vector2(12, -32), new Vector2(-4, -8), Dev2UiBuilder.MedinaGoldAccent, "MISSIONS DU JOUR", true).fontStyle = FontStyle.Bold;
            Dev2UiBuilder.CreateButton(_miniMissionCard.transform, "Ouvrir", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-8, -6), new Vector2(68, 25), Dev2UiBuilder.MedinaEcoGreen, () => _missionsShop?.OpenMissions(), 12);
            _miniMissionText = Dev2UiBuilder.CreateText(_miniMissionCard.transform, 13, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(1, 1), new Vector2(12, 8), new Vector2(-10, -36), Dev2UiBuilder.MedinaCreamText, "", true);

            // 5. Objective Banner / Combat Telemetry / Boss HP Bar
            _objectiveRoot = Dev2UiBuilder.CreatePanel(hudRoot, "ObjectivePill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -64), new Vector2(540, 36), Dev2UiBuilder.MedinaTealCard);
            _objectiveText = Dev2UiBuilder.CreateText(_objectiveRoot.transform, 14, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(14, 2), new Vector2(-14, -2), Dev2UiBuilder.MedinaCreamText, "", true);
            _objectiveText.fontStyle = FontStyle.Bold;

            _bossBarRoot = Dev2UiBuilder.CreatePanel(hudRoot, "BossHpPanel", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -64), new Vector2(460, 54), new Color(0.28f, 0.06f, 0.08f, 0.96f));
            _bossText = Dev2UiBuilder.CreateText(_bossBarRoot.transform, 15, TextAnchor.UpperCenter, new Vector2(0, 0.45f), new Vector2(1, 1), new Vector2(12, 0), new Vector2(-12, -4), Dev2UiBuilder.MedinaGoldAccent, "", true);
            _bossText.fontStyle = FontStyle.Bold;
            _bossFill = Dev2UiBuilder.CreateProgressBar(_bossBarRoot.transform, "BossFillBar", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 8), new Vector2(420, 14), new Color(0.26f, 0.08f, 0.08f), new Color(0.92f, 0.24f, 0.24f));
            _bossBarRoot.SetActive(false);

            _combatCardRoot = Dev2UiBuilder.CreatePanel(hudRoot, "EnemyCombatCard", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-20, -106), new Vector2(440, 58), new Color(0.20f, 0.08f, 0.10f, 0.94f));
            _combatText = Dev2UiBuilder.CreateText(_combatCardRoot.transform, 14, TextAnchor.UpperCenter, new Vector2(0, 0.44f), new Vector2(1, 1), new Vector2(12, 0), new Vector2(-12, -4), Dev2UiBuilder.MedinaCreamText, "", true);
            _combatText.fontStyle = FontStyle.Bold;
            _combatEnemyFill = Dev2UiBuilder.CreateProgressBar(_combatCardRoot.transform, "EnemyHpBar", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 8), new Vector2(396, 12), new Color(0.24f, 0.10f, 0.10f), new Color(0.95f, 0.46f, 0.18f));
            _combatCardRoot.SetActive(false);

            // 6. Bottom-Left Circular Touch Joystick
            var joyBg = Dev2UiBuilder.CreatePanel(hudRoot, "TouchJoystickBg", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(24, 24), new Vector2(124, 124), new Color(0.06f, 0.16f, 0.24f, 0.72f), false, false);
            joyBg.GetComponent<Image>().sprite = Dev2UiBuilder.CircleSprite;
            var joyHandle = Dev2UiBuilder.CreatePanel(joyBg.transform, "TouchJoystickHandle", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(54, 54), Dev2UiBuilder.MedinaEcoGreen, false, false);
            joyHandle.GetComponent<Image>().sprite = Dev2UiBuilder.CircleSprite;
            _joystick = joyBg.AddComponent<MobileTouchJoystick>();
            _joystick.Initialize(joyBg.GetComponent<RectTransform>(), joyHandle.GetComponent<RectTransform>(), 44f);

            // 7. Right-Side Glowing Circular Action Buttons + Scene 4 Combat Skills
            _catchGarbageBtn = Dev2UiBuilder.CreateCircleButton(hudRoot, "RAMASSER", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-24, 96), 108f, Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaGoldAccent, () => controller?.CatchNearestWaste(), 14);
            _catchBtnText = _catchGarbageBtn.GetComponentInChildren<Text>();
            _catchGarbageBtn.gameObject.SetActive(false);

            _attackMonsterBtn = Dev2UiBuilder.CreateCircleButton(hudRoot, "ATTAQUER", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-24, 214), 102f, Dev2UiBuilder.MedinaTerracotta, Dev2UiBuilder.MedinaGoldAccent, () => controller?.AttackNearestEnemy(), 14);
            _attackBtnText = _attackMonsterBtn.GetComponentInChildren<Text>();
            _attackMonsterBtn.gameObject.SetActive(false);

            // Compact Skill Strip on Right Side (Canon [V], Bombe [B], Boost [G], Défi Zone)
            var bBlaster = Dev2UiBuilder.CreateButton(hudRoot, "Canon [V]", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-142, 92), new Vector2(98, 34), new Color(0.10f, 0.58f, 0.80f), () => controller?.CastWaterBlaster(), 12);
            _blasterBtnText = bBlaster.GetComponentInChildren<Text>();
            var bBomb = Dev2UiBuilder.CreateButton(hudRoot, "Bombe [B]", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-142, 132), new Vector2(98, 34), Dev2UiBuilder.MedinaEcoGreen, () => controller?.CastEcoBomb(), 12);
            _bombBtnText = bBomb.GetComponentInChildren<Text>();
            var bBoost = Dev2UiBuilder.CreateButton(hudRoot, "Boost [G]", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-142, 172), new Vector2(98, 34), new Color(0.84f, 0.56f, 0.14f), () => controller?.ActivateEnergyBoost(), 12);
            _boostBtnText = bBoost.GetComponentInChildren<Text>();
            Dev2UiBuilder.CreateButton(hudRoot, "Défi Zone", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-142, 212), new Vector2(98, 34), new Color(0.68f, 0.34f, 0.18f), () => _scannerSorting?.OpenLitterChallenge(), 12);

            // 8. Stylized Bottom-Center Dock
            var dock = Dev2UiBuilder.CreatePanel(hudRoot, "BottomActionDock", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 12), new Vector2(796, 62), Dev2UiBuilder.MedinaNavyCard);

            Dev2UiBuilder.CreateButton(dock.transform, "Arsenal [I]", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(12, 0), new Vector2(114, 44), Dev2UiBuilder.MedinaTealCard, () => _mapInventory?.OpenInventory(), 13, false);
            Dev2UiBuilder.CreateButton(dock.transform, "Progrès", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(132, 0), new Vector2(102, 44), Dev2UiBuilder.MedinaTealCard, () => _mapInventory?.OpenProgression(), 13, false);
            Dev2UiBuilder.CreateButton(dock.transform, "Héros [P]", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(240, 0), new Vector2(112, 44), Dev2UiBuilder.MedinaBlueAccent, () => _avatarCard?.ToggleFromMenu(), 13, false);

            var genderBtn = Dev2UiBuilder.CreateButton(dock.transform, "Homme", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(358, 0), new Vector2(94, 44), new Color(0.14f, 0.50f, 0.56f), () =>
            {
                if (controller == null) return;
                var next = controller.ActiveWorkerGender == WorkerGender.Male ? WorkerGender.Female : WorkerGender.Male;
                controller.SetWorkerGender(next);
                ShowToast(next == WorkerGender.Male ? "Avatar : Homme" : "Avatar : Femme");
            }, 13, false);
            _genderBtnText = genderBtn.GetComponentInChildren<Text>();

            var rallyBtn = Dev2UiBuilder.CreateButton(dock.transform, "Brigade [R]", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(458, 0), new Vector2(204, 44), new Color(0.84f, 0.44f, 0.14f), () =>
            {
                controller?.ToggleRallyWorkers();
                if (controller != null && controller.BossAppeared)
                    ShowToast(controller.WorkersRallied ? "Brigade rassemblée contre le Boss !" : "Employés retournés collecter.");
            }, 13);
            _rallyBtnText = rallyBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(dock.transform, "Centre ▲", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-12, 0), new Vector2(114, 44), Dev2UiBuilder.MedinaEcoGreen, () =>
            {
                if (_manageDrawer != null) _manageDrawer.SetActive(!_manageDrawer.activeSelf);
            }, 14);

            // 9. Collapsible Center & Squad Drawer
            _manageDrawer = Dev2UiBuilder.CreatePanel(hudRoot, "ManageDrawer", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 82), new Vector2(448, 252), Dev2UiBuilder.MedinaNavyCard);
            var cBtn = Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Améliorer Centre", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -14), new Vector2(408, 42), Dev2UiBuilder.MedinaBlueAccent, () =>
            {
                if (controller != null && controller.TryUpgradeCenter())
                    ShowToast($"Centre amélioré au niveau {controller.PrimaryCenter.Level} !");
                else
                    ShowToast("Solde TND insuffisant ou niveau max.");
            }, 14);
            _upgradeCenterText = cBtn.GetComponentInChildren<Text>();

            var gBtn = Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Équiper Employés", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -64), new Vector2(408, 42), Dev2UiBuilder.MedinaEcoGreen, () =>
            {
                if (controller != null && controller.TryUpgradeWorkerEquipment())
                    ShowToast($"Équipement employé niveau {controller.WorkerEquipmentLevel} !");
                else
                    ShowToast("Solde TND insuffisant pour équiper.");
            }, 14);
            _upgradeGearText = gBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Recruter (20 TND)", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -114), new Vector2(196, 40), new Color(0.18f, 0.56f, 0.46f), () =>
            {
                if (controller != null && controller.TryHireWorker()) ShowToast("Nouvel employé recruté !");
                else ShowToast("Il faut 20 TND pour recruter.");
            }, 14);
            Dev2UiBuilder.CreateButton(_manageDrawer.transform, "Tarif +0.5 TND/kg", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-20, -114), new Vector2(196, 40), new Color(0.76f, 0.50f, 0.14f), () =>
            {
                controller?.AdjustWastePrice(0.5f);
                ShowToast("Tarif augmenté (+0.5 TND/kg) !");
            }, 14);

            _priceSplitText = Dev2UiBuilder.CreateText(_manageDrawer.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(1, 0.34f), new Vector2(20, 10), new Vector2(-20, -4), Dev2UiBuilder.MedinaCreamText, "", true);
            _manageDrawer.SetActive(false);

            // 10. Toast Banner
            _toastRoot = Dev2UiBuilder.CreatePanel(canvasGo.transform, "ToastBanner", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 82), new Vector2(640, 42), Dev2UiBuilder.MedinaTealCard);
            _toastText = Dev2UiBuilder.CreateText(_toastRoot.transform, 15, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(14, 2), new Vector2(-14, -2), Dev2UiBuilder.MedinaGoldAccent, "", true);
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
            var tndPill = Dev2UiBuilder.CreatePanel(root, "TndPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-244, -10), new Vector2(116, 40), Dev2UiBuilder.MedinaNavyCard);
            var coinTex = Resources.Load<Texture2D>("UI/CoinIcon");
            if (coinTex != null)
            {
                var coinGo = new GameObject("CoinIcon");
                coinGo.transform.SetParent(tndPill.transform, false);
                var raw = coinGo.AddComponent<RawImage>();
                raw.texture = coinTex;
                var crt = raw.rectTransform;
                crt.anchorMin = new Vector2(0, 0.5f); crt.anchorMax = new Vector2(0, 0.5f);
                crt.pivot = new Vector2(0, 0.5f);
                crt.anchoredPosition = new Vector2(6, 0);
                crt.sizeDelta = new Vector2(24, 24);
            }
            _currencyTndText = Dev2UiBuilder.CreateText(tndPill.transform, 14, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(30, 2), new Vector2(-6, -2), Dev2UiBuilder.MedinaGoldAccent, "50.0 TND", true);
            _currencyTndText.fontStyle = FontStyle.Bold;

            var ecoPill = Dev2UiBuilder.CreatePanel(root, "EcoPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-126, -10), new Vector2(106, 40), Dev2UiBuilder.MedinaNavyCard);
            _currencyEcoText = Dev2UiBuilder.CreateText(ecoPill.transform, 14, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(8, 2), new Vector2(-8, -2), Dev2UiBuilder.StatLimeBar, "0 Éco", true);
            _currencyEcoText.fontStyle = FontStyle.Bold;

            var ptsPill = Dev2UiBuilder.CreatePanel(root, "PtsPill", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(-14, -10), new Vector2(106, 40), Dev2UiBuilder.MedinaNavyCard);
            _currencyPtsText = Dev2UiBuilder.CreateText(ptsPill.transform, 14, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(8, 2), new Vector2(-8, -2), Dev2UiBuilder.StatCyanBar, "0 pts", true);
            _currencyPtsText.fontStyle = FontStyle.Bold;
        }

        private void BuildPauseAndCelebration(Transform root)
        {
            _pauseMenuModal = Dev2UiBuilder.CreatePanel(root, "PauseMenuModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(460, 560), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_pauseMenuModal.transform, "RELOOP TN — MENU PRINCIPAL", Dev2UiBuilder.MedinaBlueAccent, Dev2UiBuilder.MedinaCreamText, 44f, 20);

            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Reprendre ▶", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 160), new Vector2(330, 44), Dev2UiBuilder.MedinaEcoGreen, TogglePauseMenu, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Carte Héros [P]", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 108), new Vector2(330, 44), Dev2UiBuilder.MedinaBlueAccent, () => { TogglePauseMenu(); _avatarCard?.ToggleFromMenu(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Carte Stratégique [M]", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 56), new Vector2(330, 44), new Color(0.14f, 0.58f, 0.44f), () => { TogglePauseMenu(); _mapInventory?.ToggleFullMap(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Arsenal & Boutique", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 4), new Vector2(330, 44), new Color(0.76f, 0.50f, 0.14f), () => { TogglePauseMenu(); _missionsShop?.OpenShop(); }, 17);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Campagne Guidée (S1-S7)", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -48), new Vector2(330, 44), Dev2UiBuilder.MedinaGoldAccent, () => { TogglePauseMenu(); ReLoopTN.Integration.ReMedinaGameBridge.Instance?.OpenCampaignFlow(); }, 16);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Serveur API & Dashboard", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -100), new Vector2(330, 44), new Color(0.16f, 0.44f, 0.52f), () => { TogglePauseMenu(); ReLoopTN.Integration.ReMedinaGameBridge.Instance?.OpenSettingsModal(); }, 16);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Écran d'Accueil / Rôles", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -152), new Vector2(330, 44), new Color(0.24f, 0.40f, 0.62f), () => { controller?.SaveProgress(); TogglePauseMenu(); _profileIntro?.OpenStartScreen(); }, 16);
            Dev2UiBuilder.CreateButton(_pauseMenuModal.transform, "Audio On / Off", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -204), new Vector2(330, 44), new Color(0.28f, 0.36f, 0.44f), () =>
            {
                if (Dev2AudioManager.Instance != null)
                {
                    Dev2AudioManager.Instance.SetMuted(!Dev2AudioManager.Instance.IsMuted);
                    ShowToast(Dev2AudioManager.Instance.IsMuted ? "Audio coupé." : "Audio activé.");
                }
            }, 17);
            _pauseMenuModal.SetActive(false);

            _celebrationModal = Dev2UiBuilder.CreatePanel(root, "CelebrationModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(600, 310), Dev2UiBuilder.MedinaTealCard);
            Dev2UiBuilder.CreateHeaderRibbon(_celebrationModal.transform, "MÉDINA RESTAURÉE — SEMAINE VALIDÉE !", Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaCreamText, 44f, 20);
            Dev2UiBuilder.CreateText(_celebrationModal.transform, 18, TextAnchor.MiddleCenter, new Vector2(0, 0.32f), new Vector2(1, 0.74f), new Vector2(26, 0), new Vector2(-26, 0), Dev2UiBuilder.MedinaCreamText, "Le Plastic Monster est vaincu !\nÉchangez vos points chez nos partenaires ou préparez la semaine suivante.", true);
            Dev2UiBuilder.CreateButton(_celebrationModal.transform, "Récompenses Partenaires", new Vector2(0.32f, 0), new Vector2(0.32f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(250, 48), Dev2UiBuilder.MedinaBlueAccent, () => { _celebrationModal.SetActive(false); _missionsShop?.OpenPartnerRewards(); }, 16);
            Dev2UiBuilder.CreateButton(_celebrationModal.transform, "Semaine Suivante", new Vector2(0.75f, 0), new Vector2(0.75f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(200, 48), Dev2UiBuilder.MedinaEcoGreen, () => _celebrationModal.SetActive(false), 16);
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

            var kb = Keyboard.current;
            if (kb != null && (_profileIntro == null || !_profileIntro.IsBlockingGameplay))
            {
                if (kb.mKey.wasPressedThisFrame) _mapInventory?.ToggleFullMap();
                if (kb.pKey.wasPressedThisFrame) _avatarCard?.ToggleFromMenu();
                if (kb.iKey.wasPressedThisFrame) _mapInventory?.OpenInventory();
            }

            if (_joystick != null)
                controller.SetVirtualMoveInput(_joystick.Direction);

            bool isMale = controller.ActiveWorkerGender == WorkerGender.Male;
            if (_playerAvatarCodeText != null) _playerAvatarCodeText.text = isMale ? "H" : "F";
            if (_playerBadgeText != null)
                _playerBadgeText.text = $"Niv.{controller.PlayerLevel} · {controller.CitizenTitle}";
            if (_playerXpFill != null)
                _playerXpFill.fillAmount = (float)controller.XpIntoLevel / controller.XpPerLevel;

            if (_currencyTndText != null) _currencyTndText.text = $"{controller.TndBalance:F1} TND";
            if (_currencyEcoText != null) _currencyEcoText.text = $"{controller.EcoLeaves} Éco";
            if (_currencyPtsText != null) _currencyPtsText.text = $"{controller.CitizenPoints} pts";

            if (_miniMissionText != null)
            {
                _miniMissionText.text =
                    $"• Pollueurs : {controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}\n" +
                    $"• Jour {controller.WeeklyState.CurrentDay}/7 : {controller.MissionStage}\n" +
                    $"• Médina : {controller.RestorationPercent:F0}% restaurée";
            }

            if (_cameraModeBtnText != null)
                _cameraModeBtnText.text = controller.CameraMode == CameraViewMode.CollectorPOV ? "Tête 360°" : "Stratégie";

            if (_genderBtnText != null)
                _genderBtnText.text = isMale ? "Homme" : "Femme";

            _rallyBtnText.text = !controller.BossAppeared
                ? $"Brigade [{controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}]"
                : (controller.WorkersRallied ? $"Attaque ({controller.RalliedWorkersCount}) [R]" : "Brigade BOSS [R]");

            if (_blasterBtnText != null)
                _blasterBtnText.text = controller.BlasterCooldown > 0.1f ? $"Canon ({controller.BlasterCooldown:F0}s)" : "Canon [V]";
            if (_bombBtnText != null)
                _bombBtnText.text = controller.BombCooldown > 0.1f ? $"Bombe ({controller.BombCooldown:F0}s)" : "Bombe [B]";
            if (_boostBtnText != null)
                _boostBtnText.text = controller.IsBoostActive ? "BOOST ACTIF!" : (controller.BoostCooldown > 0.1f ? $"Boost ({controller.BoostCooldown:F0}s)" : "Boost [G]");

            WastePickupItem nearWaste = controller.NearestCatchableWaste;
            if (_catchGarbageBtn != null)
            {
                bool showCatch = nearWaste != null;
                _catchGarbageBtn.gameObject.SetActive(showCatch);
                if (showCatch)
                {
                    _catchBtnText.text = $"RAMASSER\n{nearWaste.Category}";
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

            PollueurEnemy activeTarget = controller.SelectedEnemy ?? nearEnemy;
            if (_combatCardRoot != null)
            {
                bool showCombat = activeTarget != null && !activeTarget.IsDefeated && !activeTarget.IsBoss;
                _combatCardRoot.SetActive(showCombat);
                if (showCombat)
                {
                    _combatText.text = $"{activeTarget.DisplayName} [{activeTarget.MaterialType}] · {Mathf.CeilToInt(activeTarget.CurrentHp)}/{Mathf.CeilToInt(activeTarget.MaxHp)} HP";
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
                _priceSplitText.text = $"Tarif : {center.EffectivePricePerKg:F2} TND/kg\nSplit : {split.WorkerSharePercent}% Empl. · {split.SocialProtectionPercent}% Soc. · {split.EquipmentSafetyPercent}% Équip. · {split.PlatformSharePercent}% ReLoop";
            }

            _upgradeGearText.text = $"Équiper Employés Lv.{controller.WorkerEquipmentLevel} ({controller.EquipmentUpgradeCostTnd} TND)";

            if (controller.BossAppeared && controller.BossEnemy != null && !controller.BossEnemy.IsDefeated)
            {
                _objectiveRoot?.SetActive(false);
                _bossBarRoot?.SetActive(true);
                _bossText.text = $"{controller.BossEnemy.DisplayName} (x{controller.WeeklyState.BossPowerMultiplier:F1}) — {Mathf.CeilToInt(controller.BossEnemy.CurrentHp)}/{Mathf.CeilToInt(controller.BossEnemy.MaxHp)} HP";
                _bossFill.fillAmount = controller.BossEnemy.HpRatio;
            }
            else if (!controller.BossAppeared)
            {
                _bossBarRoot?.SetActive(false);
                _objectiveRoot?.SetActive(true);
                _objectiveText.text = $"Objectif : Battez les 5 Pollueurs ({controller.RegularPollueursDefeated}/{controller.RegularPollueursTotal}) pour révéler le Boss !";
            }
            else
            {
                _bossBarRoot?.SetActive(false);
                _objectiveRoot?.SetActive(false);
            }
        }
    }
}
