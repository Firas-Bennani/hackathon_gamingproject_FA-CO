using ReLoopTN.Contracts;
using ReLoopTN.Environment;
using ReLoopTN.Player;
using ReLoopTN.Progression;
using ReLoopTN.World;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace ReLoopTN.UI
{
    /// <summary>
    /// Dev 1 Runtime HUD, Character Selection overlay, Mobile Touch Controls, Minimap frame,
    /// and Demo/Debug control panel for testing all world systems standalone.
    /// </summary>
    public class Dev1HudAndDemoUI : MonoBehaviour
    {
        [SerializeField] private bool showCharacterSelectionOnStart = true;

        private CharacterSelectionManager _charMgr;
        private MedinaEnvironmentController _envCtrl;
        private HeatwaveWorldController _heatCtrl;
        private WasteSpawnSystem _wasteSpawner;
        private CitizenProgressionSystem _progression;
        private MedinaMinimapController _minimap;

        private GameObject _selectionPanel;
        private GameObject _demoPanel;
        private Text _topStatsText;
        private Text _promptText;
        private GameObject _promptBanner;
        private Text _feedbackToastText;
        private float _toastTimer;
        private bool _mobileSprint;

        private void Start()
        {
            _charMgr = FindAnyObjectByType<CharacterSelectionManager>();
            _envCtrl = FindAnyObjectByType<MedinaEnvironmentController>();
            _heatCtrl = FindAnyObjectByType<HeatwaveWorldController>();
            _wasteSpawner = FindAnyObjectByType<WasteSpawnSystem>();
            _progression = FindAnyObjectByType<CitizenProgressionSystem>();

            EnsureEventSystem();
            BuildRuntimeUI();
            RefreshTopBar();

            if (showCharacterSelectionOnStart && _selectionPanel != null)
                SetSelectionOpen(true);
            else if (_charMgr != null && _charMgr.ActivePlayer != null)
                _minimap?.SetTarget(_charMgr.ActivePlayer.transform);
        }

        private void OnEnable()
        {
            GameEvents.OnInteractableFocused += HandleInteractableFocused;
            GameEvents.OnPointsChanged += HandlePointsChanged;
            GameEvents.OnRankChanged += HandleRankChanged;
            GameEvents.OnRestorationChanged += HandleRestorationChanged;
            GameEvents.OnHeatLevelChanged += HandleHeatChanged;
            GameEvents.OnCitizenSelected += HandleCitizenSelected;
            GameEvents.OnWasteScanned += HandleWasteScanned;
            GameEvents.OnHandoverConfirmed += HandleHandoverConfirmed;
        }

        private void OnDisable()
        {
            GameEvents.OnInteractableFocused -= HandleInteractableFocused;
            GameEvents.OnPointsChanged -= HandlePointsChanged;
            GameEvents.OnRankChanged -= HandleRankChanged;
            GameEvents.OnRestorationChanged -= HandleRestorationChanged;
            GameEvents.OnHeatLevelChanged -= HandleHeatChanged;
            GameEvents.OnCitizenSelected -= HandleCitizenSelected;
            GameEvents.OnWasteScanned -= HandleWasteScanned;
            GameEvents.OnHandoverConfirmed -= HandleHandoverConfirmed;
        }

        private void Update()
        {
            if (_toastTimer > 0f)
            {
                _toastTimer -= Time.deltaTime;
                if (_toastTimer <= 0f && _feedbackToastText != null)
                    _feedbackToastText.transform.parent.gameObject.SetActive(false);
            }
        }

        private static void EnsureEventSystem()
        {
            if (FindAnyObjectByType<EventSystem>() != null)
                return;

            var es = new GameObject("EventSystem");
            es.AddComponent<EventSystem>();
            es.AddComponent<InputSystemUIInputModule>();
        }

        private void BuildRuntimeUI()
        {
            var canvasObj = new GameObject("Dev1_RuntimeCanvas");
            canvasObj.transform.SetParent(transform, false);
            var canvas = canvasObj.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            var scaler = canvasObj.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1280f, 720f);
            scaler.matchWidthOrHeight = 0.5f;
            canvasObj.AddComponent<GraphicRaycaster>();

            Font font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");

            // Touch Look Pad covering right half behind HUD buttons
            var lookPadObj = CreatePanel(canvasObj.transform, "TouchLookPad", new Vector2(0.45f, 0f), new Vector2(1f, 1f), Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0f));
            var lookComp = lookPadObj.AddComponent<VirtualJoystickUI>();
            lookComp.Configure(null, null, true);

            // Top Bar
            var topBar = CreatePanel(canvasObj.transform, "TopStatsBar", new Vector2(0f, 1f), new Vector2(0.76f, 1f), new Vector2(16f, -64f), new Vector2(-12f, -12f), new Color(0.08f, 0.14f, 0.22f, 0.85f));
            _topStatsText = CreateText(topBar.transform, "TopStatsText", font, 17, TextAnchor.MiddleLeft, Color.white, Vector2.zero, Vector2.one, new Vector2(14f, 4f), new Vector2(-14f, -4f));

            // Minimap (Top-Right)
            var miniFrame = CreatePanel(canvasObj.transform, "MinimapFrame", new Vector2(1f, 1f), new Vector2(1f, 1f), new Vector2(-172f, -172f), new Vector2(-16f, -16f), new Color(0.12f, 0.38f, 0.66f, 0.92f));
            var miniRawObj = new GameObject("MinimapRawImage");
            miniRawObj.transform.SetParent(miniFrame.transform, false);
            var miniRt = miniRawObj.AddComponent<RectTransform>();
            miniRt.anchorMin = Vector2.zero;
            miniRt.anchorMax = Vector2.one;
            miniRt.offsetMin = new Vector2(6f, 6f);
            miniRt.offsetMax = new Vector2(-6f, -6f);
            var miniRaw = miniRawObj.AddComponent<RawImage>();
            _minimap = gameObject.AddComponent<MedinaMinimapController>();
            _minimap.Setup(miniRaw);

            // Interaction Prompt Banner (Bottom Center)
            _promptBanner = CreatePanel(canvasObj.transform, "InteractionPrompt", new Vector2(0.5f, 0f), new Vector2(0.5f, 0f), new Vector2(-370f, 96f), new Vector2(370f, 142f), new Color(0.10f, 0.45f, 0.72f, 0.92f));
            _promptText = CreateText(_promptBanner.transform, "PromptText", font, 18, TextAnchor.MiddleCenter, Color.white, Vector2.zero, Vector2.one, new Vector2(10f, 4f), new Vector2(-10f, -4f));
            _promptBanner.SetActive(false);

            // Feedback Toast (Top Center)
            var toastObj = CreatePanel(canvasObj.transform, "FeedbackToast", new Vector2(0.5f, 1f), new Vector2(0.5f, 1f), new Vector2(-260f, -124f), new Vector2(260f, -74f), new Color(0.15f, 0.56f, 0.35f, 0.94f));
            _feedbackToastText = CreateText(toastObj.transform, "ToastText", font, 16, TextAnchor.MiddleCenter, Color.white, Vector2.zero, Vector2.one, new Vector2(10f, 4f), new Vector2(-10f, -4f));
            toastObj.SetActive(false);

            // Mobile Touch Controls (Bottom Left Joystick + Bottom Right Action Buttons)
            var joyBg = CreatePanel(canvasObj.transform, "MobileJoystickBg", new Vector2(0f, 0f), new Vector2(0f, 0f), new Vector2(24f, 24f), new Vector2(164f, 164f), new Color(1f, 1f, 1f, 0.18f));
            var joyKnob = CreatePanel(joyBg.transform, "JoystickKnob", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-28f, -28f), new Vector2(28f, 28f), new Color(0.2f, 0.75f, 0.45f, 0.85f));
            var joyComp = joyBg.AddComponent<VirtualJoystickUI>();
            joyComp.Configure(joyBg.GetComponent<RectTransform>(), joyKnob.GetComponent<RectTransform>(), false);

            CreateButton(canvasObj.transform, "BtnInteract", "INTERACT [E]", font, new Vector2(1f, 0f), new Vector2(1f, 0f), new Vector2(-176f, 26f), new Vector2(-24f, 84f), new Color(0.16f, 0.62f, 0.36f, 0.95f), () =>
            {
                _charMgr?.ActivePlayer?.GetComponent<PlayerInteractionDetector>()?.TriggerInteract();
            });

            CreateButton(canvasObj.transform, "BtnAttackPollueur", "ATTACK [F]", font, new Vector2(1f, 0f), new Vector2(1f, 0f), new Vector2(-316f, 26f), new Vector2(-186f, 84f), new Color(0.76f, 0.22f, 0.18f, 0.95f), () =>
            {
                ReLoopTN.Integration.Dev2WorldBridge.Instance?.TriggerAttackNearestPollueur();
            });

            CreateButton(canvasObj.transform, "BtnSprint", "RUN", font, new Vector2(1f, 0f), new Vector2(1f, 0f), new Vector2(-176f, 96f), new Vector2(-92f, 142f), new Color(0.15f, 0.44f, 0.72f, 0.9f), () =>
            {
                _mobileSprint = !_mobileSprint;
                _charMgr?.ActivePlayer?.GetComponent<CitizenPlayerController>()?.SetMobileSprint(_mobileSprint);
            });

            // Demo / Debug Toggle & Panel (Left side)
            CreateButton(canvasObj.transform, "BtnDemoToggle", "DEMO TOOLS", font, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(16f, -108f), new Vector2(148f, -74f), new Color(0.82f, 0.56f, 0.16f, 0.95f), () =>
            {
                if (_demoPanel != null) _demoPanel.SetActive(!_demoPanel.activeSelf);
            });

            CreateButton(canvasObj.transform, "BtnScanSort", "SCAN / SORT", font, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(156f, -108f), new Vector2(292f, -74f), new Color(0.12f, 0.52f, 0.68f, 0.95f), () =>
            {
                ReLoopTN.Integration.Dev2WorldBridge.Instance?.ToggleScannerAndSorting();
            });

            _demoPanel = CreatePanel(canvasObj.transform, "DemoPanel", new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(16f, -412f), new Vector2(236f, -114f), new Color(0.08f, 0.11f, 0.16f, 0.88f));
            float y = -10f;
            AddDemoBtn("0% Polluted", () => _envCtrl?.SetRestorationProgress(0f), ref y, font);
            AddDemoBtn("50% Recovering", () => _envCtrl?.SetRestorationProgress(0.5f), ref y, font);
            AddDemoBtn("100% Restored", () => _envCtrl?.SetRestorationProgress(1f), ref y, font);
            AddDemoBtn("Toggle Heatwave", () => _heatCtrl?.ToggleHeatwaveDemo(), ref y, font);
            AddDemoBtn("Respawn 5 Waste", () => _wasteSpawner?.RespawnAllWaste(), ref y, font);
            AddDemoBtn("+25 Citizen Points", () => _progression?.AwardPoints(25), ref y, font);
            AddDemoBtn("Switch Citizen", () => SetSelectionOpen(true), ref y, font);
            _demoPanel.SetActive(false);

            // Character Selection Modal
            _selectionPanel = CreatePanel(canvasObj.transform, "CharacterSelectionPanel", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-300f, -170f), new Vector2(300f, 170f), new Color(0.07f, 0.13f, 0.21f, 0.96f));
            CreateText(_selectionPanel.transform, "Title", font, 24, TextAnchor.MiddleCenter, Color.white, new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(16f, -66f), new Vector2(-16f, -16f)).text = "ReLoop TN — Choose Your Citizen";
            CreateText(_selectionPanel.transform, "Sub", font, 15, TextAnchor.MiddleCenter, new Color(0.8f, 0.9f, 0.85f), new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(16f, -104f), new Vector2(-16f, -68f)).text = "Explore the medina, scan & hand over waste to revive the neighbourhood!";

            CreateButton(_selectionPanel.transform, "BtnFemale", "FEMALE CITIZEN\n(Green Vest & Scarf)", font, new Vector2(0.08f, 0.2f), new Vector2(0.47f, 0.62f), Vector2.zero, Vector2.zero, new Color(0.13f, 0.55f, 0.49f, 1f), () =>
            {
                _charMgr?.SelectAndSpawn(CitizenCharacterId.FemaleCitizen);
                SetSelectionOpen(false);
            });

            CreateButton(_selectionPanel.transform, "BtnMale", "MALE CITIZEN\n(Eco Cap & Hoodie)", font, new Vector2(0.53f, 0.2f), new Vector2(0.92f, 0.62f), Vector2.zero, Vector2.zero, new Color(0.18f, 0.62f, 0.35f, 1f), () =>
            {
                _charMgr?.SelectAndSpawn(CitizenCharacterId.MaleCitizen);
                SetSelectionOpen(false);
            });

            _selectionPanel.SetActive(false);
        }

        private void AddDemoBtn(string label, UnityEngine.Events.UnityAction onClick, ref float yTop, Font font)
        {
            CreateButton(_demoPanel.transform, $"Demo_{label}", label, font, new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(10f, yTop - 34f), new Vector2(-10f, yTop), new Color(0.18f, 0.34f, 0.52f, 0.95f), onClick);
            yTop -= 40f;
        }

        private void SetSelectionOpen(bool open)
        {
            if (_selectionPanel != null)
                _selectionPanel.SetActive(open);

            if (_charMgr?.ActivePlayer != null)
                _charMgr.ActivePlayer.GetComponent<CitizenPlayerController>()?.SetControlsEnabled(!open);
        }

        private void RefreshTopBar()
        {
            if (_topStatsText == null) return;
            int pts = _progression != null ? _progression.TotalPoints : 0;
            int today = _progression != null ? _progression.PointsEarnedToday : 0;
            int cap = _progression != null ? _progression.HouseholdDailyCap : 120;
            int streak = _progression != null ? _progression.StreakData.consecutiveDays : 1;
            string rank = _progression != null ? CitizenProgressionSystem.GetRankDisplayName(_progression.CurrentRank) : "Apprentice";
            int restPct = _envCtrl != null ? Mathf.RoundToInt(_envCtrl.RestorationProgress * 100f) : 0;
            int bag = _wasteSpawner != null ? _wasteSpawner.CarriedCount : 0;
            string heat = _heatCtrl != null ? $"{_heatCtrl.CurrentTemperatureC:0}°C ({_heatCtrl.CurrentHeat})" : "27°C (Normal)";

            _topStatsText.text = $"Rank: {rank}  |  Pts: {pts} (Today {today}/{cap})  |  Streak: {streak}/7d  |  Bag: {bag}  |  Medina: {restPct}%  |  {heat}";
        }

        private void ShowToast(string msg)
        {
            if (_feedbackToastText == null) return;
            _feedbackToastText.text = msg;
            _feedbackToastText.transform.parent.gameObject.SetActive(true);
            _toastTimer = 3.2f;
        }

        private void HandleInteractableFocused(IInteractable target)
        {
            if (_promptBanner == null || _promptText == null) return;
            if (target != null && target.CanInteract)
            {
                _promptText.text = $"[E / Tap] {target.PromptText}";
                _promptBanner.SetActive(true);
            }
            else
            {
                _promptBanner.SetActive(false);
            }
        }

        private void HandlePointsChanged(int total, int delta) => RefreshTopBar();
        private void HandleRankChanged(PlayerRank rank) { RefreshTopBar(); ShowToast($"Level Up! {CitizenProgressionSystem.GetRankDisplayName(rank)}"); }
        private void HandleRestorationChanged(float progress, RestorationState state) => RefreshTopBar();
        private void HandleHeatChanged(HeatLevel level) { RefreshTopBar(); if (level >= HeatLevel.Dangerous) ShowToast("HEATWAVE! Seek a green Shade Zone or Sebil Water Point."); }
        private void HandleCitizenSelected(CitizenCharacterId id) { if (_charMgr?.ActivePlayer != null) _minimap?.SetTarget(_charMgr.ActivePlayer.transform); RefreshTopBar(); }
        private void HandleWasteScanned(WasteScanResult res) { RefreshTopBar(); ShowToast($"Scanned {res.WasteType.GetDisplayName()} ({res.Confidence:P0})! Hand over at Plaza or Micro-Point."); }
        private void HandleHandoverConfirmed(MissionBreakdown m) { RefreshTopBar(); ShowToast($"Handover confirmed with {m.WorkerName}! Street reviving..."); }

        private static GameObject CreatePanel(Transform parent, string name, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color color)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var rt = go.AddComponent<RectTransform>();
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            var img = go.AddComponent<Image>();
            img.color = color;
            return go;
        }

        private static Text CreateText(Transform parent, string name, Font font, int size, TextAnchor align, Color color, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var rt = go.AddComponent<RectTransform>();
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            var txt = go.AddComponent<Text>();
            txt.font = font;
            txt.fontSize = size;
            txt.alignment = align;
            txt.color = color;
            return txt;
        }

        private static void CreateButton(Transform parent, string name, string label, Font font, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color bg, UnityEngine.Events.UnityAction onClick)
        {
            var go = CreatePanel(parent, name, anchorMin, anchorMax, offsetMin, offsetMax, bg);
            var btn = go.AddComponent<Button>();
            btn.targetGraphic = go.GetComponent<Image>();
            btn.onClick.AddListener(onClick);
            CreateText(go.transform, "Label", font, 15, TextAnchor.MiddleCenter, Color.white, Vector2.zero, Vector2.one, new Vector2(6f, 4f), new Vector2(-6f, -4f)).text = label;
        }
    }
}
