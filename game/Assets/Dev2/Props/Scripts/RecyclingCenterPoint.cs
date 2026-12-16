using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Recycling Micro-Point / Center that the Businessman can upgrade (Level 1 -> 2 -> 3)
    /// and adjust prices for, displaying a clickable world-space Upgrade icon and 80/5/3/12 split.
    /// </summary>
    public class RecyclingCenterPoint : MonoBehaviour, IInteractable
    {
        [SerializeField] private string centerName = "Centre de Recyclage Medina";
        [SerializeField] private int level = 1;
        [SerializeField] private int maxLevel = 3;
        [SerializeField] private float pricePerKgTnd = 2.0f;
        [SerializeField] private GameObject level1Visual;
        [SerializeField] private GameObject level2Visual;
        [SerializeField] private GameObject level3Visual;

        private float _totalKgProcessed;
        private float _totalPaidTnd;
        private Transform _upgradeIconTransform;
        private Transform _arrowTransform;
        private Text _upgradeIconText;
        private Image _upgradeIconBg;
        private Camera _cam;

        public string CenterName => centerName;
        public int Level => level;
        public int MaxLevel => maxLevel;
        public float PricePerKgTnd => pricePerKgTnd;
        public float TotalKgProcessed => _totalKgProcessed;
        public float TotalPaidTnd => _totalPaidTnd;
        public int UpgradeCostTnd => level * 20;

        public string InteractionPrompt => $"{centerName} (Lv.{level}) - {EffectivePricePerKg:F2} TND/kg";
        public float EffectivePricePerKg => pricePerKgTnd * (1f + (level - 1) * 0.35f);

        private void Start()
        {
            _cam = Camera.main;
            CreateFloatingUpgradeIcon();
            EnsureFloatingArrow();
            RefreshVisuals();
        }

        public void EnsureFloatingArrow()
        {
            var existing = transform.Find("CenterPointerArrow");
            if (existing != null)
            {
                _arrowTransform = existing;
                return;
            }

            var arrowRoot = new GameObject("CenterPointerArrow");
            arrowRoot.transform.SetParent(transform, false);
            arrowRoot.transform.localPosition = new Vector3(0f, 5.1f, 0f);
            _arrowTransform = arrowRoot.transform;

            Shader shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            var arrowMat = new Material(shader);
            Color arrowCol = new Color(0.15f, 1.0f, 0.45f);
            arrowMat.color = arrowCol;
            if (arrowMat.HasProperty("_BaseColor")) arrowMat.SetColor("_BaseColor", arrowCol);
            arrowMat.EnableKeyword("_EMISSION");
            if (arrowMat.HasProperty("_EmissionColor")) arrowMat.SetColor("_EmissionColor", arrowCol * 2.4f);

            // Shaft
            var shaft = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            DestroyImmediateSafe(shaft.GetComponent<Collider>());
            shaft.transform.SetParent(arrowRoot.transform, false);
            shaft.transform.localPosition = new Vector3(0f, 0.55f, 0f);
            shaft.transform.localScale = new Vector3(0.28f, 0.55f, 0.28f);
            shaft.GetComponent<Renderer>().sharedMaterial = arrowMat;

            // Stepped downward arrowhead (3 stacked rings forming a sharp 3D downward pointer)
            float[] widths = { 0.95f, 0.62f, 0.30f };
            float[] yPos = { 0.05f, -0.22f, -0.48f };
            for (int i = 0; i < 3; i++)
            {
                var head = GameObject.CreatePrimitive(PrimitiveType.Cube);
                DestroyImmediateSafe(head.GetComponent<Collider>());
                head.transform.SetParent(arrowRoot.transform, false);
                head.transform.localPosition = new Vector3(0f, yPos[i], 0f);
                head.transform.localRotation = Quaternion.Euler(0f, 45f, 0f);
                head.transform.localScale = new Vector3(widths[i], 0.26f, widths[i]);
                head.GetComponent<Renderer>().sharedMaterial = arrowMat;
            }
        }

        private static void DestroyImmediateSafe(Object obj)
        {
            if (obj == null) return;
            if (Application.isPlaying) Destroy(obj);
            else DestroyImmediate(obj);
        }

        private void CreateFloatingUpgradeIcon()
        {
            if (transform.Find("CenterUpgradeIcon_Canvas") != null) return;

            var canvasGo = new GameObject("CenterUpgradeIcon_Canvas");
            canvasGo.transform.SetParent(transform, false);
            canvasGo.transform.localPosition = new Vector3(0f, 3.65f, 0f);
            _upgradeIconTransform = canvasGo.transform;

            var canvas = canvasGo.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.WorldSpace;
            var rt = canvas.GetComponent<RectTransform>();
            rt.sizeDelta = new Vector2(210f, 64f);
            rt.localScale = Vector3.one * 0.011f;

            var bgGo = new GameObject("Badge");
            bgGo.transform.SetParent(canvasGo.transform, false);
            _upgradeIconBg = bgGo.AddComponent<Image>();
            _upgradeIconBg.color = new Color(0.08f, 0.38f, 0.62f, 0.92f);
            var brt = _upgradeIconBg.rectTransform;
            brt.anchorMin = Vector2.zero;
            brt.anchorMax = Vector2.one;
            brt.offsetMin = Vector2.zero;
            brt.offsetMax = Vector2.zero;

            // Add collider on badge for direct 3D raycast click
            var col = canvasGo.AddComponent<BoxCollider>();
            col.size = new Vector3(210f, 64f, 12f);

            var txtGo = new GameObject("Label");
            txtGo.transform.SetParent(bgGo.transform, false);
            _upgradeIconText = txtGo.AddComponent<Text>();
            _upgradeIconText.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            _upgradeIconText.fontSize = 18;
            _upgradeIconText.fontStyle = FontStyle.Bold;
            _upgradeIconText.alignment = TextAnchor.MiddleCenter;
            _upgradeIconText.color = Color.white;
            var trt = _upgradeIconText.rectTransform;
            trt.anchorMin = Vector2.zero;
            trt.anchorMax = Vector2.one;
            trt.offsetMin = new Vector2(6f, 4f);
            trt.offsetMax = new Vector2(-6f, -4f);

            UpdateUpgradeIconText();
        }

        private void LateUpdate()
        {
            if (_cam == null) _cam = Camera.main;
            if (_upgradeIconTransform != null)
            {
                if (_cam != null)
                    _upgradeIconTransform.rotation = Quaternion.LookRotation(_upgradeIconTransform.position - _cam.transform.position);
                float bob = Mathf.Sin(Time.time * 2.5f) * 0.12f;
                _upgradeIconTransform.localPosition = new Vector3(0f, 3.85f + bob, 0f);
            }

            if (_arrowTransform != null)
            {
                float arrowBob = Mathf.Sin(Time.time * 3.2f) * 0.28f;
                _arrowTransform.localPosition = new Vector3(0f, 5.15f + arrowBob, 0f);
                _arrowTransform.Rotate(Vector3.up, 75f * Time.deltaTime, Space.Self);
            }
        }

        private void UpdateUpgradeIconText()
        {
            if (_upgradeIconText == null) return;
            if (level >= maxLevel)
            {
                _upgradeIconText.text = $"★ CENTRE MAX (Lv.{level}) ★\n{EffectivePricePerKg:F1} TND/kg";
                if (_upgradeIconBg != null) _upgradeIconBg.color = new Color(0.14f, 0.55f, 0.28f, 0.92f);
            }
            else
            {
                _upgradeIconText.text = $"▲ AMÉLIORER (Lv.{level}→{level + 1})\nCoût : {UpgradeCostTnd} TND";
                if (_upgradeIconBg != null) _upgradeIconBg.color = new Color(0.08f, 0.42f, 0.72f, 0.92f);
            }
        }

        public void SetVisualLevels(GameObject lv1, GameObject lv2, GameObject lv3)
        {
            level1Visual = lv1;
            level2Visual = lv2;
            level3Visual = lv3;
            RefreshVisuals();
        }

        public bool CanInteract(GameObject interactor) => true;

        public void Interact(GameObject interactor)
        {
            // Trigger mission event preview
            var mission = new HandoverMission
            {
                MissionId = "MOCK-" + Random.Range(100, 999),
                WasteCategory = WasteType.PET,
                EstimatedWeightKg = 2f,
                IsMicroPointHandover = true,
                Breakdown = PriceBreakdown.CreateDefault(2f * EffectivePricePerKg),
                IsCompleted = true
            };
            GameEvents.RaiseMissionCompleted(mission);
        }

        public bool TryUpgrade(ref float availableTnd)
        {
            if (level >= maxLevel) return false;
            int cost = UpgradeCostTnd;
            if (availableTnd < cost) return false;

            availableTnd -= cost;
            level++;
            RefreshVisuals();
            GameplayVfxSpawner.SpawnBurst(transform.position + Vector3.up * 1.2f, new Color(0.20f, 0.85f, 1.0f), 28, 4.5f, 0.18f);
            return true;
        }

        public void AdjustPrice(float deltaTnd)
        {
            pricePerKgTnd = Mathf.Clamp(pricePerKgTnd + deltaTnd, 1.0f, 6.0f);
        }

        public float DepositWaste(WasteType type, float weightKg)
        {
            float payout = weightKg * EffectivePricePerKg;
            _totalKgProcessed += weightKg;
            _totalPaidTnd += payout;
            GameEvents.RaiseCitizenPointsAwarded(Mathf.RoundToInt(weightKg * 10f));
            return payout;
        }

        public PriceBreakdown GetLatestPriceBreakdown(float sampleKg = 1f)
        {
            return PriceBreakdown.CreateDefault(sampleKg * EffectivePricePerKg);
        }

        private void RefreshVisuals()
        {
            if (level1Visual != null) level1Visual.SetActive(true);
            if (level2Visual != null) level2Visual.SetActive(level >= 2);
            if (level3Visual != null) level3Visual.SetActive(level >= 3);
            UpdateUpgradeIconText();
        }
    }
}
