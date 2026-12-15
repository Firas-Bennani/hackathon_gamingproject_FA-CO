using UnityEngine;
using UnityEngine.UI;
using UnityEngine.Video;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Modern Game Start welcome screen (over live 3D Tunisian Medina), Options modal,
    /// 3-Profile Selector (Citoyen, Travailleur H/F, Collaborateur), and 4-Step Intro Cinematic.
    /// </summary>
    public class ProfileAndIntroUI : MonoBehaviour
    {
        [Header("Optional 15s ReLoop TN Video Ad Clip")]
        [SerializeField] private VideoClip reLoopAdVideoClip;

        private GameObject _startScreen;
        private GameObject _optionsModal;
        private GameObject _profileModal;
        private GameObject _workerGenderSubPanel;
        private GameObject _collaboratorSubPanel;
        private GameObject _introOverlay;

        private Button _continueBtn;
        private Button _maleSelectBtn;
        private Button _femaleSelectBtn;
        private Text _soundOptionText;
        private Text _cameraOptionText;
        private Text _introStepTitle;
        private Text _introStepBody;
        private Text _introTimerText;

        private ReLoopSquadSandboxController _controller;
        private bool _introPlaying;
        private int _introStep;
        private float _stepTimer;
        private Camera _cam;

        public bool IsBlockingGameplay =>
            (_startScreen != null && _startScreen.activeSelf) ||
            (_profileModal != null && _profileModal.activeSelf) ||
            _introPlaying;

        public void Build(Transform root, ReLoopSquadSandboxController controller, bool showOnStart = true)
        {
            _controller = controller;
            _cam = Camera.main;

            BuildStartScreen(root);
            BuildOptionsModal(root);
            BuildProfileScreen(root);
            BuildIntroOverlay(root);

            _optionsModal.SetActive(false);
            _profileModal.SetActive(false);
            _introOverlay.SetActive(false);
            _startScreen.SetActive(showOnStart);
            RefreshContinueButton();
        }

        public void OpenStartScreen()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _profileModal?.SetActive(false);
            _optionsModal?.SetActive(false);
            _startScreen?.SetActive(true);
            RefreshContinueButton();
        }

        public void DismissStartAndProfile()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _profileModal?.SetActive(false);
            _optionsModal?.SetActive(false);
            _startScreen?.SetActive(false);
        }

        public void OpenProfileScreen()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _startScreen?.SetActive(false);
            _optionsModal?.SetActive(false);
            _workerGenderSubPanel?.SetActive(false);
            _collaboratorSubPanel?.SetActive(false);
            _profileModal?.SetActive(true);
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
            // Full-screen Game Start backdrop using the exact user-provided ReMadina / ReLoop TN artwork
            _startScreen = Dev2UiBuilder.CreatePanel(root, "GameStartScreen", Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, Color.black, false, false);
            var srt = _startScreen.GetComponent<RectTransform>();
            srt.offsetMin = Vector2.zero; srt.offsetMax = Vector2.zero;

            var bgGo = new GameObject("StartBgArtwork");
            bgGo.transform.SetParent(_startScreen.transform, false);
            var bgImg = bgGo.AddComponent<RawImage>();
            var bgTex = Resources.Load<Texture2D>("UI/ReLoopStartBg");
            if (bgTex != null)
            {
                bgImg.texture = bgTex;
                bgImg.color = Color.white;
            }
            var bgrt = bgImg.rectTransform;
            bgrt.anchorMin = Vector2.zero; bgrt.anchorMax = Vector2.one;
            bgrt.offsetMin = Vector2.zero; bgrt.offsetMax = Vector2.zero;

            // Clean glossy pill buttons positioned identically to the reference design (center cobblestone area)
            Dev2UiBuilder.CreateButton(_startScreen.transform, "▶   START GAME", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 266f), new Vector2(360, 62), new Color(0.24f, 0.78f, 0.16f, 0.98f), () =>
            {
                OpenProfileScreen();
            }, 25);

            Dev2UiBuilder.CreateButton(_startScreen.transform, "⚙   OPTIONS", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 198f), new Vector2(280, 50), new Color(0.14f, 0.48f, 0.80f, 0.97f), OpenOptions, 20);

            Dev2UiBuilder.CreateButton(_startScreen.transform, "×   QUITTER", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 136f), new Vector2(280, 48), new Color(0.32f, 0.39f, 0.48f, 0.97f), () =>
            {
                if (Application.isEditor)
                    _controller?.RaiseStatus("Mode Éditeur : utilisez Stop Play dans Unity pour quitter.");
                else
                    Application.Quit();
            }, 20);

            _continueBtn = Dev2UiBuilder.CreateButton(_startScreen.transform, "↻   CONTINUER", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0.5f), new Vector2(0, 74f), new Vector2(280, 46), new Color(0.10f, 0.65f, 0.48f, 0.97f), () =>
            {
                if (_controller != null && _controller.LoadProgress())
                {
                    _startScreen.SetActive(false);
                    Dev2AudioManager.Instance?.PlayUpgrade();
                }
            }, 19);
        }

        private void BuildOptionsModal(Transform root)
        {
            _optionsModal = Dev2UiBuilder.CreatePanel(root, "StartOptionsModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(520, 340), new Color(0.05f, 0.09f, 0.14f, 0.97f));
            Dev2UiBuilder.CreateText(_optionsModal.transform, 28, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -60), new Vector2(-16, -16), new Color(0.40f, 0.92f, 1f), "OPTIONS DU JEU").fontStyle = FontStyle.Bold;

            var soundBtn = Dev2UiBuilder.CreateButton(_optionsModal.transform, "Audio : ACTIVÉ", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, 46), new Vector2(360, 52), new Color(0.14f, 0.52f, 0.72f), () =>
            {
                if (Dev2AudioManager.Instance != null)
                    Dev2AudioManager.Instance.SetMuted(!Dev2AudioManager.Instance.IsMuted);
                RefreshOptionsTexts();
            }, 19);
            _soundOptionText = soundBtn.GetComponentInChildren<Text>();

            var camBtn = Dev2UiBuilder.CreateButton(_optionsModal.transform, "Caméra : Ramasseur", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0, -18), new Vector2(360, 52), new Color(0.16f, 0.58f, 0.42f), () =>
            {
                _controller?.ToggleCameraMode();
                RefreshOptionsTexts();
            }, 19);
            _cameraOptionText = camBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_optionsModal.transform, "Fermer", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(220, 48), new Color(0.32f, 0.36f, 0.44f), () => _optionsModal.SetActive(false), 18);
        }

        private void RefreshOptionsTexts()
        {
            if (_soundOptionText != null)
            {
                bool muted = Dev2AudioManager.Instance != null && Dev2AudioManager.Instance.IsMuted;
                _soundOptionText.text = muted ? "Audio : COUPÉ (Muet)" : "Audio : ACTIVÉ";
            }
            if (_cameraOptionText != null && _controller != null)
            {
                _cameraOptionText.text = _controller.CameraMode == CameraViewMode.CollectorPOV
                    ? "Caméra : Vision Ramasseur"
                    : "Caméra : Vue Stratégie";
            }
        }

        private void BuildProfileScreen(Transform root)
        {
            _profileModal = Dev2UiBuilder.CreatePanel(root, "InitialProfileModal", Vector2.zero, Vector2.one, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, new Color(0.04f, 0.07f, 0.10f, 0.94f), false, false);
            var prt = _profileModal.GetComponent<RectTransform>();
            prt.offsetMin = Vector2.zero; prt.offsetMax = Vector2.zero;

            Dev2UiBuilder.CreateButton(_profileModal.transform, "← Accueil", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -18), new Vector2(150, 44), new Color(0.24f, 0.30f, 0.38f), OpenStartScreen, 17);
            Dev2UiBuilder.CreateText(_profileModal.transform, 34, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(20, -74), new Vector2(-20, -16), new Color(0.35f, 0.96f, 0.55f), "RELOOP TN — CHOIX DU PROFIL").fontStyle = FontStyle.Bold;
            Dev2UiBuilder.CreateText(_profileModal.transform, 19, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(20, -110), new Vector2(-20, -76), new Color(0.86f, 0.92f, 0.95f), "Choisissez votre avatar (Homme ou Femme) et votre profil :");

            // Male / Female Avatar Selector
            _maleSelectBtn = Dev2UiBuilder.CreateButton(_profileModal.transform, "✓ HOMME (Barbecha)", new Vector2(0.5f, 0.77f), new Vector2(0.5f, 0.77f), new Vector2(0.5f, 0.5f), new Vector2(-150, 0), new Vector2(276, 52), new Color(0.16f, 0.68f, 0.36f), () => SelectGender(WorkerGender.Male), 19);
            _femaleSelectBtn = Dev2UiBuilder.CreateButton(_profileModal.transform, "FEMME (Barbecha)", new Vector2(0.5f, 0.77f), new Vector2(0.5f, 0.77f), new Vector2(0.5f, 0.5f), new Vector2(150, 0), new Vector2(276, 52), new Color(0.24f, 0.30f, 0.38f), () => SelectGender(WorkerGender.Female), 19);

            // 3 Profile Cards
            Dev2UiBuilder.CreateButton(_profileModal.transform, "CITOYEN\nMissions & Quartier", new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.5f), new Vector2(-340, 0), new Vector2(300, 162), new Color(0.14f, 0.56f, 0.34f), () =>
            {
                _controller?.SelectProfile(UserProfileType.Citizen, _controller.ActiveWorkerGender);
                StartIntroCinematic();
            }, 22, false);

            Dev2UiBuilder.CreateButton(_profileModal.transform, "TRAVAILLEUR (BARBECHA)\nCollecte & Équipe", new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.5f), new Vector2(0, 0), new Vector2(310, 162), new Color(0.14f, 0.46f, 0.78f), () =>
            {
                _collaboratorSubPanel.SetActive(false);
                _workerGenderSubPanel.SetActive(true);
            }, 22, false);

            Dev2UiBuilder.CreateButton(_profileModal.transform, "COLLABORATEUR\nPlateforme Partenaire", new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.49f), new Vector2(0.5f, 0.5f), new Vector2(340, 0), new Vector2(300, 162), new Color(0.72f, 0.46f, 0.14f), () =>
            {
                _workerGenderSubPanel.SetActive(false);
                _collaboratorSubPanel.SetActive(true);
            }, 22, false);

            _workerGenderSubPanel = Dev2UiBuilder.CreatePanel(_profileModal.transform, "WorkerGenderPanel", new Vector2(0.5f, 0.22f), new Vector2(0.5f, 0.22f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(680, 150), new Color(0.08f, 0.14f, 0.20f, 0.98f));
            Dev2UiBuilder.CreateText(_workerGenderSubPanel.transform, 20, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(12, -46), new Vector2(-12, -10), Color.white, "Égalité Travailleur Barbecha — Choisissez votre avatar :");
            Dev2UiBuilder.CreateButton(_workerGenderSubPanel.transform, "Avatar Masculin (Homme)", new Vector2(0.28f, 0.34f), new Vector2(0.28f, 0.34f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(270, 54), new Color(0.16f, 0.62f, 0.38f), () =>
            {
                _controller?.SelectProfile(UserProfileType.WorkerBarbecha, WorkerGender.Male);
                _profileModal.SetActive(false);
            }, 18);
            Dev2UiBuilder.CreateButton(_workerGenderSubPanel.transform, "Avatar Féminin (Femme)", new Vector2(0.72f, 0.34f), new Vector2(0.72f, 0.34f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(270, 54), new Color(0.16f, 0.50f, 0.80f), () =>
            {
                _controller?.SelectProfile(UserProfileType.WorkerBarbecha, WorkerGender.Female);
                _profileModal.SetActive(false);
            }, 18);
            _workerGenderSubPanel.SetActive(false);

            _collaboratorSubPanel = Dev2UiBuilder.CreatePanel(_profileModal.transform, "CollaboratorPanel", new Vector2(0.5f, 0.22f), new Vector2(0.5f, 0.22f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(700, 150), new Color(0.14f, 0.10f, 0.06f, 0.98f));
            Dev2UiBuilder.CreateText(_collaboratorSubPanel.transform, 19, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -78), new Vector2(-16, -12), Color.white, "Redirection vers la plateforme partenaires ReLoop TN (https://reloop-tn.partner — Intégration finale).");
            Dev2UiBuilder.CreateButton(_collaboratorSubPanel.transform, "Retour / Jouer en mode Ramasseur", new Vector2(0.5f, 0.28f), new Vector2(0.5f, 0.28f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(360, 48), new Color(0.20f, 0.60f, 0.36f), () => _profileModal.SetActive(false), 18);
            _collaboratorSubPanel.SetActive(false);

            Dev2UiBuilder.CreateButton(_profileModal.transform, "▶  Lancer la Partie Directement", new Vector2(0.5f, 0.05f), new Vector2(0.5f, 0.05f), new Vector2(0.5f, 0f), Vector2.zero, new Vector2(390, 50), new Color(0.18f, 0.72f, 0.26f), () => _profileModal.SetActive(false), 19);
        }

        private void SelectGender(WorkerGender gender)
        {
            _controller?.SetWorkerGender(gender);
            bool isMale = gender == WorkerGender.Male;
            if (_maleSelectBtn != null)
            {
                _maleSelectBtn.GetComponent<Image>().color = isMale ? new Color(0.16f, 0.68f, 0.36f) : new Color(0.24f, 0.30f, 0.38f);
                _maleSelectBtn.GetComponentInChildren<Text>().text = isMale ? "✓ HOMME (Barbecha)" : "HOMME (Barbecha)";
            }
            if (_femaleSelectBtn != null)
            {
                _femaleSelectBtn.GetComponent<Image>().color = !isMale ? new Color(0.16f, 0.52f, 0.80f) : new Color(0.24f, 0.30f, 0.38f);
                _femaleSelectBtn.GetComponentInChildren<Text>().text = !isMale ? "✓ FEMME (Barbecha)" : "FEMME (Barbecha)";
            }
        }

        private void BuildIntroOverlay(Transform root)
        {
            _introOverlay = Dev2UiBuilder.CreatePanel(root, "IntroCinematicOverlay", new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0.5f, 0), new Vector2(0, 28), new Vector2(920, 206), new Color(0.04f, 0.07f, 0.10f, 0.94f));
            _introStepTitle = Dev2UiBuilder.CreateText(_introOverlay.transform, 24, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(0.84f, 1), new Vector2(20, -48), new Vector2(-10, -14), new Color(0.35f, 0.95f, 0.60f));
            _introStepTitle.fontStyle = FontStyle.Bold;
            _introTimerText = Dev2UiBuilder.CreateText(_introOverlay.transform, 22, TextAnchor.UpperRight, new Vector2(0.84f, 1), new Vector2(1, 1), new Vector2(0, -48), new Vector2(-20, -14), new Color(1f, 0.88f, 0.40f));
            _introStepBody = Dev2UiBuilder.CreateText(_introOverlay.transform, 19, TextAnchor.MiddleLeft, new Vector2(0, 0.26f), new Vector2(1, 0.74f), new Vector2(20, 0), new Vector2(-20, 0), Color.white);

            Dev2UiBuilder.CreateButton(_introOverlay.transform, "Étape Suivante >", new Vector2(0.34f, 0), new Vector2(0.34f, 0), new Vector2(0.5f, 0), new Vector2(0, 14), new Vector2(220, 44), new Color(0.16f, 0.62f, 0.36f), () => EnterIntroStep(_introStep + 1), 17);
            Dev2UiBuilder.CreateButton(_introOverlay.transform, "Passer l'Intro >>", new Vector2(0.72f, 0), new Vector2(0.72f, 0), new Vector2(0.5f, 0), new Vector2(0, 14), new Vector2(220, 44), new Color(0.56f, 0.24f, 0.24f), FinishIntro, 17);
        }

        private void EnterIntroStep(int step)
        {
            _introStep = step;
            if (step == 1)
            {
                _stepTimer = 4.5f;
                _introStepTitle.text = "ÉTAPE 1 : LA MÉDINA & LA MER MENACÉES";
                _introStepBody.text = "Déchets abandonnés, poubelles débordantes et plastique jusqu'à la mer...\nChaque geste compte pour sauver notre quartier.";
            }
            else if (step == 2)
            {
                _stepTimer = 3.5f;
                _introStepTitle.text = "ÉTAPE 2 : CHEZ VOUS";
                _introStepBody.text = "Vous êtes chez vous et consultez votre téléphone...\nUne notification ReLoop TN apparaît !";
            }
            else if (step == 3)
            {
                _stepTimer = 15.0f;
                _introStepTitle.text = "ÉTAPE 3 : PUBLICITÉ RELOOP TN (15s — EMPLACEMENT VIDÉO)";
                _introStepBody.text = reLoopAdVideoClip != null
                    ? "Lecture de la vidéo ReLoop TN..."
                    : "« Chaque citoyen peut sauver son quartier en agissant dans la réalité et dans le jeu ! »\n(Emplacement prêt pour votre clip vidéo + voix off 15s)";
                Dev2AudioManager.Instance?.PlayRafiqClip();
            }
            else
            {
                FinishIntro();
            }
        }

        private void FinishIntro()
        {
            _introPlaying = false;
            _introOverlay?.SetActive(false);
            _controller?.RaiseStatus("C'est parti ! Ramassez les déchets et affrontez les Pollueurs !");
        }

        private void Update()
        {
            if (_cam == null) _cam = Camera.main;

            if (_startScreen != null && _startScreen.activeSelf)
                return;

            if (!_introPlaying) return;

            _stepTimer -= Time.deltaTime;
            if (_introTimerText != null)
                _introTimerText.text = $"({Mathf.CeilToInt(Mathf.Max(0f, _stepTimer))}s)";

            if (_cam != null)
            {
                if (_introStep == 1)
                {
                    float t = Time.time * 0.45f;
                    _cam.transform.position = Vector3.Lerp(_cam.transform.position, new Vector3(Mathf.Sin(t) * 4.5f, 4.5f, 8f), Time.deltaTime * 2f);
                    _cam.transform.LookAt(new Vector3(0f, 1.2f, 34f));
                }
                else if (_introStep == 2 && _controller != null)
                {
                    Vector3 homeFocus = _controller.transform.position + Vector3.up * 1.5f;
                    _cam.transform.position = Vector3.Lerp(_cam.transform.position, _controller.transform.position + new Vector3(1.4f, 1.9f, -2.2f), Time.deltaTime * 3f);
                    _cam.transform.LookAt(homeFocus);
                }
            }

            if (_stepTimer <= 0f)
                EnterIntroStep(_introStep + 1);
        }
    }
}
