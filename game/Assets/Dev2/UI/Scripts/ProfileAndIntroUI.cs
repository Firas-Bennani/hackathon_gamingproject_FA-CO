using UnityEngine;
using UnityEngine.UI;
using UnityEngine.Video;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Scene 0 (Game Start + AAA 3D Hero Pedestal Role Selection matching Hero Showcase reference)
    /// and Scene 1 (Polluted Town & Coast Sweep -> Smartphone Notification -> 15s ReLoop Ad).
    /// </summary>
    public class ProfileAndIntroUI : MonoBehaviour
    {
        [Header("Optional 15s ReLoop TN Video Ad Clip")]
        [SerializeField] private VideoClip reLoopAdVideoClip;

        private GameObject _startScreen;
        private GameObject _optionsModal;
        private GameObject _profileModal;
        private GameObject _collaboratorSubPanel;
        private GameObject _introOverlay;
        private GameObject _phoneNotifCard;

        // 3D Hero Showcase Stage
        private GameObject _showcaseStageRoot;
        private Camera _showcaseCam;
        private RenderTexture _showcaseRt;
        private Transform _showcaseModelAnchor;
        private GameObject _activeShowcaseModel;
        private Light _showcaseKeyLight;

        // Hero Selection UI References
        private readonly Image[] _slotBorders = new Image[4];
        private Text _heroTitleSubText;
        private Text _rightRoleTitleText;
        private Text _rightRoleSubText;
        private Image[] _statFills;
        private Text[] _statValTexts;
        private Text _leftLevelClassText;

        private int _selectedHeroIdx; // 0: Citizen M, 1: Citizen F, 2: Worker M, 3: Worker F
        private Button _continueBtn;
        private Text _soundOptionText;
        private Text _cameraOptionText;
        private Text _introStepTitle;
        private Text _introStepBody;
        private Text _introTimerText;
        private Image _introProgressFill;

        private ReLoopSquadSandboxController _controller;
        private bool _introPlaying;
        private int _introStep;
        private float _stepTimer;
        private float _stepDuration = 5f;
        private Camera _cam;

        private struct HeroSpec
        {
            public string Title;
            public string RoleSub;
            public string ClassLabel;
            public UserProfileType Profile;
            public WorkerGender Gender;
            public string PrefabPath;
            public int Hp;
            public int Power;
            public int Speed;
            public int Accuracy;
            public int Armor;
            public Color Accent;
        }

        private static readonly HeroSpec[] Heroes =
        {
            new HeroSpec
            {
                Title = "CITOYEN ECO-HÉROS", RoleSub = "Gardien de la Médina", ClassLabel = "CLASS: CITIZEN (H)",
                Profile = UserProfileType.Citizen, Gender = WorkerGender.Male,
                PrefabPath = "Assets/Dev2/Characters/Prefabs/NPCs/NPC_YoungAdult_Male.prefab",
                Hp = 100, Power = 28, Speed = 82, Accuracy = 92, Armor = 65, Accent = Dev2UiBuilder.StatLimeBar
            },
            new HeroSpec
            {
                Title = "CITOYENNE ECO-HÉROS", RoleSub = "Protectrice du Littoral", ClassLabel = "CLASS: CITIZEN (F)",
                Profile = UserProfileType.Citizen, Gender = WorkerGender.Female,
                PrefabPath = "Assets/Dev2/Characters/Prefabs/CitizenFemale.prefab",
                Hp = 100, Power = 28, Speed = 86, Accuracy = 94, Armor = 62, Accent = Dev2UiBuilder.StatCyanBar
            },
            new HeroSpec
            {
                Title = "BARBECHA KARIM", RoleSub = "Collecteur Professionnel", ClassLabel = "CLASS: WORKER (H)",
                Profile = UserProfileType.WorkerBarbecha, Gender = WorkerGender.Male,
                PrefabPath = "Assets/Dev2/Characters/Prefabs/MaleWorker.prefab",
                Hp = 120, Power = 34, Speed = 78, Accuracy = 88, Armor = 82, Accent = Dev2UiBuilder.StatLimeBar
            },
            new HeroSpec
            {
                Title = "BARBECHA SALMA", RoleSub = "Collectrice Égalité H/F", ClassLabel = "CLASS: WORKER (F)",
                Profile = UserProfileType.WorkerBarbecha, Gender = WorkerGender.Female,
                PrefabPath = "Assets/Dev2/Characters/Prefabs/FemaleWorker.prefab",
                Hp = 115, Power = 32, Speed = 84, Accuracy = 90, Armor = 78, Accent = Dev2UiBuilder.StatCyanBar
            }
        };

        public bool IsBlockingGameplay =>
            (_startScreen != null && _startScreen.activeSelf) ||
            (_profileModal != null && _profileModal.activeSelf) ||
            _introPlaying;

        public void Build(Transform root, ReLoopSquadSandboxController controller, bool showOnStart = true)
        {
            _controller = controller;
            _cam = Camera.main;

            BuildShowcaseStage();
            BuildStartScreen(root);
            BuildOptionsModal(root);
            BuildHeroShowcaseModal(root);
            BuildIntroOverlay(root);

            _optionsModal.SetActive(false);
            _profileModal.SetActive(false);
            _introOverlay.SetActive(false);
            _showcaseStageRoot.SetActive(false);
            _startScreen.SetActive(showOnStart);
            RefreshContinueButton();
        }

        private void BuildShowcaseStage()
        {
            _showcaseStageRoot = new GameObject("HeroShowcaseStage_3D");
            _showcaseStageRoot.transform.position = new Vector3(280f, -40f, 280f);

            // Warm dark circular stone & cyber-teal glow pedestal
            var stoneBase = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            stoneBase.name = "PedestalStone";
            Destroy(stoneBase.GetComponent<Collider>());
            stoneBase.transform.SetParent(_showcaseStageRoot.transform, false);
            stoneBase.transform.localPosition = new Vector3(0f, -0.14f, 0f);
            stoneBase.transform.localScale = new Vector3(2.9f, 0.14f, 2.9f);
            Shader lit = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            var stoneMat = new Material(lit);
            stoneMat.color = new Color(0.18f, 0.16f, 0.14f);
            if (stoneMat.HasProperty("_BaseColor")) stoneMat.SetColor("_BaseColor", new Color(0.18f, 0.16f, 0.14f));
            stoneBase.GetComponent<Renderer>().sharedMaterial = stoneMat;

            var glowRing = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            glowRing.name = "PedestalGlowRing";
            Destroy(glowRing.GetComponent<Collider>());
            glowRing.transform.SetParent(_showcaseStageRoot.transform, false);
            glowRing.transform.localPosition = new Vector3(0f, -0.01f, 0f);
            glowRing.transform.localScale = new Vector3(2.15f, 0.02f, 2.15f);
            Shader unlit = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color");
            var glowMat = new Material(unlit);
            glowMat.color = new Color(0.22f, 0.78f, 0.62f, 1f);
            if (glowMat.HasProperty("_BaseColor")) glowMat.SetColor("_BaseColor", new Color(0.22f, 0.78f, 0.62f, 1f));
            glowRing.GetComponent<Renderer>().sharedMaterial = glowMat;

            // Hero Rotation Anchor
            var anchorGo = new GameObject("HeroModelAnchor");
            anchorGo.transform.SetParent(_showcaseStageRoot.transform, false);
            anchorGo.transform.localPosition = new Vector3(0f, 0.02f, 0f);
            _showcaseModelAnchor = anchorGo.transform;

            // Atmospheric Key & Ember Lights
            var lightGo = new GameObject("HeroStageKeyLight");
            lightGo.transform.SetParent(_showcaseStageRoot.transform, false);
            lightGo.transform.localPosition = new Vector3(-2.0f, 3.2f, -2.6f);
            lightGo.transform.LookAt(_showcaseModelAnchor);
            _showcaseKeyLight = lightGo.AddComponent<Light>();
            _showcaseKeyLight.type = LightType.Point;
            _showcaseKeyLight.range = 16f;
            _showcaseKeyLight.intensity = 18f;
            _showcaseKeyLight.color = new Color(1.0f, 0.76f, 0.48f);

            var rimGo = new GameObject("HeroStageRimLight");
            rimGo.transform.SetParent(_showcaseStageRoot.transform, false);
            rimGo.transform.localPosition = new Vector3(1.8f, 2.5f, 2.2f);
            var rimL = rimGo.AddComponent<Light>();
            rimL.type = LightType.Point;
            rimL.range = 14f;
            rimL.intensity = 14f;
            rimL.color = new Color(0.30f, 0.85f, 0.96f);

            // Showcase Camera
            var camGo = new GameObject("HeroShowcaseCam");
            camGo.transform.SetParent(_showcaseStageRoot.transform, false);
            camGo.transform.localPosition = new Vector3(0f, 1.32f, -3.95f);
            camGo.transform.LookAt(_showcaseStageRoot.transform.position + new Vector3(0f, 1.00f, 0f));
            _showcaseCam = camGo.AddComponent<Camera>();
            _showcaseCam.fieldOfView = 36f;
            _showcaseCam.clearFlags = CameraClearFlags.SolidColor;
            _showcaseCam.backgroundColor = new Color(0.055f, 0.068f, 0.095f, 1f);
            _showcaseRt = new RenderTexture(1280, 720, 16);
            _showcaseCam.targetTexture = _showcaseRt;
            _showcaseCam.enabled = false;
        }

        public void OpenStartScreen()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _profileModal?.SetActive(false);
            _optionsModal?.SetActive(false);
            if (_showcaseStageRoot != null) _showcaseStageRoot.SetActive(false);
            if (_showcaseCam != null) _showcaseCam.enabled = false;
            _startScreen?.SetActive(true);
            RefreshContinueButton();
        }

        public void DismissStartAndProfile()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _profileModal?.SetActive(false);
            _optionsModal?.SetActive(false);
            if (_showcaseStageRoot != null) _showcaseStageRoot.SetActive(false);
            if (_showcaseCam != null) _showcaseCam.enabled = false;
            _startScreen?.SetActive(false);
        }

        public void OpenProfileScreen()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _startScreen?.SetActive(false);
            _optionsModal?.SetActive(false);
            _collaboratorSubPanel?.SetActive(false);
            _profileModal?.SetActive(true);
            if (_showcaseStageRoot != null) _showcaseStageRoot.SetActive(true);
            if (_showcaseCam != null) _showcaseCam.enabled = true;
            SelectHeroSlot(_selectedHeroIdx);
        }

        public void OpenOptions()
        {
            RefreshOptionsTexts();
            _optionsModal?.SetActive(true);
        }

        public void StartIntroCinematic()
        {
            _startScreen?.SetActive(false);
            _profileModal?.SetActive(false);
            _optionsModal?.SetActive(false);
            if (_showcaseStageRoot != null) _showcaseStageRoot.SetActive(false);
            if (_showcaseCam != null) _showcaseCam.enabled = false;
            _introOverlay?.SetActive(true);
            _introPlaying = true;
            EnterIntroStep(1);
        }

        private void RefreshContinueButton()
        {
            if (_continueBtn == null || _controller == null) return;
            _continueBtn.gameObject.SetActive(_controller.HasSavedGame);
        }

        private void BuildStartScreen(Transform root)
        {
            _startScreen = Dev2UiBuilder.CreatePanel(root, "GameStartScreen", Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, Color.black, false, false);
            var srt = _startScreen.GetComponent<RectTransform>();
            srt.offsetMin = Vector2.zero; srt.offsetMax = Vector2.zero;

            var bgGo = new GameObject("StartBgArtwork");
            bgGo.transform.SetParent(_startScreen.transform, false);
            var bgImg = bgGo.AddComponent<RawImage>();
            var bgTex = Resources.Load<Texture2D>("UI/ReLoopStartBg");
            if (bgTex != null) { bgImg.texture = bgTex; bgImg.color = Color.white; }
            var bgrt = bgImg.rectTransform;
            bgrt.anchorMin = Vector2.zero; bgrt.anchorMax = Vector2.one;
            bgrt.offsetMin = Vector2.zero; bgrt.offsetMax = Vector2.zero;

            Dev2UiBuilder.CreateButton(_startScreen.transform, "START GAME", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 266f), new Vector2(320, 56), Dev2UiBuilder.MedinaEcoGreen, OpenProfileScreen, 22);
            Dev2UiBuilder.CreateButton(_startScreen.transform, "CAMPAGNE S1-S7", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(-166, 200f), new Vector2(190, 48), Dev2UiBuilder.MedinaGoldAccent, () => ReLoopTN.Integration.ReMedinaGameBridge.Instance?.OpenCampaignFlow(), 15);
            Dev2UiBuilder.CreateButton(_startScreen.transform, "OPTIONS", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(84, 200f), new Vector2(190, 48), Dev2UiBuilder.MedinaBlueAccent, OpenOptions, 16);
            Dev2UiBuilder.CreateButton(_startScreen.transform, "QUITTER", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 142f), new Vector2(260, 46), Dev2UiBuilder.MedinaTerracotta, () =>
            {
                if (Application.isEditor)
                    _controller?.RaiseStatus("Mode Éditeur : utilisez Stop Play dans Unity pour quitter.");
                else
                    Application.Quit();
            }, 18);

            _continueBtn = Dev2UiBuilder.CreateButton(_startScreen.transform, "CONTINUER", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 82f), new Vector2(260, 46), Dev2UiBuilder.MedinaGoldAccent, () =>
            {
                if (_controller != null && _controller.LoadProgress())
                {
                    _startScreen.SetActive(false);
                    Dev2AudioManager.Instance?.PlayUpgrade();
                }
            }, 18);
        }

        private void BuildOptionsModal(Transform root)
        {
            _optionsModal = Dev2UiBuilder.CreatePanel(root, "StartOptionsModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(520, 340), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_optionsModal.transform, "OPTIONS DU SYSTÈME", Dev2UiBuilder.MedinaBlueAccent, Dev2UiBuilder.MedinaGoldAccent, 42f, 20);

            var soundBtn = Dev2UiBuilder.CreateButton(_optionsModal.transform, "AUDIO : ACTIVÉ", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 34), new Vector2(360, 50), Dev2UiBuilder.MedinaBlueAccent, () =>
            {
                if (Dev2AudioManager.Instance != null)
                    Dev2AudioManager.Instance.SetMuted(!Dev2AudioManager.Instance.IsMuted);
                RefreshOptionsTexts();
            }, 18);
            _soundOptionText = soundBtn.GetComponentInChildren<Text>();

            var camBtn = Dev2UiBuilder.CreateButton(_optionsModal.transform, "CAMÉRA : TÊTE 360°", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -32), new Vector2(360, 50), Dev2UiBuilder.MedinaEcoGreen, () =>
            {
                _controller?.ToggleCameraMode();
                RefreshOptionsTexts();
            }, 18);
            _cameraOptionText = camBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_optionsModal.transform, "BACK", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(180, 44), Dev2UiBuilder.MedinaTerracotta, () => _optionsModal.SetActive(false), 17);
        }

        private void RefreshOptionsTexts()
        {
            if (_soundOptionText != null)
            {
                bool muted = Dev2AudioManager.Instance != null && Dev2AudioManager.Instance.IsMuted;
                _soundOptionText.text = muted ? "AUDIO : COUPÉ" : "AUDIO : ACTIVÉ";
            }
            if (_cameraOptionText != null && _controller != null)
            {
                _cameraOptionText.text = _controller.CameraMode == CameraViewMode.CollectorPOV
                    ? "CAMÉRA : SUR LA TÊTE 360°"
                    : "CAMÉRA : VUE STRATÉGIE";
            }
        }

        private void BuildHeroShowcaseModal(Transform root)
        {
            // Fullscreen Showcase Container (renders 3D Pedestal behind clean UI panels)
            _profileModal = Dev2UiBuilder.CreatePanel(root, "InitialProfileModal", Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, new Color(0.04f, 0.05f, 0.08f, 1f), false, false);
            var prt = _profileModal.GetComponent<RectTransform>();
            prt.offsetMin = Vector2.zero; prt.offsetMax = Vector2.zero;

            var stageView = new GameObject("HeroShowcaseFeed");
            stageView.transform.SetParent(_profileModal.transform, false);
            var stageRaw = stageView.AddComponent<RawImage>();
            stageRaw.texture = _showcaseRt;
            var srt = stageRaw.rectTransform;
            srt.anchorMin = Vector2.zero; srt.anchorMax = Vector2.one;
            srt.offsetMin = Vector2.zero; srt.offsetMax = Vector2.zero;

            // Top Title ("CHOOSE YOUR HERO" exact Image 1 & 2 layout)
            Dev2UiBuilder.CreateText(_profileModal.transform, 34, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(20, -64), new Vector2(-20, -18), Dev2UiBuilder.MedinaGoldAccent, "CHOOSE YOUR HERO", true).fontStyle = FontStyle.Bold;
            _heroTitleSubText = Dev2UiBuilder.CreateText(_profileModal.transform, 16, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(20, -92), new Vector2(-20, -62), new Color(0.84f, 0.84f, 0.80f), "CITOYEN GUARDIAN  ·  RELOOP TN", true);

            // Top-Right Collaborator Shortcut
            Dev2UiBuilder.CreateButton(_profileModal.transform, "PORTAIL COLLABORATEUR", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-24, -22), new Vector2(214, 38), Dev2UiBuilder.MedinaTealCard, () =>
            {
                _collaboratorSubPanel?.SetActive(!_collaboratorSubPanel.activeSelf);
            }, 13);

            // LEFT COLUMN: Character Grid Slots (Image 2 style) + Smoked Stat Card (Image 1 style)
            var gridCard = Dev2UiBuilder.CreatePanel(_profileModal.transform, "HeroSelectGridCard", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(36, -110), new Vector2(310, 184), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateText(gridCard.transform, 13, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(1, 1), new Vector2(14, -30), new Vector2(-14, -8), Dev2UiBuilder.MedinaCreamText, "SELECT ROLE & AVATAR", true).fontStyle = FontStyle.Bold;

            string[] slotTitles = { "CITIZEN\n(Homme)", "CITIZEN\n(Femme)", "BARBECHA\n(Homme)", "BARBECHA\n(Femme)" };
            string[] slotTags = { "CIT-H", "CIT-F", "BRB-H", "BRB-F" };
            for (int i = 0; i < 4; i++)
            {
                int idx = i;
                int col = i % 2;
                int row = i / 2;
                float px = 16 + col * 142;
                float py = -36 - row * 70;
                var btn = Dev2UiBuilder.CreateButton(gridCard.transform, $"{slotTags[i]}\n{slotTitles[i]}", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(px, py), new Vector2(134, 62), new Color(0.08f, 0.11f, 0.16f, 0.94f), () => SelectHeroSlot(idx), 12, false);
                _slotBorders[i] = btn.GetComponent<Image>();
            }

            // Left Lower Stat Card (exact Image 1 RPG layout)
            var statCard = Dev2UiBuilder.CreatePanel(_profileModal.transform, "HeroStatsPanel", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(36, -306), new Vector2(310, 316), Dev2UiBuilder.MedinaNavyCard);
            _leftLevelClassText = Dev2UiBuilder.CreateText(statCard.transform, 13, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(1, 1), new Vector2(14, -52), new Vector2(-14, -10), Dev2UiBuilder.MedinaGoldAccent, "LEVEL: 1\nCLASS: CITIZEN", true);

            string[] statLabels = { "HEALTH", "POWER", "SPEED", "ACCURACY", "ARMOR" };
            _statFills = new Image[5];
            _statValTexts = new Text[5];
            for (int i = 0; i < 5; i++)
            {
                float top = -66 - i * 32;
                var rowRes = Dev2UiBuilder.CreateStatRow(statCard.transform, statLabels[i], 0.7f, "80", Dev2UiBuilder.StatLimeBar, new Vector2(0, 1), new Vector2(1, 1), new Vector2(14, top - 24), new Vector2(-14, top));
                _statFills[i] = rowRes.fill;
                _statValTexts[i] = rowRes.valText;
            }

            // 4 Square Gear Slots along bottom of Left Card (exact Image 1)
            string[] gearTags = { "ÉPÉE", "BOUCL.", "CANON", "BOMBE" };
            for (int i = 0; i < 4; i++)
            {
                var sqSlot = Dev2UiBuilder.CreatePanel(statCard.transform, "GearSlot_" + i, new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(18 + i * 70, 16), new Vector2(60, 56), new Color(0.08f, 0.10f, 0.14f, 0.92f), true, false);
                Dev2UiBuilder.CreateText(sqSlot.transform, 11, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(3, 3), new Vector2(-3, -3), Dev2UiBuilder.MedinaGoldAccent, gearTags[i], true).fontStyle = FontStyle.Bold;
            }

            // RIGHT COLUMN: Title + Hollow Gold Circular Perk Rings (matching Image 1 & 2)
            _rightRoleTitleText = Dev2UiBuilder.CreateText(_profileModal.transform, 26, TextAnchor.UpperLeft, new Vector2(1, 1), new Vector2(1, 1), new Vector2(-330, -162), new Vector2(-32, -120), Dev2UiBuilder.MedinaCreamText, "CITOYEN", true);
            _rightRoleTitleText.fontStyle = FontStyle.Bold;
            _rightRoleSubText = Dev2UiBuilder.CreateText(_profileModal.transform, 15, TextAnchor.UpperLeft, new Vector2(1, 1), new Vector2(1, 1), new Vector2(-330, -196), new Vector2(-32, -164), Dev2UiBuilder.StatCyanBar, "Gardien de la Médina", true);

            string[] perkCodes = { "SCAN\nIA", "TRI\n3 SEC", "BRIG.\nBOSS", "DONS\n5 GO" };
            for (int i = 0; i < 4; i++)
            {
                Dev2UiBuilder.CreateMedallion(_profileModal.transform, perkCodes[i], Dev2UiBuilder.MedinaNavyCard, Dev2UiBuilder.GoldRimColor, new Vector2(1, 1), new Vector2(1, 1), new Vector2(0.5f, 0.5f), new Vector2(-92, -264 - i * 86), 68f, 12);
            }

            // Collaborator Sub-Panel
            _collaboratorSubPanel = Dev2UiBuilder.CreatePanel(_profileModal.transform, "CollaboratorPanel", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(620, 220), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_collaboratorSubPanel.transform, "PORTAIL COLLABORATEUR RELOOP TN", Dev2UiBuilder.MedinaTerracotta, Dev2UiBuilder.MedinaGoldAccent, 40f, 18);
            Dev2UiBuilder.CreateText(_collaboratorSubPanel.transform, 16, TextAnchor.MiddleCenter, new Vector2(0, 0.28f), new Vector2(1, 0.78f), new Vector2(20, 0), new Vector2(-20, 0), Dev2UiBuilder.MedinaCreamText, "Espace Associations, Collectivités & Industries de Recyclage :\nPortail Web connecté au serveur ReMedina (/dashboard/)", true);
            Dev2UiBuilder.CreateButton(_collaboratorSubPanel.transform, "OUVRIR DASHBOARD", new Vector2(0.32f, 0), new Vector2(0.32f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(210, 40), Dev2UiBuilder.MedinaEcoGreen, () => ReLoopTN.Integration.ReMedinaGameBridge.Instance?.OpenCollaboratorDashboard(), 14);
            Dev2UiBuilder.CreateButton(_collaboratorSubPanel.transform, "FERMER", new Vector2(0.75f, 0), new Vector2(0.75f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(150, 40), Dev2UiBuilder.MedinaTerracotta, () => _collaboratorSubPanel.SetActive(false), 14);
            _collaboratorSubPanel.SetActive(false);

            // BOTTOM CENTER: Exact SELECT (Emerald) + BACK (Burnt Bronze) Plates from Image 1
            Dev2UiBuilder.CreateButton(_profileModal.transform, "SELECT", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(-86, 26), new Vector2(154, 46), Dev2UiBuilder.MedinaEcoGreen, () =>
            {
                var h = Heroes[_selectedHeroIdx];
                _controller?.SelectProfile(h.Profile, h.Gender);
                ReLoopTN.Integration.ReMedinaGameBridge.Instance?.SyncRoleAndGender(h.Profile, h.Gender);
                StartIntroCinematic();
            }, 17);

            Dev2UiBuilder.CreateButton(_profileModal.transform, "BACK", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(86, 26), new Vector2(154, 46), Dev2UiBuilder.MedinaTerracotta, OpenStartScreen, 17);
        }

        private void SelectHeroSlot(int idx)
        {
            _selectedHeroIdx = Mathf.Clamp(idx, 0, Heroes.Length - 1);
            HeroSpec h = Heroes[_selectedHeroIdx];

            if (_heroTitleSubText != null) _heroTitleSubText.text = h.Title;
            if (_rightRoleTitleText != null) _rightRoleTitleText.text = h.Title;
            if (_rightRoleSubText != null) _rightRoleSubText.text = h.RoleSub;
            if (_leftLevelClassText != null) _leftLevelClassText.text = $"LEVEL: {(_controller != null ? _controller.PlayerLevel : 1)}\n{h.ClassLabel}";

            float[] ratios = { h.Hp / 150f, h.Power / 50f, h.Speed / 100f, h.Accuracy / 100f, h.Armor / 100f };
            int[] vals = { h.Hp, h.Power, h.Speed, h.Accuracy, h.Armor };
            for (int i = 0; i < 5; i++)
            {
                if (_statFills != null && _statFills[i] != null)
                {
                    _statFills[i].fillAmount = Mathf.Clamp01(ratios[i]);
                    _statFills[i].color = h.Accent;
                }
                if (_statValTexts != null && _statValTexts[i] != null)
                    _statValTexts[i].text = vals[i].ToString();
            }

            for (int i = 0; i < _slotBorders.Length; i++)
            {
                if (_slotBorders[i] == null) continue;
                var outline = _slotBorders[i].GetComponent<Outline>();
                if (outline != null)
                    outline.effectColor = i == _selectedHeroIdx ? Color.white : new Color(0.52f, 0.44f, 0.28f, 0.55f);
            }

            // Instantiate 3D Hero on Pedestal
            if (_showcaseModelAnchor != null)
            {
                if (_activeShowcaseModel != null) Destroy(_activeShowcaseModel);
                var prefab = Resources.Load<GameObject>(h.PrefabPath);
#if UNITY_EDITOR
                if (prefab == null) prefab = UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(h.PrefabPath);
#endif
                if (prefab != null)
                {
                    _activeShowcaseModel = Instantiate(prefab, _showcaseModelAnchor);
                    _activeShowcaseModel.transform.localPosition = Vector3.zero;
                    _activeShowcaseModel.transform.localRotation = Quaternion.Euler(0f, -12f, 0f);
                    // Disable runtime AI/NPC controllers on preview dummy
                    foreach (var mb in _activeShowcaseModel.GetComponentsInChildren<MonoBehaviour>(true))
                    {
                        if (mb is BarbechaWorkerAI || mb is CivilianNpcController) mb.enabled = false;
                    }
                    foreach (var col in _activeShowcaseModel.GetComponentsInChildren<Collider>(true)) col.enabled = false;
                }
            }

            _controller?.SelectProfile(h.Profile, h.Gender);
        }

        private void BuildIntroOverlay(Transform root)
        {
            _introOverlay = Dev2UiBuilder.CreatePanel(root, "IntroCinematicOverlay", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 24), new Vector2(920, 218), Dev2UiBuilder.MedinaNavyCard);

            _phoneNotifCard = Dev2UiBuilder.CreatePanel(root, "SmartphoneNotifCard", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -28), new Vector2(560, 80), Dev2UiBuilder.MedinaTealCard);
            Dev2UiBuilder.CreateMedallion(_phoneNotifCard.transform, "MSG", Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaGoldAccent, new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(16, 0), 46f, 13);
            Dev2UiBuilder.CreateText(_phoneNotifCard.transform, 15, TextAnchor.MiddleLeft, Vector2.zero, Vector2.one, new Vector2(74, 8), new Vector2(-14, -8), Dev2UiBuilder.MedinaCreamText, "NOTIFICATION TÉLÉPHONE : RELOOP TN\n\"Votre quartier appelle à l'aide — Découvrez la mission !\"", true).fontStyle = FontStyle.Bold;
            _phoneNotifCard.SetActive(false);

            _introStepTitle = Dev2UiBuilder.CreateText(_introOverlay.transform, 20, TextAnchor.MiddleLeft, new Vector2(0, 1), new Vector2(0.84f, 1), new Vector2(22, -48), new Vector2(-10, -14), Dev2UiBuilder.MedinaGoldAccent, "", true);
            _introStepTitle.fontStyle = FontStyle.Bold;
            _introTimerText = Dev2UiBuilder.CreateText(_introOverlay.transform, 20, TextAnchor.MiddleRight, new Vector2(0.84f, 1), new Vector2(1, 1), new Vector2(0, -48), new Vector2(-22, -14), Dev2UiBuilder.MedinaCreamText, "", true);
            _introProgressFill = Dev2UiBuilder.CreateProgressBar(_introOverlay.transform, "IntroBar", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -56), new Vector2(870, 8), new Color(0.10f, 0.14f, 0.20f), Dev2UiBuilder.StatCyanBar);
            _introStepBody = Dev2UiBuilder.CreateText(_introOverlay.transform, 17, TextAnchor.MiddleLeft, new Vector2(0, 0.30f), new Vector2(1, 0.72f), new Vector2(24, 0), new Vector2(-24, 0), Dev2UiBuilder.MedinaCreamText, "", true);

            Dev2UiBuilder.CreateButton(_introOverlay.transform, "NEXT STEP", new Vector2(0.35f, 0), new Vector2(0.35f, 0), new Vector2(0.5f, 0), new Vector2(0, 16), new Vector2(210, 42), Dev2UiBuilder.MedinaEcoGreen, () => EnterIntroStep(_introStep + 1), 15);
            Dev2UiBuilder.CreateButton(_introOverlay.transform, "SKIP INTRO", new Vector2(0.68f, 0), new Vector2(0.68f, 0), new Vector2(0.5f, 0), new Vector2(0, 16), new Vector2(210, 42), Dev2UiBuilder.MedinaTerracotta, FinishIntro, 15);
        }

        private void EnterIntroStep(int step)
        {
            _introStep = step;
            _phoneNotifCard?.SetActive(false);

            if (step == 1)
            {
                _stepDuration = 5.5f; _stepTimer = _stepDuration;
                _introStepTitle.text = "SCÈNE 1A — DÉCOUVRIR LE PROBLÈME (VILLE & CÔTE)";
                _introStepBody.text = "Eau côtière polluée, déchets dans la Médina, conteneurs débordants et plastiques jusqu'à la mer.\nChaque geste réel peut transformer notre ville.";
            }
            else if (step == 2)
            {
                _stepDuration = 4.0f; _stepTimer = _stepDuration;
                _phoneNotifCard?.SetActive(true);
                _introStepTitle.text = "SCÈNE 1B — CHEZ VOUS : NOTIFICATION SMARTPHONE";
                _introStepBody.text = "Vous consultez votre smartphone à la maison lorsqu'une alerte ReLoop TN apparaît.\nVous vous levez, prêt à passer à l'action pour votre quartier !";
            }
            else if (step == 3)
            {
                _stepDuration = 15.0f; _stepTimer = _stepDuration;
                _introStepTitle.text = "SCÈNE 1C — SPOT PUBLICITAIRE RELOOP TN (15s)";
                _introStepBody.text = reLoopAdVideoClip != null
                    ? "Lecture de la vidéo ReLoop TN..."
                    : "« Vous n'avez pas besoin de changer le monde seul. Commencez par changer votre quartier ! »\nScan IA YOLO · Soutien aux Barbecha · Boss hebdomadaire · Récompenses réelles.";
                Dev2AudioManager.Instance?.PlayRafiqClip();
            }
            else FinishIntro();
        }

        private void FinishIntro()
        {
            _introPlaying = false;
            _phoneNotifCard?.SetActive(false);
            _introOverlay?.SetActive(false);
            _controller?.RaiseStatus("Bienvenue ! Scannez les déchets avec YOLO IA, nettoyez la Médina et défiez les Pollueurs.");
        }

        private void Update()
        {
            if (_showcaseStageRoot != null && _showcaseStageRoot.activeSelf && _activeShowcaseModel != null)
                _activeShowcaseModel.transform.Rotate(Vector3.up, 22f * Time.unscaledDeltaTime, Space.Self);

            if (_cam == null) _cam = Camera.main;
            if (_startScreen != null && _startScreen.activeSelf) return;
            if (!_introPlaying) return;

            _stepTimer -= Time.deltaTime;
            if (_introTimerText != null) _introTimerText.text = $"({Mathf.CeilToInt(Mathf.Max(0f, _stepTimer))}s)";
            if (_introProgressFill != null) _introProgressFill.fillAmount = 1f - Mathf.Clamp01(_stepTimer / Mathf.Max(0.1f, _stepDuration));

            if (_cam != null)
            {
                if (_introStep == 1)
                {
                    float t = Mathf.Clamp01(1f - _stepTimer / _stepDuration);
                    Vector3 camPos = Vector3.Lerp(new Vector3(0f, 8f, -18f), new Vector3(36f, 11f, 68f), t);
                    Vector3 lookPos = Vector3.Lerp(new Vector3(0f, 1.5f, 22f), new Vector3(44f, 0f, 115f), t);
                    _cam.transform.position = Vector3.Lerp(_cam.transform.position, camPos, Time.deltaTime * 2.5f);
                    _cam.transform.LookAt(lookPos);
                }
                else if (_introStep == 2 && _controller != null)
                {
                    Vector3 homeFocus = _controller.transform.position + Vector3.up * 1.6f;
                    _cam.transform.position = Vector3.Lerp(_cam.transform.position, _controller.transform.position + new Vector3(1.5f, 2.0f, -2.2f), Time.deltaTime * 3.5f);
                    _cam.transform.LookAt(homeFocus);
                }
            }

            if (_stepTimer <= 0f) EnterIntroStep(_introStep + 1);
        }
    }
}
