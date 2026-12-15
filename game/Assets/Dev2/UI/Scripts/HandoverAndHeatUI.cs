using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Dev 2 Phase D3 + D4: Handover / QR validation / 80-5-3-12 transparent pricing popup
    /// and Heatwave / Worker Safety ("Je ne me sens pas bien") interface.
    /// </summary>
    public class HandoverAndHeatUI : MonoBehaviour, IRafiqMissionService
    {
        private GameObject _handoverPanel;
        private GameObject _heatPanel;
        private Text _handoverDetails;
        private Text _heatStatusText;
        private ReLoopSquadSandboxController _controller;

        public void Build(Transform canvasRoot, ReLoopSquadSandboxController controller)
        {
            _controller = controller;
            BuildHandoverPanel(canvasRoot);
            BuildHeatPanel(canvasRoot);
            _handoverPanel.SetActive(false);
            _heatPanel.SetActive(false);
        }

        public void OpenHandover()
        {
            _heatPanel?.SetActive(false);
            _handoverPanel?.SetActive(true);
            RefreshHandoverDetails();
        }

        public void OpenHeatSafety()
        {
            _handoverPanel?.SetActive(false);
            _heatPanel?.SetActive(true);
            RefreshHeatText();
        }

        public WorkerProfile[] GetAvailableWorkers() => new[]
        {
            new WorkerProfile { WorkerId = "W1", DisplayName = "Karim (Barbecha)", ZoneName = "Médina Nord", QrBadgeCode = "RELOOP-QR-001", IsInShadeSafeZone = true },
            new WorkerProfile { WorkerId = "W2", DisplayName = "Salma (Barbecha)", ZoneName = "Souk El Attarine", QrBadgeCode = "RELOOP-QR-002", IsInShadeSafeZone = true }
        };

        public HandoverMission CreateMission(string workerId, WasteType wasteType, float weightKg, bool useMicroPoint)
        {
            var workers = GetAvailableWorkers();
            float rate = _controller != null && _controller.PrimaryCenter != null ? _controller.PrimaryCenter.EffectivePricePerKg : 2f;
            var mission = new HandoverMission
            {
                MissionId = "MSN-" + Random.Range(100, 999),
                AssignedWorker = workers[0],
                WasteCategory = wasteType,
                EstimatedWeightKg = weightKg,
                IsMicroPointHandover = useMicroPoint,
                Breakdown = PriceBreakdown.CreateDefault(weightKg * rate),
                IsCompleted = false
            };
            GameEvents.RaiseMissionCreated(mission);
            return mission;
        }

        public bool ValidateQrCode(string missionId, string qrCode) => !string.IsNullOrEmpty(qrCode) && qrCode.StartsWith("RELOOP-QR");

        public void RequestWorkerRest(string workerId, string reason) => _controller?.TriggerWorkerRest();

        private void RefreshHandoverDetails()
        {
            if (_handoverDetails == null) return;
            float kg = 3.0f;
            float rate = _controller != null && _controller.PrimaryCenter != null ? _controller.PrimaryCenter.EffectivePricePerKg : 2.0f;
            PriceBreakdown b = PriceBreakdown.CreateDefault(kg * rate);
            _handoverDetails.text =
                $"Carte Employé : Karim (Badge RELOOP-QR-001)\n" +
                $"Livraison : {kg:F1} kg  •  Total : {b.TotalAmountTnd:F2} TND\n\n" +
                $"Répartition Transparente :\n" +
                $"  • {b.WorkerSharePercent}% Employé ({b.TotalAmountTnd * 0.80f:F2} TND)\n" +
                $"  • {b.SocialProtectionPercent}% Protection Sociale ({b.TotalAmountTnd * 0.05f:F2} TND)\n" +
                $"  • {b.EquipmentSafetyPercent}% Équipement & Sécurité ({b.TotalAmountTnd * 0.03f:F2} TND)\n" +
                $"  • {b.PlatformSharePercent}% Plateforme ReLoop TN ({b.TotalAmountTnd * 0.12f:F2} TND)";
        }

        private void RefreshHeatText()
        {
            if (_heatStatusText == null) return;
            bool hot = _controller != null && _controller.HeatwaveActive;
            _heatStatusText.text = hot
                ? "ALERTE CANICULE (39°C) !\nUtilisez les zones d'ombre ou envoyez vos employés se reposer."
                : "Météo normale (24°C) — Zones d'ombre et points d'eau actifs.";
        }

        private void BuildHandoverPanel(Transform root)
        {
            _handoverPanel = Dev2UiBuilder.CreatePanel(root, "HandoverModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(700, 420), new Color(0.06f, 0.09f, 0.13f, 0.96f));
            Dev2UiBuilder.CreateText(_handoverPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(0.45f, 0.85f, 1f), "MISSION RAFIQ & VALIDATION QR").fontStyle = FontStyle.Bold;
            _handoverDetails = Dev2UiBuilder.CreateText(_handoverPanel.transform, 20, TextAnchor.UpperLeft, new Vector2(0, 0.18f), new Vector2(1, 0.84f), new Vector2(26, 0), new Vector2(-26, -8), Color.white);

            Dev2UiBuilder.CreateButton(_handoverPanel.transform, "Valider QR & Payer", new Vector2(0.32f, 0), new Vector2(0.32f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(250, 48), new Color(0.16f, 0.62f, 0.36f), () =>
            {
                var m = CreateMission("W1", WasteType.PET, 3f, true);
                m.IsCompleted = ValidateQrCode(m.MissionId, m.AssignedWorker.QrBadgeCode);
                GameEvents.RaiseMissionCompleted(m);
                _controller?.NotifyGarbageDeposited(m.Breakdown.TotalAmountTnd * 0.25f, 3f);
                Dev2AudioManager.Instance?.PlayRafiqClip();
                _handoverPanel.SetActive(false);
            }, 17);
            Dev2UiBuilder.CreateButton(_handoverPanel.transform, "Fermer", new Vector2(0.75f, 0), new Vector2(0.75f, 0), new Vector2(0.5f, 0), new Vector2(0, 22), new Vector2(180, 48), new Color(0.45f, 0.22f, 0.22f), () => _handoverPanel.SetActive(false), 17);
        }

        private void BuildHeatPanel(Transform root)
        {
            _heatPanel = Dev2UiBuilder.CreatePanel(root, "HeatSafetyModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(700, 340), new Color(0.14f, 0.08f, 0.05f, 0.96f));
            Dev2UiBuilder.CreateText(_heatPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(1f, 0.72f, 0.25f), "CHALEUR & SÉCURITÉ EMPLOYÉS").fontStyle = FontStyle.Bold;
            _heatStatusText = Dev2UiBuilder.CreateText(_heatPanel.transform, 20, TextAnchor.MiddleCenter, new Vector2(0, 0.35f), new Vector2(1, 0.80f), new Vector2(24, 0), new Vector2(-24, 0), Color.white);

            Dev2UiBuilder.CreateButton(_heatPanel.transform, "Simuler Canicule", new Vector2(0.20f, 0), new Vector2(0.20f, 0), new Vector2(0.5f, 0), new Vector2(0, 24), new Vector2(200, 48), new Color(0.82f, 0.44f, 0.12f), () =>
            {
                if (_controller != null) _controller.SetHeatwave(!_controller.HeatwaveActive);
                RefreshHeatText();
            }, 16);
            Dev2UiBuilder.CreateButton(_heatPanel.transform, "Je ne me sens pas bien", new Vector2(0.55f, 0), new Vector2(0.55f, 0), new Vector2(0.5f, 0), new Vector2(0, 24), new Vector2(240, 48), new Color(0.18f, 0.55f, 0.72f), () =>
            {
                RequestWorkerRest("all", "Heat safety");
                _heatPanel.SetActive(false);
            }, 16);
            Dev2UiBuilder.CreateButton(_heatPanel.transform, "Fermer", new Vector2(0.87f, 0), new Vector2(0.87f, 0), new Vector2(0.5f, 0), new Vector2(0, 24), new Vector2(130, 48), new Color(0.45f, 0.22f, 0.22f), () => _heatPanel.SetActive(false), 16);
        }
    }
}
