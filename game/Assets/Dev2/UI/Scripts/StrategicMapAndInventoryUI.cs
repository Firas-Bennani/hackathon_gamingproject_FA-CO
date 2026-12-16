using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Live top-right Minimap, Interactive Isometric 3D Strategic Map ([M]),
    /// Inventory & Gear panel ([I]), and District Progression dashboard.
    /// </summary>
    public class StrategicMapAndInventoryUI : MonoBehaviour
    {
        private class MapPin
        {
            public RectTransform Rect;
            public Image Bg;
            public Text Label;
            public Button Btn;
        }

        private ReLoopSquadSandboxController _controller;
        private Action _onOpenShop;
        private Action _onOpenRewards;
        private Action _onOpenMissions;

        // Live Minimap
        private GameObject _minimapRoot;
        private RectTransform _miniDotsContainer;
        private readonly List<Image> _miniDotsPool = new List<Image>();

        // Full Strategic Map (Ref Image 3)
        private GameObject _fullMapModal;
        private RawImage _mapFeedImage;
        private RectTransform _mapPinsContainer;
        private Camera _tacticalCam;
        private RenderTexture _tacticalRt;
        private Text _mapTopStats;
        private Text _mapDistrictProgressText;
        private Image _mapDistrictFill;
        private Text _mapRafiqText;
        private readonly List<MapPin> _mapPinsPool = new List<MapPin>();

        // Inventory & Progression Modals
        private GameObject _inventoryModal;
        private Text _inventoryBodyText;
        private GameObject _progressionModal;
        private Text _progressionBodyText;
        private Image _progressionFill;

        public bool IsFullMapOpen => _fullMapModal != null && _fullMapModal.activeSelf;

        public void Build(
            Transform hudLayerRoot,
            Transform modalRoot,
            ReLoopSquadSandboxController controller,
            Action onOpenShop,
            Action onOpenRewards,
            Action onOpenMissions)
        {
            _controller = controller;
            _onOpenShop = onOpenShop;
            _onOpenRewards = onOpenRewards;
            _onOpenMissions = onOpenMissions;

            BuildMinimap(hudLayerRoot);
            BuildFullStrategicMap(modalRoot);
            BuildInventoryModal(modalRoot);
            BuildProgressionModal(modalRoot);

            _fullMapModal.SetActive(false);
            _inventoryModal.SetActive(false);
            _progressionModal.SetActive(false);
        }

        public void ToggleFullMap()
        {
            if (_fullMapModal == null) return;
            bool next = !_fullMapModal.activeSelf;
            _fullMapModal.SetActive(next);
            if (_tacticalCam != null) _tacticalCam.enabled = next;
            if (next)
            {
                _inventoryModal?.SetActive(false);
                _progressionModal?.SetActive(false);
                RefreshFullMap();
            }
        }

        public void OpenInventory()
        {
            _fullMapModal?.SetActive(false);
            if (_tacticalCam != null) _tacticalCam.enabled = false;
            _progressionModal?.SetActive(false);
            _inventoryModal?.SetActive(true);
            RefreshInventory();
        }

        public void OpenProgression()
        {
            _fullMapModal?.SetActive(false);
            if (_tacticalCam != null) _tacticalCam.enabled = false;
            _inventoryModal?.SetActive(false);
            _progressionModal?.SetActive(true);
            RefreshProgression();
        }

        private void BuildMinimap(Transform root)
        {
            // Top-right radar minimap (Ref Image 5)
            _minimapRoot = Dev2UiBuilder.CreatePanel(
                root,
                "LiveMinimapPanel",
                new Vector2(1, 1), new Vector2(1, 1),
                new Vector2(1, 1),
                new Vector2(-16, -66),
                new Vector2(138, 138),
                new Color(0.05f, 0.09f, 0.14f, 0.90f));

            var radarArea = Dev2UiBuilder.CreatePanel(
                _minimapRoot.transform,
                "RadarArea",
                new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f),
                new Vector2(0.5f, 0.5f),
                new Vector2(0, 6),
                new Vector2(120, 102),
                new Color(0.10f, 0.16f, 0.22f, 0.95f), false);
            _miniDotsContainer = radarArea.GetComponent<RectTransform>();

            // Street spine hint inside minimap
            Dev2UiBuilder.CreatePanel(_miniDotsContainer, "StreetSpine", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(28, 92), new Color(0.28f, 0.26f, 0.22f, 0.7f), false, false);

            var openMapBtn = Dev2UiBuilder.CreateButton(
                _minimapRoot.transform,
                "Carte [M]",
                new Vector2(0.5f, 0), new Vector2(0.5f, 0),
                new Vector2(0.5f, 0),
                new Vector2(0, 4),
                new Vector2(124, 24),
                new Color(0.14f, 0.56f, 0.42f),
                ToggleFullMap, 12);
            openMapBtn.GetComponentInChildren<Text>().fontStyle = FontStyle.Bold;
        }

        private void BuildFullStrategicMap(Transform root)
        {
            // Dedicated 3D Isometric Aerial Camera rendering live Medina to RenderTexture
            var camGo = new GameObject("Dev2_TacticalMapCamera");
            camGo.transform.SetParent(transform, false);
            camGo.transform.position = new Vector3(4f, 82f, -28f);
            camGo.transform.LookAt(new Vector3(4f, 0f, 20f));
            _tacticalCam = camGo.AddComponent<Camera>();
            _tacticalCam.fieldOfView = 56f;
            _tacticalCam.clearFlags = CameraClearFlags.Skybox;
            _tacticalRt = new RenderTexture(1024, 640, 16);
            _tacticalCam.targetTexture = _tacticalRt;
            _tacticalCam.enabled = false;

            _fullMapModal = Dev2UiBuilder.CreatePanel(
                root,
                "FullStrategicMapModal",
                Vector2.zero, Vector2.one,
                new Vector2(0.5f, 0.5f),
                Vector2.zero, Vector2.zero,
                new Color(0.03f, 0.06f, 0.09f, 0.98f), false, false);
            var mrt = _fullMapModal.GetComponent<RectTransform>();
            mrt.offsetMin = Vector2.zero; mrt.offsetMax = Vector2.zero;

            // Live 3D Isometric City Feed filling screen
            var feedGo = new GameObject("Live3DMapFeed");
            feedGo.transform.SetParent(_fullMapModal.transform, false);
            _mapFeedImage = feedGo.AddComponent<RawImage>();
            _mapFeedImage.texture = _tacticalRt;
            var frt = _mapFeedImage.rectTransform;
            frt.anchorMin = Vector2.zero; frt.anchorMax = Vector2.one;
            frt.offsetMin = Vector2.zero; frt.offsetMax = Vector2.zero;

            // Container for interactive projected world pins
            var pinsGo = new GameObject("MapPinsContainer");
            pinsGo.transform.SetParent(_fullMapModal.transform, false);
            _mapPinsContainer = pinsGo.AddComponent<RectTransform>();
            _mapPinsContainer.anchorMin = Vector2.zero; _mapPinsContainer.anchorMax = Vector2.one;
            _mapPinsContainer.offsetMin = Vector2.zero; _mapPinsContainer.offsetMax = Vector2.zero;

            // Top Resource & Player Strip (Ref Image 3)
            var topStrip = Dev2UiBuilder.CreatePanel(_fullMapModal.transform, "MapTopStrip", new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), Vector2.zero, new Vector2(0, 62), new Color(0.04f, 0.08f, 0.12f, 0.88f));
            var trt = topStrip.GetComponent<RectTransform>();
            trt.offsetMin = new Vector2(12, -70); trt.offsetMax = new Vector2(-12, -8);

            _mapTopStats = Dev2UiBuilder.CreateText(topStrip.transform, 17, TextAnchor.MiddleLeft, new Vector2(0, 0), new Vector2(0.76f, 1), new Vector2(16, 4), new Vector2(-8, -4), Color.white);
            _mapTopStats.fontStyle = FontStyle.Bold;

            Dev2UiBuilder.CreateButton(topStrip.transform, "Fermer [M]", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-12, 0), new Vector2(138, 42), new Color(0.66f, 0.24f, 0.24f), ToggleFullMap, 16);

            // Left Quick Navigation Buttons (Ref Image 3: Classement, Récompenses, Partenaires, Inventaire)
            Dev2UiBuilder.CreateButton(_fullMapModal.transform, "★\nMissions", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -92), new Vector2(124, 62), new Color(0.07f, 0.13f, 0.18f, 0.92f), () => { ToggleFullMap(); _onOpenMissions?.Invoke(); }, 15, false);
            Dev2UiBuilder.CreateButton(_fullMapModal.transform, "♦\nRécompenses", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -164), new Vector2(124, 62), new Color(0.07f, 0.13f, 0.18f, 0.92f), () => { ToggleFullMap(); _onOpenRewards?.Invoke(); }, 15, false);
            Dev2UiBuilder.CreateButton(_fullMapModal.transform, "◈\nBoutique", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -236), new Vector2(124, 62), new Color(0.07f, 0.13f, 0.18f, 0.92f), () => { ToggleFullMap(); _onOpenShop?.Invoke(); }, 15, false);
            Dev2UiBuilder.CreateButton(_fullMapModal.transform, "[+]\nInventaire", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(20, -308), new Vector2(124, 62), new Color(0.07f, 0.13f, 0.18f, 0.92f), OpenInventory, 15, false);

            // Right Neighborhood Objective Card (Ref Image 3: Objectif du Quartier 0% -> 100%)
            var objCard = Dev2UiBuilder.CreatePanel(_fullMapModal.transform, "NeighborhoodGoalCard", new Vector2(1, 1), new Vector2(1, 1), new Vector2(1, 1), new Vector2(-20, -92), new Vector2(300, 215), new Color(0.05f, 0.10f, 0.15f, 0.92f));
            Dev2UiBuilder.CreateText(objCard.transform, 18, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(1, 1), new Vector2(14, -36), new Vector2(-14, -10), new Color(0.45f, 0.98f, 0.62f), "♻ Objectif du Quartier").fontStyle = FontStyle.Bold;
            _mapDistrictFill = Dev2UiBuilder.CreateProgressBar(objCard.transform, "DistrictBar", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -44), new Vector2(268, 16), new Color(0.12f, 0.18f, 0.22f), new Color(0.20f, 0.85f, 0.36f));
            _mapDistrictProgressText = Dev2UiBuilder.CreateText(objCard.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(1, 1), new Vector2(14, 12), new Vector2(-14, -68), Color.white);

            // Bottom-Left Rafiq Coach Card (Ref Image 3)
            var rafiqCard = Dev2UiBuilder.CreatePanel(_fullMapModal.transform, "RafiqCard", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(20, 20), new Vector2(360, 74), new Color(0.05f, 0.10f, 0.16f, 0.92f));
            _mapRafiqText = Dev2UiBuilder.CreateText(rafiqCard.transform, 15, TextAnchor.MiddleLeft, Vector2.zero, Vector2.one, new Vector2(16, 6), new Vector2(-14, -6), new Color(0.88f, 0.98f, 1f), "[Rafiq] On compte sur toi, citoyen !");
            _mapRafiqText.fontStyle = FontStyle.Bold;

            // Bottom-Right Vibrant Green "Jouer ▶" Pill Button (Ref Image 3)
            Dev2UiBuilder.CreateButton(_fullMapModal.transform, "Jouer   ▶", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-24, 22), new Vector2(240, 62), new Color(0.18f, 0.78f, 0.22f, 0.98f), ToggleFullMap, 25);
        }

        private void BuildInventoryModal(Transform root)
        {
            _inventoryModal = Dev2UiBuilder.CreatePanel(root, "InventoryModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(740, 440), new Color(0.05f, 0.08f, 0.12f, 0.97f));
            Dev2UiBuilder.CreateText(_inventoryModal.transform, 25, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(1f, 0.86f, 0.35f), "INVENTAIRE & ÉQUIPEMENTS RELOOP TN").fontStyle = FontStyle.Bold;
            _inventoryBodyText = Dev2UiBuilder.CreateText(_inventoryModal.transform, 18, TextAnchor.UpperLeft, new Vector2(0, 0.18f), new Vector2(1, 0.85f), new Vector2(26, 0), new Vector2(-26, -6), Color.white);

            Dev2UiBuilder.CreateButton(_inventoryModal.transform, "Acheter Équipements (Boutique)", new Vector2(0.32f, 0.05f), new Vector2(0.32f, 0.05f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(300, 48), new Color(0.72f, 0.46f, 0.14f), () =>
            {
                _inventoryModal.SetActive(false);
                _onOpenShop?.Invoke();
            }, 16);
            Dev2UiBuilder.CreateButton(_inventoryModal.transform, "Fermer", new Vector2(0.76f, 0.05f), new Vector2(0.76f, 0.05f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(180, 48), new Color(0.32f, 0.36f, 0.44f), () => _inventoryModal.SetActive(false), 17);
        }

        private void BuildProgressionModal(Transform root)
        {
            _progressionModal = Dev2UiBuilder.CreatePanel(root, "ProgressionStatsModal", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(720, 420), new Color(0.05f, 0.10f, 0.13f, 0.97f));
            Dev2UiBuilder.CreateText(_progressionModal.transform, 25, TextAnchor.UpperCenter, new Vector2(0, 1), new Vector2(1, 1), new Vector2(16, -54), new Vector2(-16, -14), new Color(0.42f, 0.96f, 0.60f), "PROGRESSION DU QUARTIER & STATISTIQUES").fontStyle = FontStyle.Bold;
            _progressionFill = Dev2UiBuilder.CreateProgressBar(_progressionModal.transform, "ProgBar", new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0.5f, 1), new Vector2(0, -68), new Vector2(640, 22), new Color(0.14f, 0.20f, 0.24f), new Color(0.20f, 0.86f, 0.40f));
            _progressionBodyText = Dev2UiBuilder.CreateText(_progressionModal.transform, 18, TextAnchor.UpperLeft, new Vector2(0, 0.18f), new Vector2(1, 0.76f), new Vector2(28, 0), new Vector2(-28, -4), Color.white);
            Dev2UiBuilder.CreateButton(_progressionModal.transform, "Fermer", new Vector2(0.5f, 0.05f), new Vector2(0.5f, 0.05f), new Vector2(0.5f, 0), Vector2.zero, new Vector2(200, 48), new Color(0.32f, 0.36f, 0.44f), () => _progressionModal.SetActive(false), 17);
        }

        private void RefreshInventory()
        {
            if (_controller == null || _inventoryBodyText == null) return;
            var s = _controller.WeeklyState;
            string gearSword = s.GearSwordLevel > 0 ? $"Épée Éco Lv.{s.GearSwordLevel} (+{s.GearSwordLevel * 12} Dégâts)" : "Épée Éco Lv.0 (Non achetée)";
            string gearTool = s.GearToolLevel > 0 ? $"Outil Collecteur Pro Lv.{s.GearToolLevel} (+{s.GearToolLevel * 8} Dégâts)" : "Outil Collecteur Standard Lv.0";
            string gearArmor = s.GearArmorLevel > 0 ? $"Gilet & Armure Protection Lv.{s.GearArmorLevel} (+{s.GearArmorLevel * 25} PV)" : "Gilet Haute Visibilité Standard";

            _inventoryBodyText.text =
                $"ARSENAL & ÉQUIPEMENTS DE BATAILLE :\n" +
                $"  • Épée Éco Lv.{s.GearSwordLevel}  ·  Bouclier Recyclage Lv.{s.GearShieldLevel}  ·  Armure Lv.{s.GearArmorLevel}\n" +
                $"  • Canon à Eau [V] Lv.{s.GearBlasterLevel}  ·  Éco-Bombe [B] Lv.{s.GearBombLevel}  ·  Boost [G] Lv.{s.GearBoostLevel}\n" +
                $"  • Outil Collecteur Lv.{s.GearToolLevel}  ·  Équipe Barbecha Lv.{_controller.WorkerEquipmentLevel}\n\n" +
                $"OUTILS DE MISSION RÉALITÉ <-> JEU :\n" +
                $"  • Scanner IA AR (5 catégories)  ·  Preuve GPS ({(_controller.LatestProof.IsValidated ? "Validée ✓" : "En attente")})\n" +
                $"  • Badge QR Barbecha & Rafraîchissement Canicule\n\n" +
                $"RESSOURCES : {_controller.TndBalance:F1} TND  ·  {_controller.TotalKgCollected:F1} kg  ·  {_controller.EcoLeaves} Éco-Feuilles";
        }

        private void RefreshProgression()
        {
            if (_controller == null || _progressionBodyText == null) return;
            var s = _controller.WeeklyState;
            if (_progressionFill != null) _progressionFill.fillAmount = Mathf.Clamp01(s.CollectiveNeighborhoodScore / 100f);

            _progressionBodyText.text =
                $"Restauration du Quartier Médina : {s.CollectiveNeighborhoodScore:F0}% (Objectif 100%)\n\n" +
                $"Contribution Individuelle : {_controller.CitizenPoints} points ({_controller.CitizenTitle} — Niv.{_controller.PlayerLevel})\n" +
                $"Missions Quotidiennes Accomplies : {_controller.MissionsCompletedCount}\n" +
                $"Déchets Collectés & Triés : {_controller.TotalKgCollected:F1} kg\n" +
                $"Pollueurs Éliminés : {_controller.RegularPollueursDefeated}/{_controller.RegularPollueursTotal}\n\n" +
                $"Cycle Hebdomadaire : Jour {s.CurrentDay}/7  •  Jours Manqués : {s.MissedDays}\n" +
                $"Événement Boss Hebdomadaire : {(_controller.BossAppeared ? "BOSS ACTIF SUR LA PLACE NORD !" : $"Apparaît après {_controller.RegularPollueursTotal - _controller.RegularPollueursDefeated} Pollueur(s) (Puissance x{s.BossPowerMultiplier:F2})")}";
        }

        private void Update()
        {
            if (_controller == null) return;
            UpdateMinimapDots();
            if (IsFullMapOpen) RefreshFullMap();
        }

        private void UpdateMinimapDots()
        {
            if (_miniDotsContainer == null) return;
            int idx = 0;

            // Player dot (bright cyan)
            SetMiniDot(ref idx, _controller.transform.position, new Color(0.20f, 0.92f, 1f), 10f);

            // Recycling Center (bright emerald green)
            if (_controller.PrimaryCenter != null)
                SetMiniDot(ref idx, _controller.PrimaryCenter.transform.position, new Color(0.16f, 1f, 0.42f), 11f);

            // Waste pickups (yellow)
            foreach (var w in FindObjectsByType<WastePickupItem>())
            {
                if (w.IsAvailable) SetMiniDot(ref idx, w.transform.position, new Color(1f, 0.85f, 0.22f), 6f);
            }

            // Active Pollueurs & Boss (red / crimson)
            foreach (var e in FindObjectsByType<PollueurEnemy>())
            {
                if (!e.IsDefeated)
                    SetMiniDot(ref idx, e.transform.position, e.IsBoss ? new Color(1f, 0.16f, 0.45f) : new Color(1f, 0.28f, 0.22f), e.IsBoss ? 13f : 8f);
            }

            for (int i = idx; i < _miniDotsPool.Count; i++)
                _miniDotsPool[i].gameObject.SetActive(false);
        }

        private void SetMiniDot(ref int index, Vector3 worldPos, Color col, float size)
        {
            while (_miniDotsPool.Count <= index)
            {
                var go = new GameObject("Dot");
                go.transform.SetParent(_miniDotsContainer, false);
                var img = go.AddComponent<Image>();
                img.sprite = Dev2UiBuilder.CircleSprite;
                _miniDotsPool.Add(img);
            }
            var dot = _miniDotsPool[index++];
            dot.gameObject.SetActive(true);
            dot.color = col;

            // Map full Tunis Medina world X (-38..54) and Z (-48..84) onto Minimap rect
            float nx = Mathf.InverseLerp(-38f, 54f, worldPos.x);
            float ny = Mathf.InverseLerp(-48f, 84f, worldPos.z);
            var rt = dot.rectTransform;
            rt.anchorMin = new Vector2(nx, ny);
            rt.anchorMax = new Vector2(nx, ny);
            rt.anchoredPosition = Vector2.zero;
            rt.sizeDelta = new Vector2(size, size);
        }

        private void RefreshFullMap()
        {
            if (_controller == null || _tacticalCam == null) return;
            var s = _controller.WeeklyState;

            if (_mapTopStats != null)
            {
                _mapTopStats.text =
                    $"★ ReLooper • Niv.{_controller.PlayerLevel} ({_controller.CitizenTitle})   |   " +
                    $"{_controller.TndBalance:F1} TND   |   ♻ {_controller.EcoLeaves} Éco   |   " +
                    $"PV {Mathf.CeilToInt(_controller.PlayerCurrentHp)}/{Mathf.CeilToInt(_controller.PlayerMaxHp)}   |   Jour {s.CurrentDay}/7";
            }

            if (_mapDistrictFill != null) _mapDistrictFill.fillAmount = Mathf.Clamp01(s.CollectiveNeighborhoodScore / 100f);
            if (_mapDistrictProgressText != null)
            {
                _mapDistrictProgressText.text =
                    $"Restauration : {s.CollectiveNeighborhoodScore:F0}% / 100%\n" +
                    $"Individuel : {_controller.CitizenPoints} pts\n" +
                    $"Missions accomplies : {_controller.MissionsCompletedCount}\n" +
                    $"Pollueurs : {_controller.RegularPollueursDefeated}/{_controller.RegularPollueursTotal}\n" +
                    $"Boss Hebdo : {(_controller.BossAppeared ? "ACTIF !" : $"x{s.BossPowerMultiplier:F2}")}";
            }

            if (_mapRafiqText != null)
            {
                _mapRafiqText.text = _controller.BossAppeared
                    ? "[Rafiq] Le Boss est sur la place Nord ! Cliquez sur lui ou Rassemblez l'équipe !"
                    : "[Rafiq] On compte sur toi, citoyen ! Nettoie la Médina et cible les Pollueurs.";
            }

            // Update interactive projected pins over the live 3D camera render
            int pinIdx = 0;

            PlaceMapPin(ref pinIdx, _controller.transform.position + Vector3.up * 2.2f, "♦ Vous (Mission)", new Color(0.14f, 0.78f, 0.34f), 146, 34, null);

            if (_controller.PrimaryCenter != null)
            {
                PlaceMapPin(ref pinIdx, _controller.PrimaryCenter.transform.position + Vector3.up * 3.8f, $"♻ Centre Lv.{_controller.PrimaryCenter.Level}", new Color(0.10f, 0.62f, 0.44f), 132, 34, () =>
                {
                    if (_controller.TryUpgradeCenter())
                        _controller.RaiseStatus($"Centre amélioré au niveau {_controller.PrimaryCenter.Level} !");
                    else
                        _controller.RaiseStatus("Centre sélectionné — approchez pour déposer ou améliorer.");
                });
            }

            foreach (var e in FindObjectsByType<PollueurEnemy>(FindObjectsInactive.Include))
            {
                if (e.IsDefeated) continue;
                if (e.IsBoss)
                {
                    string lbl = _controller.BossAppeared
                        ? $"⚔ BOSS ({Mathf.CeilToInt(e.CurrentHp)} HP)"
                        : $"[!] Boss Hebdo (x{s.BossPowerMultiplier:F1})";
                    Color col = _controller.BossAppeared ? new Color(0.86f, 0.14f, 0.24f) : new Color(0.24f, 0.26f, 0.32f, 0.92f);
                    var capturedBoss = e;
                    PlaceMapPin(ref pinIdx, e.transform.position + Vector3.up * 3.4f, lbl, col, 174, 38, () =>
                    {
                        if (_controller.BossAppeared)
                        {
                            _controller.SelectEnemy(capturedBoss);
                            ToggleFullMap();
                        }
                        else
                        {
                            _controller.RaiseStatus("Éliminez les 5 petits Pollueurs pour débloquer le Boss !");
                        }
                    });
                }
                else
                {
                    var capturedEnemy = e;
                    PlaceMapPin(ref pinIdx, e.transform.position + Vector3.up * 2.0f, $"! {e.DisplayName} ({e.MaterialType})", GetCategoryColor(e.MaterialType), 156, 30, () =>
                    {
                        _controller.SelectEnemy(capturedEnemy);
                        ToggleFullMap();
                    });
                }
            }

            // Waste summary pins (up to 5 nearest/active markers)
            int shownWaste = 0;
            foreach (var w in FindObjectsByType<WastePickupItem>())
            {
                if (!w.IsAvailable) continue;
                if (shownWaste >= 5) break;
                shownWaste++;
                PlaceMapPin(ref pinIdx, w.transform.position + Vector3.up * 0.9f, $"! {w.Category}", new Color(0.82f, 0.62f, 0.10f), 82, 26, null);
            }

            for (int i = pinIdx; i < _mapPinsPool.Count; i++)
                _mapPinsPool[i].Rect.gameObject.SetActive(false);
        }

        private void PlaceMapPin(ref int index, Vector3 worldPos, string text, Color bgCol, float width, float height, Action onClick)
        {
            Vector3 vp = _tacticalCam.WorldToViewportPoint(worldPos);
            if (vp.z <= 0f || vp.x < 0.04f || vp.x > 0.96f || vp.y < 0.05f || vp.y > 0.95f) return;

            while (_mapPinsPool.Count <= index)
            {
                var btn = Dev2UiBuilder.CreateButton(_mapPinsContainer, "", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(120, 32), Color.white, null, 13);
                var pin = new MapPin
                {
                    Rect = btn.GetComponent<RectTransform>(),
                    Bg = btn.GetComponent<Image>(),
                    Label = btn.GetComponentInChildren<Text>(),
                    Btn = btn
                };
                _mapPinsPool.Add(pin);
            }

            var p = _mapPinsPool[index++];
            p.Rect.gameObject.SetActive(true);
            p.Rect.anchorMin = new Vector2(vp.x, vp.y);
            p.Rect.anchorMax = new Vector2(vp.x, vp.y);
            p.Rect.anchoredPosition = Vector2.zero;
            p.Rect.sizeDelta = new Vector2(width, height);
            p.Bg.color = bgCol;
            p.Label.text = text;
            p.Btn.onClick.RemoveAllListeners();
            if (onClick != null) p.Btn.onClick.AddListener(() => onClick());
        }

        private static Color GetCategoryColor(WasteType type)
        {
            switch (type)
            {
                case WasteType.PET: return new Color(0.14f, 0.52f, 0.84f);
                case WasteType.Aluminium: return new Color(0.84f, 0.50f, 0.12f);
                case WasteType.Glass: return new Color(0.16f, 0.64f, 0.36f);
                case WasteType.Cardboard: return new Color(0.58f, 0.38f, 0.18f);
                default: return new Color(0.46f, 0.56f, 0.16f);
            }
        }
    }
}
