using System;
using System.Collections.Generic;
using ReLoopTN.AI;
using ReLoopTN.Integration;
using ReLoopTN.Shared;
using UnityEngine;
using UnityEngine.UI;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Live YOLO11s ONNX Waste Scanner (connected to teammate's models/reloop_yolo11s.onnx),
    /// Photo + GPS Evidence Submission, Gamified 3-Second Sorting Challenge,
    /// and Scene 3 Non-Violent Anti-Littering Timed Challenge.
    /// </summary>
    public class ScannerAndSortingUI : MonoBehaviour, IWasteScannerService
    {
        private GameObject _scannerPanel;
        private GameObject _sortingPanel;
        private RawImage _cameraFeedView;
        private RectTransform _bboxContainer;
        private RectTransform _laserLine;
        private Text _scanResultText;
        private Text _gpsProofText;
        private Text _yoloStatusText;
        private Image _confidenceFill;
        private Text _camToggleLabel;

        private Text _sortPromptText;
        private Text _sortTimerText;
        private Text _sortTipText;
        private Text _sortProgressText;
        private Image _sortTimerFill;

        private ReLoopSquadSandboxController _controller;
        private YoloOnnxDetector _yoloDetector;
        private WebCamTexture _webCam;
        private RenderTexture _sceneSnapRt;
        private Texture2D[] _yoloSamples;
        private int _sampleIndex = -1;
        private bool _useRealWebcam;

        private readonly List<GameObject> _bboxWidgets = new List<GameObject>();
        private WasteType _lastScannedCategory = WasteType.PET;
        private bool _hasScannedItem;
        private bool _hasPhotoGpsProof;

        private WasteType _currentWaste;
        private float _sortTimer;
        private bool _sortingActive;
        private bool _litterChallengeMode;
        private int _challengeSortedCount;
        private float _interferenceCooldown;

        private static readonly Color[] ClassColors =
        {
            new Color(0.16f, 0.56f, 0.92f), // pet_plastic -> Blue
            new Color(0.88f, 0.70f, 0.16f), // can -> Yellow
            new Color(0.18f, 0.72f, 0.36f), // glass -> Green
            new Color(0.84f, 0.48f, 0.18f), // cardboard -> Orange
            new Color(0.50f, 0.34f, 0.20f)  // organic -> Brown
        };

        private static readonly string[] DarijaTips =
        {
            "pet_plastic (Plastikor) -> Bac BLEU : videz et écrasez la bouteille !",
            "can (Canetor) -> Bac JAUNE : aluminium recyclable à l'infini !",
            "glass (Verrax) -> Conteneur VERT : verre sans bouchon.",
            "cardboard (Kartonix) -> Bac ORANGE : pliez le carton.",
            "organic (Organox) -> Compost MARRON : engrais naturel Médina !"
        };

        public void Build(Transform canvasRoot)
        {
            _controller = FindAnyObjectByType<ReLoopSquadSandboxController>();
            _yoloDetector = GetComponent<YoloOnnxDetector>() ?? gameObject.AddComponent<YoloOnnxDetector>();
            _yoloSamples = Resources.LoadAll<Texture2D>("YoloSamples");
            BuildScannerPanel(canvasRoot);
            BuildSortingPanel(canvasRoot);
            _scannerPanel.SetActive(false);
            _sortingPanel.SetActive(false);
        }

        public void OpenScanner()
        {
            _sortingPanel?.SetActive(false);
            _scannerPanel?.SetActive(true);
            RefreshScannerFeed();
        }

        public void OpenSortingChallenge()
        {
            _litterChallengeMode = false;
            _scannerPanel?.SetActive(false);
            _sortingPanel?.SetActive(true);
            StartRound(_hasScannedItem ? _lastScannedCategory : (WasteType)UnityEngine.Random.Range(0, 5), 3.5f);
        }

        public void OpenLitterChallenge()
        {
            _litterChallengeMode = true;
            _challengeSortedCount = 0;
            _interferenceCooldown = 4.2f;
            _scannerPanel?.SetActive(false);
            _sortingPanel?.SetActive(true);
            StartRound((WasteType)UnityEngine.Random.Range(0, 5), 15.0f);
            if (_sortProgressText != null)
                _sortProgressText.text = "DÉFI ANTI-INCIVISME : 0 / 3 déchets protégés !";
        }

        /// <summary>
        /// Runs the real YOLO11s ONNX model on either the live WebCamTexture, a 3D scene camera capture,
        /// or the next loaded waste photo sample, and displays live detections + bounding boxes.
        /// </summary>
        public void RunYoloInferenceOnCurrentTexture(Texture sourceTex, string sourceLabel)
        {
            ClearBoundingBoxes();
            if (sourceTex == null || _yoloDetector == null)
                return;

            if (_cameraFeedView != null)
            {
                _cameraFeedView.texture = sourceTex;
                _cameraFeedView.color = Color.white;
            }

            List<YoloDetection> detections = _yoloDetector.Detect(sourceTex, 0.30f, 0.45f);
            if (_yoloStatusText != null)
                _yoloStatusText.text = $"YOLO11s ({_yoloDetector.BackendLabel}) · {detections.Count} détection(s) · {sourceLabel}";

            if (detections.Count > 0)
            {
                DrawBoundingBoxes(detections);
                YoloDetection top = detections[0];
                ApplyDetectionResult(top.WasteCategory, top.Confidence, $"{top.ClassName} -> {top.PollueurName} ({top.LabelFr})", false);
            }
            else
            {
                if (_confidenceFill != null) _confidenceFill.fillAmount = 0f;
                if (_scanResultText != null)
                    _scanResultText.text = $"YOLO11s ({sourceLabel}) : Aucun des 5 déchets détecté (>30%).\nEssayez une autre photo test, votre webcam, ou sélectionnez manuellement.";
            }
        }

        public void ScanNextYoloTestPhoto()
        {
            if (_yoloSamples == null || _yoloSamples.Length == 0)
                _yoloSamples = Resources.LoadAll<Texture2D>("YoloSamples");
            if (_yoloSamples == null || _yoloSamples.Length == 0)
            {
                Scan(null, WasteType.PET);
                return;
            }

            _useRealWebcam = false;
            if (_webCam != null && _webCam.isPlaying) _webCam.Stop();
            _sampleIndex = (_sampleIndex + 1) % _yoloSamples.Length;
            Texture2D tex = _yoloSamples[_sampleIndex];
            RunYoloInferenceOnCurrentTexture(tex, tex.name);
        }

        public void Capture3DSceneAndRunYolo()
        {
            Camera cam = Camera.main;
            if (cam == null) return;
            if (_sceneSnapRt == null) _sceneSnapRt = new RenderTexture(640, 360, 16);
            RenderTexture prevTarget = cam.targetTexture;
            cam.targetTexture = _sceneSnapRt;
            cam.Render();
            cam.targetTexture = prevTarget;

            _useRealWebcam = false;
            if (_webCam != null && _webCam.isPlaying) _webCam.Stop();
            RunYoloInferenceOnCurrentTexture(_sceneSnapRt, "Capture Médina 3D");
        }

        public void ScanCurrentSource()
        {
            if (_useRealWebcam && _webCam != null && _webCam.isPlaying)
                RunYoloInferenceOnCurrentTexture(_webCam, "Webcam Live");
            else if (_cameraFeedView != null && _cameraFeedView.texture != null && _cameraFeedView.texture != Texture2D.grayTexture)
                RunYoloInferenceOnCurrentTexture(_cameraFeedView.texture, "Image Active");
            else
                ScanNextYoloTestPhoto();
        }

        public void Scan(Action<WasteScanResult> onCompleted, WasteType? forcedMockCategory = null)
        {
            ClearBoundingBoxes();
            WasteType cat = forcedMockCategory ?? (WasteType)UnityEngine.Random.Range(0, 5);
            int cid = (int)cat;
            var meta = YoloOnnxDetector.MapClassMetadata(cid);
            float conf = UnityEngine.Random.Range(0.90f, 0.99f);
            var res = ApplyDetectionResult(cat, conf, $"{YoloOnnxDetector.YoloClasses[cid]} -> {meta.pollueur} ({meta.labelFr})", true);
            onCompleted?.Invoke(res);
        }

        private WasteScanResult ApplyDetectionResult(WasteType cat, float confidence, string displayDesc, bool isMock)
        {
            _lastScannedCategory = cat;
            _hasScannedItem = true;

            var res = new WasteScanResult
            {
                Category = cat,
                Confidence = confidence,
                Label = YoloOnnxDetector.YoloClasses[(int)cat],
                IsMockResult = isMock
            };

            if (_confidenceFill != null) _confidenceFill.fillAmount = confidence;
            if (_scanResultText != null)
            {
                string srcTag = isMock ? "Test Démo" : "YOLO11s ONNX";
                _scanResultText.text = $"CLASSE : {displayDesc}  ({confidence * 100f:F0}% · {srcTag})\n{DarijaTips[(int)cat]}";
            }

            GameEvents.RaiseWasteScanned(res);
            Dev2AudioManager.Instance?.PlayPickup();
            if (!isMock)
                ReMedinaGameBridge.Instance?.RegisterScan(cat, confidence);
            return res;
        }

        private void DrawBoundingBoxes(List<YoloDetection> detections)
        {
            if (_bboxContainer == null) return;
            Rect boxArea = _bboxContainer.rect;
            for (int i = 0; i < detections.Count; i++)
            {
                YoloDetection d = detections[i];
                Color c = ClassColors[Mathf.Clamp(d.ClassId, 0, ClassColors.Length - 1)];

                var boxGo = new GameObject("YoloBox_" + d.ClassName);
                boxGo.transform.SetParent(_bboxContainer, false);
                var img = boxGo.AddComponent<Image>();
                img.color = new Color(c.r, c.g, c.b, 0.16f);
                var outline = boxGo.AddComponent<Outline>();
                outline.effectColor = c;
                outline.effectDistance = new Vector2(2f, -2f);

                var rt = img.rectTransform;
                // NormalizedRect is Top-Left origin -> Unity UI anchors are Bottom-Left origin
                rt.anchorMin = new Vector2(d.NormalizedRect.xMin, 1f - d.NormalizedRect.yMax);
                rt.anchorMax = new Vector2(d.NormalizedRect.xMax, 1f - d.NormalizedRect.yMin);
                rt.offsetMin = Vector2.zero; rt.offsetMax = Vector2.zero;

                var lblBg = Dev2UiBuilder.CreatePanel(boxGo.transform, "Tag", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 0), Vector2.zero, new Vector2(180, 22), c, false, false);
                Dev2UiBuilder.CreateText(lblBg.transform, 11, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(4, 1), new Vector2(-4, -1), Color.white, $"{d.ClassName} {d.Confidence * 100f:F0}%", true).fontStyle = FontStyle.Bold;
                _bboxWidgets.Add(boxGo);
            }
        }

        private void ClearBoundingBoxes()
        {
            for (int i = 0; i < _bboxWidgets.Count; i++)
            {
                if (_bboxWidgets[i] != null) Destroy(_bboxWidgets[i]);
            }
            _bboxWidgets.Clear();
        }

        private void CapturePhotoAndGps()
        {
            if (!_hasScannedItem)
                ScanCurrentSource();

            _hasPhotoGpsProof = true;
            if (_controller != null)
            {
                var proof = _controller.CaptureMockPhotoAndGps(_lastScannedCategory);
                _controller.SubmitProofToPlatform(proof, null);
                if (_gpsProofText != null)
                {
                    _gpsProofText.text =
                        $"PREUVE VALIDÉE · Photo {proof.PhotoId} · GPS ({proof.Latitude:F4}°N, {proof.Longitude:F4}°E)\n" +
                        $"Classe {_lastScannedCategory} partagée aux Barbecha (Destination débloquée !)";
                }
                ReMedinaGameBridge.Instance?.SubmitBagPickup(_lastScannedCategory, proof.Latitude, proof.Longitude, 1.5f, (bagId, online) =>
                {
                    if (_gpsProofText != null)
                        _gpsProofText.text = online
                            ? $"SERVEUR REMEDINA SYNC · Sac {bagId} créé (n8n + Barbecha Collector notifiés !)\nGPS ({proof.Latitude:F4}°N, {proof.Longitude:F4}°E) · Classe {_lastScannedCategory}"
                            : $"PREUVE VALIDÉE LOCAL · Sac {bagId} (Hors-ligne) · GPS ({proof.Latitude:F4}°N, {proof.Longitude:F4}°E)";
                });
            }
            Dev2AudioManager.Instance?.PlayUpgrade();
        }

        public void ClassifyCurrentWithBackendServer()
        {
            Texture tex = _cameraFeedView != null ? _cameraFeedView.texture : null;
            if (tex == null)
            {
                ScanNextYoloTestPhoto();
                tex = _cameraFeedView != null ? _cameraFeedView.texture : null;
            }
            if (_yoloStatusText != null) _yoloStatusText.text = "Analyse Serveur YOLO+CLIP en cours…";
            var bridge = ReMedinaGameBridge.Instance;
            if (bridge == null) { ScanCurrentSource(); return; }
            bridge.ClassifyWithBackendServer(tex, (res, err) =>
            {
                if (res == null)
                {
                    if (_yoloStatusText != null) _yoloStatusText.text = "Serveur hors-ligne (" + err + ") — Bascule YOLO11s local GPU";
                    RunYoloInferenceOnCurrentTexture(tex, "YOLO11s Local");
                    return;
                }
                if (res.status == "none" || (string.IsNullOrEmpty(res.material) && (res.guesses == null || res.guesses.Length == 0)))
                {
                    if (_scanResultText != null) _scanResultText.text = "Serveur YOLO+CLIP : Aucun déchet identifié sur cette vue.";
                    return;
                }
                string chosen = res.material;
                if (string.IsNullOrEmpty(chosen) && res.guesses != null && res.guesses.Length > 0) chosen = res.guesses[0].material;
                WasteType wt = ReMedinaGameBridge.FromBackendMaterial(chosen);
                string tag = res.status == "unsure" && res.guesses != null && res.guesses.Length >= 2
                    ? $"YOLO+CLIP hésite ({res.guesses[0].material} / {res.guesses[1].material})"
                    : $"YOLO+CLIP Serveur ({res.status})";
                if (_yoloStatusText != null) _yoloStatusText.text = $"{tag} · {res.elapsed_ms:F0} ms";
                ApplyDetectionResult(wt, Mathf.Max(0.55f, res.confidence), $"{chosen} ({tag})", false);
            });
        }

        private void ToggleRealWebCam()
        {
            _useRealWebcam = !_useRealWebcam;
            if (_useRealWebcam)
            {
                try
                {
                    if (_webCam == null && WebCamTexture.devices != null && WebCamTexture.devices.Length > 0)
                        _webCam = new WebCamTexture(WebCamTexture.devices[0].name, 640, 480);
                    if (_webCam != null)
                    {
                        _webCam.Play();
                        if (_cameraFeedView != null) { _cameraFeedView.texture = _webCam; _cameraFeedView.color = Color.white; }
                        if (_camToggleLabel != null) _camToggleLabel.text = "WEBCAM : ON";
                        return;
                    }
                }
                catch { }
                _useRealWebcam = false;
                if (_yoloStatusText != null)
                    _yoloStatusText.text = "Aucune webcam détectée — Utilisez 'Tester Photo YOLO' ou 'Capturer Scène 3D'.";
            }
            else if (_webCam != null && _webCam.isPlaying)
            {
                _webCam.Stop();
            }
            RefreshScannerFeed();
        }

        private void RefreshScannerFeed()
        {
            if (_camToggleLabel != null)
                _camToggleLabel.text = _useRealWebcam ? "WEBCAM : ON" : "ACTIVER WEBCAM";
            if (_useRealWebcam && _webCam != null && _cameraFeedView != null)
            {
                _cameraFeedView.texture = _webCam;
                _cameraFeedView.color = Color.white;
            }
            else if (_cameraFeedView != null && _cameraFeedView.texture == null)
            {
                ScanNextYoloTestPhoto();
            }
        }

        private void StartRound(WasteType target, float durationSec)
        {
            _currentWaste = target;
            _sortTimer = durationSec;
            _sortingActive = true;
            if (_sortPromptText != null)
                _sortPromptText.text = _litterChallengeMode
                    ? $"PROTÉGEZ LES BACS : TRIEZ [ {target.ToString().ToUpper()} ]"
                    : $"TRIEZ EN {durationSec:F1}s : [ {target.ToString().ToUpper()} ]";
            if (_sortTipText != null)
                _sortTipText.text = DarijaTips[(int)target];
            if (!_litterChallengeMode && _sortProgressText != null)
                _sortProgressText.text = "Choisissez le bon conteneur avant fin du chrono !";
        }

        private void SubmitSort(WasteType chosen)
        {
            if (!_sortingActive) return;

            bool ok = chosen == _currentWaste;
            if (_litterChallengeMode)
            {
                if (ok)
                {
                    _challengeSortedCount++;
                    Dev2AudioManager.Instance?.PlayPickup();
                    if (_challengeSortedCount >= 3)
                    {
                        _sortingActive = false;
                        GameEvents.RaiseWasteSorted(_currentWaste, true, 45);
                        GameEvents.RaiseCitizenPointsAwarded(45);
                        _controller?.NotifyGarbageDeposited(12f, 3.0f);
                        _controller?.CompleteDailyMissionDeposit();
                        if (_sortPromptText != null) _sortPromptText.text = "QUARTIER PROTÉGÉ ! (+45 pts · +12 TND)";
                        if (_sortProgressText != null) _sortProgressText.text = "3 / 3 déchets protégés !";
                        Dev2AudioManager.Instance?.PlayUpgrade();
                    }
                    else
                    {
                        _currentWaste = (WasteType)UnityEngine.Random.Range(0, 5);
                        _sortPromptText.text = $"BIEN ! ENCORE {3 - _challengeSortedCount} : [ {_currentWaste.ToString().ToUpper()} ]";
                        _sortTipText.text = DarijaTips[(int)_currentWaste];
                        _sortProgressText.text = $"Progression Défi : {_challengeSortedCount} / 3";
                    }
                }
                else
                {
                    Dev2AudioManager.Instance?.PlayHit();
                    _sortProgressText.text = $"Mauvais bac ! Ce déchet est : {_currentWaste}";
                }
                return;
            }

            _sortingActive = false;
            int pts = ok ? 25 : 0;
            GameEvents.RaiseWasteSorted(_currentWaste, ok, pts);
            if (ok)
            {
                GameEvents.RaiseCitizenPointsAwarded(pts);
                if (_hasPhotoGpsProof) { _hasPhotoGpsProof = false; _controller?.CompleteDailyMissionDeposit(); }
            }
            if (_sortPromptText != null)
                _sortPromptText.text = ok ? $"BRAVO ! +{pts} pts Citoyen" : $"Raté ! C'était : {_currentWaste}";
        }

        private void Update()
        {
            if (_scannerPanel != null && _scannerPanel.activeSelf && _laserLine != null)
            {
                float sweep = Mathf.Sin(Time.unscaledTime * 2.8f) * 80f;
                _laserLine.anchoredPosition = new Vector2(0f, sweep);
            }

            if (!_sortingActive) return;

            _sortTimer -= Time.deltaTime;
            float maxTime = _litterChallengeMode ? 15.0f : 3.5f;
            if (_sortTimerText != null) _sortTimerText.text = $"{Mathf.Max(0f, _sortTimer):F1}s";
            if (_sortTimerFill != null) _sortTimerFill.fillAmount = Mathf.Clamp01(_sortTimer / maxTime);

            if (_litterChallengeMode)
            {
                _interferenceCooldown -= Time.deltaTime;
                if (_interferenceCooldown <= 0f)
                {
                    _interferenceCooldown = 4.6f;
                    if (_challengeSortedCount > 0)
                    {
                        _challengeSortedCount--;
                        Dev2AudioManager.Instance?.PlayHit();
                        if (_sortProgressText != null)
                            _sortProgressText.text = $"ALERTE INCIVISME : 1 sac ressorti ! ({_challengeSortedCount} / 3)";
                    }
                }
            }

            if (_sortTimer <= 0f)
            {
                _sortingActive = false;
                GameEvents.RaiseWasteSorted(_currentWaste, false, 0);
                if (_sortPromptText != null)
                    _sortPromptText.text = _litterChallengeMode ? "Temps écoulé ! Réessayez." : $"Temps écoulé ({_currentWaste})";
            }
        }

        private void BuildScannerPanel(Transform root)
        {
            _scannerPanel = Dev2UiBuilder.CreatePanel(root, "ScannerModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(860, 560), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_scannerPanel.transform, "SCANNER IA YOLO11s — DÉTECTION ONNX EN DIRECT", Dev2UiBuilder.MedinaBlueAccent, Dev2UiBuilder.MedinaGoldAccent, 42f, 19);

            // Live Camera / Photo Viewfinder
            var vfBox = Dev2UiBuilder.CreatePanel(_scannerPanel.transform, "ViewfinderBox", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -56), new Vector2(800, 214), new Color(0.03f, 0.05f, 0.08f, 0.98f));
            var feedGo = new GameObject("CamFeed");
            feedGo.transform.SetParent(vfBox.transform, false);
            _cameraFeedView = feedGo.AddComponent<RawImage>();
            _cameraFeedView.color = new Color(0.10f, 0.14f, 0.18f, 0.96f);
            var frt = _cameraFeedView.rectTransform;
            frt.anchorMin = Vector2.zero; frt.anchorMax = Vector2.one;
            frt.offsetMin = new Vector2(6, 6); frt.offsetMax = new Vector2(-6, -6);

            var bboxGo = new GameObject("YoloBBoxContainer");
            bboxGo.transform.SetParent(vfBox.transform, false);
            _bboxContainer = bboxGo.AddComponent<RectTransform>();
            _bboxContainer.anchorMin = Vector2.zero; _bboxContainer.anchorMax = Vector2.one;
            _bboxContainer.offsetMin = new Vector2(6, 6); _bboxContainer.offsetMax = new Vector2(-6, -6);

            var laserGo = Dev2UiBuilder.CreatePanel(vfBox.transform, "LaserSweep", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(760, 2.5f), new Color(0.22f, 0.95f, 0.65f, 0.80f), false, false);
            _laserLine = laserGo.GetComponent<RectTransform>();

            // Top-bar controls inside viewfinder
            var camBtn = Dev2UiBuilder.CreateButton(vfBox.transform, "ACTIVER WEBCAM", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-10, -10), new Vector2(132, 30), Dev2UiBuilder.MedinaBlueAccent, ToggleRealWebCam, 10);
            _camToggleLabel = camBtn.GetComponentInChildren<Text>();
            Dev2UiBuilder.CreateButton(vfBox.transform, "TEST PHOTO YOLO", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-148, -10), new Vector2(132, 30), Dev2UiBuilder.MedinaEcoGreen, ScanNextYoloTestPhoto, 10);
            Dev2UiBuilder.CreateButton(vfBox.transform, "CAPTURER 3D", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-286, -10), new Vector2(114, 30), Dev2UiBuilder.MedinaTerracotta, Capture3DSceneAndRunYolo, 10);
            Dev2UiBuilder.CreateButton(vfBox.transform, "SERVEUR YOLO+CLIP", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-406, -10), new Vector2(134, 30), Dev2UiBuilder.MedinaGoldAccent, ClassifyCurrentWithBackendServer, 10);

            _yoloStatusText = Dev2UiBuilder.CreateText(vfBox.transform, 12, TextAnchor.MiddleLeft, new Vector2(0, 1), new Vector2(0.45f, 1), new Vector2(12, -36), new Vector2(-4, -8), Dev2UiBuilder.StatCyanBar, "YOLO11s prêt (5 classes)", true);
            _confidenceFill = Dev2UiBuilder.CreateProgressBar(vfBox.transform, "ConfidenceGauge", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(12, 10), new Vector2(220, 12), new Color(0.10f, 0.12f, 0.16f), Dev2UiBuilder.StatLimeBar);
            _confidenceFill.fillAmount = 0f;

            _scanResultText = Dev2UiBuilder.CreateText(_scannerPanel.transform, 15, TextAnchor.MiddleCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(28, -326), new Vector2(-28, -276), Dev2UiBuilder.MedinaCreamText, "Lancez 'Scanner Frame' ou testez une image pour détecter la classe YOLO.", true);
            _gpsProofText = Dev2UiBuilder.CreateText(_scannerPanel.transform, 13, TextAnchor.MiddleCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(28, -372), new Vector2(-28, -330), Dev2UiBuilder.MedinaGoldAccent, "Étape 2 : Enregistrez la photo + GPS avant le tri.", true);

            string[] labels = { "pet_plastic\nPlastikor", "can\nCanetor", "glass\nVerrax", "cardboard\nKartonix", "organic\nOrganox" };
            for (int i = 0; i < 5; i++)
            {
                WasteType wt = (WasteType)i;
                Dev2UiBuilder.CreateButton(_scannerPanel.transform, labels[i], new Vector2(0.11f + i * 0.195f, 0), new Vector2(0.11f + i * 0.195f, 0), new Vector2(0.5f, 0), new Vector2(0, 86), new Vector2(146, 62), ClassColors[i], () => Scan(null, wt), 13, false);
            }

            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "SCANNER FRAME", new Vector2(0.15f, 0), new Vector2(0.15f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(178, 44), Dev2UiBuilder.MedinaBlueAccent, ScanCurrentSource, 14);
            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "PHOTO + GPS", new Vector2(0.39f, 0), new Vector2(0.39f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(178, 44), Dev2UiBuilder.MedinaTerracotta, CapturePhotoAndGps, 14);
            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "TRIER (3s) ▶", new Vector2(0.63f, 0), new Vector2(0.63f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(178, 44), Dev2UiBuilder.MedinaEcoGreen, OpenSortingChallenge, 14);
            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "BACK", new Vector2(0.87f, 0), new Vector2(0.87f, 0), new Vector2(0.5f, 0), new Vector2(0, 18), new Vector2(148, 44), new Color(0.24f, 0.28f, 0.34f), () => _scannerPanel.SetActive(false), 14);
        }

        private void BuildSortingPanel(Transform root)
        {
            _sortingPanel = Dev2UiBuilder.CreatePanel(root, "SortingMiniGameModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(800, 460), Dev2UiBuilder.MedinaNavyCard);

            _sortPromptText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 22, TextAnchor.MiddleLeft, new Vector2(0, 1), new Vector2(0.80f, 1), new Vector2(24, -60), new Vector2(-8, -14), Dev2UiBuilder.MedinaGoldAccent, "TRIEZ EN 3 SEC", true);
            _sortPromptText.fontStyle = FontStyle.Bold;
            _sortTimerText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 22, TextAnchor.MiddleCenter, new Vector2(0.80f, 0.86f), new Vector2(0.97f, 0.96f), Vector2.zero, Vector2.zero, Color.white, "3.5s", true);
            _sortTimerText.fontStyle = FontStyle.Bold;

            _sortTimerFill = Dev2UiBuilder.CreateProgressBar(_sortingPanel.transform, "TimerBar", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -74), new Vector2(730, 16), new Color(0.10f, 0.14f, 0.18f), Dev2UiBuilder.StatLimeBar);
            _sortProgressText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 16, TextAnchor.MiddleCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(24, -142), new Vector2(-24, -100), Dev2UiBuilder.StatCyanBar, "", true);
            _sortProgressText.fontStyle = FontStyle.Bold;

            _sortTipText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 17, TextAnchor.MiddleCenter, new Vector2(0, 0.44f), new Vector2(1, 0.66f), new Vector2(28, 0), new Vector2(-28, 0), Dev2UiBuilder.MedinaCreamText, "", true);

            string[] binNames = { "BAC BLEU\npet_plastic", "BAC JAUNE\ncan", "BAC VERT\nglass", "BAC ORANGE\ncardboard", "COMPOST\norganic" };
            for (int i = 0; i < 5; i++)
            {
                WasteType wt = (WasteType)i;
                Dev2UiBuilder.CreateButton(_sortingPanel.transform, binNames[i], new Vector2(0.11f + i * 0.195f, 0), new Vector2(0.11f + i * 0.195f, 0), new Vector2(0.5f, 0), new Vector2(0, 96), new Vector2(140, 74), ClassColors[i], () => SubmitSort(wt), 14, false);
            }

            Dev2UiBuilder.CreateButton(_sortingPanel.transform, "SELECT NEW", new Vector2(0.24f, 0), new Vector2(0.24f, 0), new Vector2(0.5f, 0), new Vector2(0, 20), new Vector2(186, 44), Dev2UiBuilder.MedinaEcoGreen, OpenSortingChallenge, 15);
            Dev2UiBuilder.CreateButton(_sortingPanel.transform, "DÉFI ANTI-INCIVISME", new Vector2(0.55f, 0), new Vector2(0.55f, 0), new Vector2(0.5f, 0), new Vector2(0, 20), new Vector2(226, 44), Dev2UiBuilder.MedinaBlueAccent, OpenLitterChallenge, 14);
            Dev2UiBuilder.CreateButton(_sortingPanel.transform, "BACK", new Vector2(0.84f, 0), new Vector2(0.84f, 0), new Vector2(0.5f, 0), new Vector2(0, 20), new Vector2(154, 44), Dev2UiBuilder.MedinaTerracotta, () => { _sortingActive = false; _sortingPanel.SetActive(false); }, 15);
        }
    }
}
