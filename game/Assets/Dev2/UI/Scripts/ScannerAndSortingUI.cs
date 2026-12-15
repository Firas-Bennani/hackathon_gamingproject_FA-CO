using System;
using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Dev 2 Phase D1 + D2: Waste Scanner overlay (mock YOLO UI) and 3-second Sorting Mini-Game
    /// with Darija / Arabic / French educational tips.
    /// </summary>
    public class ScannerAndSortingUI : MonoBehaviour, IWasteScannerService
    {
        private GameObject _scannerPanel;
        private GameObject _sortingPanel;
        private Text _scanResultText;
        private Text _sortPromptText;
        private Text _sortTimerText;
        private Text _sortTipText;
        private Image _sortTimerFill;

        private WasteType _currentWaste;
        private float _sortTimer;
        private bool _sortingActive;

        private static readonly string[] DarijaTips =
        {
            "PET: Bouteilles plastique -> Poubelle Bleue! (Dabouza plastika)",
            "Aluminium: Canettes -> Poubelle Jaune! (Boîtes métal)",
            "Verre: Bouteilles en verre -> Poubelle Verte! (Bellar)",
            "Cardboard: Carton plié -> Poubelle Orange! (Kartoun)",
            "Organic: Restes alimentaires -> Compost! (Fadhalat tabiaa)"
        };

        public void Build(Transform canvasRoot)
        {
            BuildScannerPanel(canvasRoot);
            BuildSortingPanel(canvasRoot);
            _scannerPanel.SetActive(false);
            _sortingPanel.SetActive(false);
        }

        public void OpenScanner()
        {
            _sortingPanel?.SetActive(false);
            _scannerPanel?.SetActive(true);
        }

        public void OpenSortingChallenge()
        {
            _scannerPanel?.SetActive(false);
            _sortingPanel?.SetActive(true);
            StartRound((WasteType)UnityEngine.Random.Range(0, 5));
        }

        public void Scan(Action<WasteScanResult> onCompleted, WasteType? forcedMockCategory = null)
        {
            WasteType cat = forcedMockCategory ?? (WasteType)UnityEngine.Random.Range(0, 5);
            var res = new WasteScanResult
            {
                Category = cat,
                Confidence = UnityEngine.Random.Range(0.88f, 0.99f),
                Label = cat.ToString(),
                IsMockResult = true
            };
            if (_scanResultText != null)
                _scanResultText.text = $"Détecté : {res.Label}  ({res.Confidence * 100f:F0}% confiance - Mock)";
            GameEvents.RaiseWasteScanned(res);
            onCompleted?.Invoke(res);
        }

        private void StartRound(WasteType target)
        {
            _currentWaste = target;
            _sortTimer = 3.0f;
            _sortingActive = true;
            if (_sortPromptText != null)
                _sortPromptText.text = $"TRIEZ EN 3 SEC : {target}";
            if (_sortTipText != null)
                _sortTipText.text = DarijaTips[(int)target];
        }

        private void SubmitSort(WasteType chosen)
        {
            if (!_sortingActive) return;
            _sortingActive = false;
            bool ok = chosen == _currentWaste;
            int pts = ok ? 25 : 0;
            GameEvents.RaiseWasteSorted(_currentWaste, ok, pts);
            if (ok) GameEvents.RaiseCitizenPointsAwarded(pts);

            if (_sortPromptText != null)
                _sortPromptText.text = ok ? $"BRAVO ! +{pts} pts Citoyen" : $"Raté ! C'était {_currentWaste}";
        }

        private void Update()
        {
            if (!_sortingActive) return;
            _sortTimer -= Time.deltaTime;
            if (_sortTimerText != null) _sortTimerText.text = $"{Mathf.Max(0f, _sortTimer):F1}s";
            if (_sortTimerFill != null) _sortTimerFill.fillAmount = Mathf.Clamp01(_sortTimer / 3.0f);

            if (_sortTimer <= 0f)
            {
                _sortingActive = false;
                GameEvents.RaiseWasteSorted(_currentWaste, false, 0);
                if (_sortPromptText != null) _sortPromptText.text = $"Temps écoulé ! ({_currentWaste})";
            }
        }

        private void BuildScannerPanel(Transform root)
        {
            _scannerPanel = Dev2UiBuilder.CreatePanel(root, "ScannerModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(720, 400), new Color(0.05f, 0.09f, 0.12f, 0.96f));
            Dev2UiBuilder.CreateText(_scannerPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(0.3f, 0.95f, 0.6f), "[ SCANNER IA — RETICLE CAMERA (MOCK) ]").fontStyle = FontStyle.Bold;
            _scanResultText = Dev2UiBuilder.CreateText(_scannerPanel.transform, 21, TextAnchor.MiddleCenter, new Vector2(0, 0.55f), new Vector2(1, 0.80f), new Vector2(20, 0), new Vector2(-20, 0), Color.white, "Touchez une catégorie pour tester le scan IA");

            Color[] cols = { new Color(0.14f, 0.52f, 0.88f), new Color(0.85f, 0.68f, 0.14f), new Color(0.18f, 0.65f, 0.32f), new Color(0.80f, 0.45f, 0.16f), new Color(0.45f, 0.30f, 0.18f) };
            for (int i = 0; i < 5; i++)
            {
                WasteType wt = (WasteType)i;
                Dev2UiBuilder.CreateButton(_scannerPanel.transform, wt.ToString(), new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(24 + i * 136, 98), new Vector2(126, 54), cols[i], () => Scan(null, wt), 17);
            }
            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "Lancer Tri 3s", new Vector2(0.30f, 0), new Vector2(0.30f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(220, 48), new Color(0.16f, 0.62f, 0.36f), OpenSortingChallenge, 18);
            Dev2UiBuilder.CreateButton(_scannerPanel.transform, "Fermer", new Vector2(0.72f, 0), new Vector2(0.72f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(180, 48), new Color(0.45f, 0.22f, 0.22f), () => _scannerPanel.SetActive(false), 18);
        }

        private void BuildSortingPanel(Transform root)
        {
            _sortingPanel = Dev2UiBuilder.CreatePanel(root, "SortingMiniGameModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(740, 420), new Color(0.06f, 0.10f, 0.14f, 0.96f));
            _sortPromptText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 26, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(0.82f, 1), new Vector2(20, -60), new Vector2(-10, -16), new Color(1f, 0.9f, 0.45f), "TRIEZ EN 3 SEC");
            _sortPromptText.fontStyle = FontStyle.Bold;
            _sortTimerText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 24, TextAnchor.MiddleCenter, new Vector2(0.82f, 0.85f), new Vector2(0.98f, 0.96f), Vector2.zero, Vector2.zero, Color.white, "3.0s");

            var barBg = Dev2UiBuilder.CreatePanel(_sortingPanel.transform, "TimerBg", new Vector2(0.5f, 0.78f), new Vector2(0.5f, 0.78f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(620, 20), new Color(0.2f, 0.2f, 0.25f));
            var fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(barBg.transform, false);
            _sortTimerFill = fillGo.AddComponent<Image>();
            _sortTimerFill.color = new Color(0.2f, 0.88f, 0.45f);
            _sortTimerFill.type = Image.Type.Filled;
            _sortTimerFill.fillMethod = Image.FillMethod.Horizontal;
            var frt = _sortTimerFill.rectTransform;
            frt.anchorMin = Vector2.zero; frt.anchorMax = Vector2.one;
            frt.offsetMin = Vector2.zero; frt.offsetMax = Vector2.zero;

            _sortTipText = Dev2UiBuilder.CreateText(_sortingPanel.transform, 19, TextAnchor.MiddleCenter, new Vector2(0, 0.45f), new Vector2(1, 0.70f), new Vector2(24, 0), new Vector2(-24, 0), new Color(0.82f, 0.95f, 0.88f));

            Color[] cols = { new Color(0.14f, 0.52f, 0.88f), new Color(0.85f, 0.68f, 0.14f), new Color(0.18f, 0.65f, 0.32f), new Color(0.80f, 0.45f, 0.16f), new Color(0.45f, 0.30f, 0.18f) };
            for (int i = 0; i < 5; i++)
            {
                WasteType wt = (WasteType)i;
                Dev2UiBuilder.CreateButton(_sortingPanel.transform, wt.ToString(), new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(26 + i * 140, 102), new Vector2(130, 56), cols[i], () => SubmitSort(wt), 17);
            }
            Dev2UiBuilder.CreateButton(_sortingPanel.transform, "Nouveau Défi", new Vector2(0.32f, 0), new Vector2(0.32f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(210, 48), new Color(0.18f, 0.55f, 0.35f), OpenSortingChallenge, 18);
            Dev2UiBuilder.CreateButton(_sortingPanel.transform, "Fermer", new Vector2(0.70f, 0), new Vector2(0.70f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(180, 48), new Color(0.45f, 0.22f, 0.22f), () => _sortingPanel.SetActive(false), 18);
        }
    }
}
