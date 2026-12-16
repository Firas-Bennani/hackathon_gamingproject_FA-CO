using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Gamified Daily Missions (Real Photo/GPS <-> Virtual Sorting), Complete 5-Item Boss Arsenal Shop,
    /// and Multi-Partner Real-World Rewards (Scene 2, Scene 4, & Scene 5).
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
        private ScannerAndSortingUI _scanner;

        public void Build(Transform root, ReLoopSquadSandboxController controller)
        {
            _controller = controller;
            _scanner = FindAnyObjectByType<ScannerAndSortingUI>();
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
                ? $"Photo {_controller.LatestProof.PhotoId} · GPS ({_controller.LatestProof.Latitude:F4}, {_controller.LatestProof.Longitude:F4})"
                : "Aucune preuve envoyée";

            _missionText.text =
                $"JOUR {s.CurrentDay}/7  ·  Médina : {s.CollectiveNeighborhoodScore:F0}%  ·  Points : {s.IndividualPoints}\n\n" +
                $"Étape : {_controller.MissionStage}  |  Cible réelle : {_controller.RequestedMissionWaste}\n" +
                $"Preuve Caméra + GPS : {proofInfo}\n\n" +
                "1. [Jeu] Rejoindre le point débloqué sur la carte\n" +
                "2. [Réalité] Scanner + Photo + GPS partagé aux Barbecha\n" +
                "3. [Jeu] Trier 3 déchets (Défi Zone) & alimenter la Médina";
        }

        private void RefreshShopText()
        {
            if (_controller == null || _shopText == null) return;
            var s = _controller.WeeklyState;
            _shopText.text =
                $"Portefeuille : {s.VirtualWalletTnd:F1} TND  ·  Jours manqués : {s.MissedDays}  ·  Puissance Boss : x{s.BossPowerMultiplier:F2}\n" +
                $"Épée Éco Lv.{s.GearSwordLevel} (+Attaque)  ·  Bouclier Lv.{s.GearShieldLevel} (+Défense/PV)\n" +
                $"Canon à Eau [V] Lv.{s.GearBlasterLevel}  ·  Éco-Bombe [B] Lv.{s.GearBombLevel}  ·  Boost [G] Lv.{s.GearBoostLevel}";
        }

        private void RefreshRewardsText()
        {
            if (_controller == null || _rewardsText == null) return;
            var s = _controller.WeeklyState;
            _rewardsText.text =
                $"Récompenses disponibles : {s.IndividualPoints} pts Citoyen  ·  {s.VirtualWalletTnd:F1} TND\n\n" +
                "Échangez vos points chez nos partenaires tunisiens ou gardez-les pour préparer le prochain Boss hebdomadaire :";
        }

        private void BuildMissionPanel(Transform root)
        {
            _missionPanel = Dev2UiBuilder.CreatePanel(root, "DailyMissionModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(800, 468), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_missionPanel.transform, "MISSIONS QUOTIDIENNES (RÉALITÉ <-> JEU)", Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaCreamText, 44f, 20);
            _missionText = Dev2UiBuilder.CreateText(_missionPanel.transform, 17, TextAnchor.UpperLeft, new Vector2(0, 0.28f), new Vector2(1, 0.86f), new Vector2(26, 0), new Vector2(-26, -4), Dev2UiBuilder.MedinaCreamText, "", true);

            Dev2UiBuilder.CreateButton(_missionPanel.transform, "1. Arriver sur Zone", new Vector2(0.16f, 0.20f), new Vector2(0.16f, 0.20f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(185, 46), Dev2UiBuilder.MedinaBlueAccent, () => { _controller?.AdvanceMissionArriveAtSpot(); RefreshMissionText(); }, 15);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "2. Scanner + GPS", new Vector2(0.42f, 0.20f), new Vector2(0.42f, 0.20f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(185, 46), new Color(0.86f, 0.50f, 0.12f), () =>
            {
                _missionPanel.SetActive(false);
                if (_scanner == null) _scanner = FindAnyObjectByType<ScannerAndSortingUI>();
                _scanner?.OpenScanner();
            }, 15);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "3. Valider Dépôt", new Vector2(0.66f, 0.20f), new Vector2(0.66f, 0.20f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(175, 46), Dev2UiBuilder.MedinaEcoGreen, () => { _controller?.CompleteDailyMissionDeposit(); RefreshMissionText(); }, 15);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Défi Zone (3s)", new Vector2(0.88f, 0.20f), new Vector2(0.88f, 0.20f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(150, 46), Dev2UiBuilder.MedinaGoldAccent, () =>
            {
                _missionPanel.SetActive(false);
                if (_scanner == null) _scanner = FindAnyObjectByType<ScannerAndSortingUI>();
                _scanner?.OpenLitterChallenge();
            }, 14);

            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Jour Suivant (Actif)", new Vector2(0.24f, 0.04f), new Vector2(0.24f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(220, 42), new Color(0.18f, 0.56f, 0.44f), () => { _controller?.SimulateNextDay(false); RefreshMissionText(); }, 15);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Simuler Jour Manqué", new Vector2(0.56f, 0.04f), new Vector2(0.56f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(220, 42), Dev2UiBuilder.MedinaTerracotta, () => { _controller?.SimulateNextDay(true); RefreshMissionText(); }, 15);
            Dev2UiBuilder.CreateButton(_missionPanel.transform, "Fermer", new Vector2(0.86f, 0.04f), new Vector2(0.86f, 0.04f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(140, 42), new Color(0.28f, 0.36f, 0.44f), () => _missionPanel.SetActive(false), 15);
        }

        private void BuildShopPanel(Transform root)
        {
            _shopPanel = Dev2UiBuilder.CreatePanel(root, "BossGearShopModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(800, 460), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_shopPanel.transform, "BOUTIQUE DES HÉROS — ARSENAL ANTI-POLLUTION", new Color(0.74f, 0.46f, 0.14f), Dev2UiBuilder.MedinaCreamText, 44f, 20);
            _shopText = Dev2UiBuilder.CreateText(_shopPanel.transform, 17, TextAnchor.UpperLeft, new Vector2(0, 0.46f), new Vector2(1, 0.85f), new Vector2(26, 0), new Vector2(-26, -6), Dev2UiBuilder.MedinaCreamText, "", true);

            // Top row: Sword, Shield, Blaster
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Épée Éco (20 TND)\nAttaque de base", new Vector2(0.20f, 0.34f), new Vector2(0.20f, 0.34f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), Dev2UiBuilder.MedinaTerracotta, () => { _controller?.BuyBossGear("sword", 20); RefreshShopText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Bouclier Recyclage (20 TND)\nDéfense & +20 PV", new Vector2(0.50f, 0.34f), new Vector2(0.50f, 0.34f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), Dev2UiBuilder.MedinaBlueAccent, () => { _controller?.BuyBossGear("shield", 20); RefreshShopText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Canon à Eau [V] (25 TND)\nAttaque à distance", new Vector2(0.80f, 0.34f), new Vector2(0.80f, 0.34f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), new Color(0.10f, 0.62f, 0.78f), () => { _controller?.BuyBossGear("blaster", 25); RefreshShopText(); }, 14, false);

            // Bottom row: Eco Bomb, Energy Boost, Collector Tool
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Éco-Bombe [B] (30 TND)\nAttaque de zone", new Vector2(0.20f, 0.17f), new Vector2(0.20f, 0.17f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), Dev2UiBuilder.MedinaEcoGreen, () => { _controller?.BuyBossGear("bomb", 30); RefreshShopText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Boost Énergie [G] (20 TND)\nPuissance & Vitesse +50%", new Vector2(0.50f, 0.17f), new Vector2(0.50f, 0.17f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), new Color(0.86f, 0.60f, 0.14f), () => { _controller?.BuyBossGear("boost", 20); RefreshShopText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Outil Collecteur (15 TND)\nCollecte & Dégâts", new Vector2(0.80f, 0.17f), new Vector2(0.80f, 0.17f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 62), new Color(0.22f, 0.54f, 0.42f), () => { _controller?.BuyBossGear("tool", 15); RefreshShopText(); }, 14, false);

            Dev2UiBuilder.CreateButton(_shopPanel.transform, "Fermer", new Vector2(0.5f, 0.03f), new Vector2(0.5f, 0.03f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(180, 42), new Color(0.28f, 0.36f, 0.44f), () => _shopPanel.SetActive(false), 16);
        }

        private void BuildRewardsPanel(Transform root)
        {
            _rewardsPanel = Dev2UiBuilder.CreatePanel(root, "PartnerRewardsModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(780, 440), Dev2UiBuilder.MedinaNavyCard);
            Dev2UiBuilder.CreateHeaderRibbon(_rewardsPanel.transform, "RÉCOMPENSES RÉELLES & PARTENAIRES RELOOP TN", Dev2UiBuilder.MedinaEcoGreen, Dev2UiBuilder.MedinaCreamText, 44f, 20);
            _rewardsText = Dev2UiBuilder.CreateText(_rewardsPanel.transform, 18, TextAnchor.UpperLeft, new Vector2(0, 0.44f), new Vector2(1, 0.85f), new Vector2(26, 0), new Vector2(-26, -6), Dev2UiBuilder.MedinaCreamText, "", true);

            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "5 Go Internet Mobile\n(150 pts · Télécom TN)", new Vector2(0.20f, 0.28f), new Vector2(0.20f, 0.28f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 68), Dev2UiBuilder.MedinaBlueAccent, () => { _controller?.RedeemPartnerReward(150, "5 Go Internet Mobile"); RefreshRewardsText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Bon Recyclage -20%\n(100 pts · Centre Eco)", new Vector2(0.50f, 0.28f), new Vector2(0.50f, 0.28f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 68), Dev2UiBuilder.MedinaEcoGreen, () => { _controller?.RedeemPartnerReward(100, "Bon Recyclage -20%"); RefreshRewardsText(); }, 14, false);
            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Bon Café Médina\n(80 pts · Commerçant Local)", new Vector2(0.80f, 0.28f), new Vector2(0.80f, 0.28f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(226, 68), new Color(0.82f, 0.52f, 0.16f), () => { _controller?.RedeemPartnerReward(80, "Bon Café Médina"); RefreshRewardsText(); }, 14, false);

            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Conserver en Portefeuille", new Vector2(0.35f, 0.05f), new Vector2(0.35f, 0.05f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(260, 46), new Color(0.18f, 0.56f, 0.42f), () => { _controller?.RaiseStatus("Points conservés pour la semaine suivante !"); _rewardsPanel.SetActive(false); }, 15);
            Dev2UiBuilder.CreateButton(_rewardsPanel.transform, "Fermer", new Vector2(0.75f, 0.05f), new Vector2(0.75f, 0.05f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(180, 46), new Color(0.28f, 0.36f, 0.44f), () => _rewardsPanel.SetActive(false), 16);
        }
    }
}
