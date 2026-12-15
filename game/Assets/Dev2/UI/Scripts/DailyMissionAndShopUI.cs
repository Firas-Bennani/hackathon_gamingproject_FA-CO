using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Sections 3, 4, 5 & 6:
    /// - Daily Real<->Virtual Missions (Map Spot -> Real Photo+GPS -> Return & Sort)
    /// - 3-Waste Pollueur Protection Challenge
    /// - Weekly Boss Equipment Shop + Day/Missed-Day Difficulty Simulator
    /// - Post-Boss Partner Rewards (5 Go Internet) or Keep in Wallet
    /// </summary>
    public class DailyMissionAndShopUI : MonoBehaviour
    {
        private GameObject _missionPanel;
        private GameObject _shopPanel;
        private GameObject _rewardsPanel;
        private Text _missionText;
        private Text _shopText;
        private Text _rewardsText;
        private ReLoopSquadSandboxController _controller;

        public void Build(Transform root, ReLoopSquadSandboxController controller)
        {
            _controller = controller;
            BuildMissionPanel(root);
            BuildShopPanel(root);
            BuildRewardsPanel(root);
            _missionPanel.SetActive(false);
            _shopPanel.SetActive(false);
            _rewardsPanel.SetActive(false);
        }

        public void OpenMissions()
        {
            _shopPanel.SetActive(false);
            _rewardsPanel.SetActive(false);
            _missionPanel.SetActive(true);
            RefreshMissionText();
        }

        public void OpenShop()
        {
            _missionPanel.SetActive(false);
            _rewardsPanel.SetActive(false);
            _shopPanel.SetActive(true);
            RefreshShopText();
        }

        public void OpenPartnerRewards()
        {
            _missionPanel.SetActive(false);
            _shopPanel.SetActive(false);
            _rewardsPanel.SetActive(true);
            RefreshRewardsText();
        }

        private void RefreshMissionText()
        {
            if (_controller == null || _missionText == null) return;
            var s = _controller.WeeklyState;
            string proofInfo = _controller.LatestProof.IsValidated
                ? $"Photo {_controller.LatestProof.PhotoId} • GPS ({_controller.LatestProof.Latitude:F4}, {_controller.LatestProof.Longitude:F4})"
                : "Aucune preuve envoyée";

            _missionText.text =
                $"JOUR {s.CurrentDay}/7  •  Score Quartier : {s.CollectiveNeighborhoodScore:F0}%  •  Points : {s.IndividualPoints}\n\n" +
                $"Étape actuelle : {_controller.MissionStage}\n" +
                $"Déchet réel demandé : {_controller.RequestedMissionWaste}\n" +
                $"Preuve Réelle (Caméra + GPS) : {proofInfo}\n\n" +
                "1. [Jeu] Rejoindre la zone indiquée\n" +
                "2. [Réalité] Ramasser, photographier + envoyer GPS aux Barbecha\n" +
                "3. [Jeu] Déposer 3 déchets au conteneur malgré le Pollueur !";
        }

        private void RefreshShopText()
        {
            if (_controller == null || _shopText == null) return;
            var s = _controller.WeeklyState;
            _shopText.text =
                $"Portefeuille : {s.VirtualWalletTnd:F1} TND  •  Jours manqués : {s.MissedDays}\n" +
                $"Puissance Boss fin de semaine : x{s.BossPowerMultiplier:F2}\n\n" +
                $"Équipement actuel :\n" +
                $"  • Épée Éco Lv.{s.GearSwordLevel} (+{s.GearSwordLevel * 12} Dégâts)\n" +
                $"  • Outil Collecteur Lv.{s.GearToolLevel} (+{s.GearToolLevel * 8} Dégâts)\n" +
                $"  • Armure Protection Lv.{s.GearArmorLevel}";
        }

        private void RefreshRewardsText()
        {
            if (_controller == null || _rewardsText == null) return;
            var s = _controller.WeeklyState;
            _rewardsText.text =
                $"Félicitations ! Choisissez comment utiliser vos récompenses :\n\n" +
                $"Points disponibles : {s.IndividualPoints} pts  •  Portefeuille : {s.VirtualWalletTnd:F1} TND\n" +
                "• Option 1 : Soutenir les partenaires ReLoop TN (ex: 5 Go Internet)\n" +
                "• Option 2 : Conserver vos récompenses pour la semaine suivante";
        }

        private void BuildMissionPanel(Transform root)
        {
            _missionPanel = Dev2UiBuilder.CreatePanel(root, "DailyMissionModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(760, 440), new Color(0.05f, 0.09f, 0.13f, 0.96f));
            Dev2UiBuilder.CreateText(_missionPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(0.35f, 0.95f, 0.60f), "MISSIONS QUOTIDIENNES (RÉALITÉ ↔ JEU)").fontStyle = FontStyle.Bold;
            _missionText = Dev2UiBuilder.CreateText(_missionPanel.transform, 19, TextAnchor.UpperLeft, new Vector2(0, 0.24f), new Vector2(1, 0.86f), new Vector2(24, 0), new Vector2(-24, -6), Color.white);

            Dev2UiBuilder.CreateButton(_missionPanel.transform, "1. Arriver sur Zone", new Vector2(0.18f, 0.16f), new Vector2(0.18f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(210, 48), new Color(0.16f, 0.46f, 0.72f), () => { _controller?.AdvanceMissionArriveAtSpot(); RefreshMissionText(); }, 16);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "2. Photo + GPS (Mock)", new Vector2(0.50f, 0.16f), new Vector2(0.50f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(220, 48), new Color(0.84f, 0.46f, 0.12f), () =>
            {
                if (_controller == null) return;
                var proof = _controller.CaptureMockPhotoAndGps(_controller.RequestedMissionWaste);
                _controller.SubmitProofToPlatform(proof, _ => RefreshMissionText());
            }, 16);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "3. Déposer & Valider", new Vector2(0.82f, 0.16f), new Vector2(0.82f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(210, 48), new Color(0.16f, 0.62f, 0.36f), () => { _controller?.CompleteDailyMissionDeposit(); RefreshMissionText(); }, 16);

            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Jour Suivant (Actif)", new Vector2(0.24f, 0.04f), new Vector2(0.24f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(220, 42), new Color(0.22f, 0.52f, 0.42f), () => { _controller?.SimulateNextDay(false); RefreshMissionText(); }, 16);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Simuler Jour Manqué", new Vector2(0.56f, 0.04f), new Vector2(0.56f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(220, 42), new Color(0.68f, 0.28f, 0.18f), () => { _controller?.SimulateNextDay(true); RefreshMissionText(); }, 16);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Fermer", new Vector2(0.86f, 0.04f), new Vector2(0.86f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(140, 42), new Color(0.45f, 0.22f, 0.22f), () => _missionPanel.SetActive(false), 16);
        }

        private void BuildShopPanel(Transform root)
        {
            _shopPanel = Dev2UiBuilder.CreatePanel(root, "BossGearShopModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(720, 400), new Color(0.08f, 0.07f, 0.12f, 0.96f));
            Dev2UiBuilder.CreateText(_shopPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(1f, 0.85f, 0.35f), "BOUTIQUE ÉQUIPEMENTS BOSS (FIN DE SEMAINE)").fontStyle = FontStyle.Bold;
            _shopText = Dev2UiBuilder.CreateText(_shopPanel.transform, 20, TextAnchor.UpperLeft, new Vector2(0, 0.26f), new Vector2(1, 0.86f), new Vector2(24, 0), new Vector2(-24, -6), Color.white);

            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Épée Éco (20 TND)", new Vector2(0.20f, 0.16f), new Vector2(0.20f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(205, 50), new Color(0.76f, 0.26f, 0.24f), () => { _controller?.BuyBossGear("sword", 20); RefreshShopText(); }, 17);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Outil Pro (15 TND)", new Vector2(0.50f, 0.16f), new Vector2(0.50f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(205, 50), new Color(0.18f, 0.55f, 0.38f), () => { _controller?.BuyBossGear("tool", 15); RefreshShopText(); }, 17);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Armure (20 TND)", new Vector2(0.80f, 0.16f), new Vector2(0.80f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(205, 50), new Color(0.22f, 0.44f, 0.72f), () => { _controller?.BuyBossGear("armor", 20); RefreshShopText(); }, 17);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Fermer", new Vector2(0.5f, 0.04f), new Vector2(0.5f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(180, 42), new Color(0.45f, 0.22f, 0.22f), () => _shopPanel.SetActive(false), 17);
        }

        private void BuildRewardsPanel(Transform root)
        {
            _rewardsPanel = Dev2UiBuilder.CreatePanel(root, "PartnerRewardsModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(720, 380), new Color(0.06f, 0.12f, 0.09f, 0.96f));
            Dev2UiBuilder.CreateText(_rewardsPanel.transform, 24, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(0.45f, 1f, 0.65f), "RÉCOMPENSES & PARTENAIRES RELOOP TN").fontStyle = FontStyle.Bold;
            _rewardsText = Dev2UiBuilder.CreateText(_rewardsPanel.transform, 20, TextAnchor.UpperLeft, new Vector2(0, 0.28f), new Vector2(1, 0.85f), new Vector2(24, 0), new Vector2(-24, -6), Color.white);

            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "5 Go Internet Gratuit (150 pts)", new Vector2(0.30f, 0.16f), new Vector2(0.30f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(285, 52), new Color(0.16f, 0.54f, 0.76f), () => { _controller?.RedeemPartnerReward(150, "5 Go Internet Gratuit"); RefreshRewardsText(); }, 17);
            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Conserver en Portefeuille", new Vector2(0.73f, 0.16f), new Vector2(0.73f, 0.16f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(265, 52), new Color(0.20f, 0.60f, 0.36f), () => { _controller?.RaiseStatus("Récompenses conservées dans votre portefeuille !"); _rewardsPanel.SetActive(false); }, 17);
            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Fermer", new Vector2(0.5f, 0.04f), new Vector2(0.5f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(160, 42), new Color(0.45f, 0.22f, 0.22f), () => _rewardsPanel.SetActive(false), 17);
        }
    }
}
