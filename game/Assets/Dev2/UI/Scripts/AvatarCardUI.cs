using System;
using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Tactical Avatar & Squad Card (inspired by modern strategy unit cards):
    /// - Open/close anytime from HUD or Menu ([P])
    /// - Automatically appears with victory telemetry when any Pollueur or the Boss is defeated
    /// </summary>
    public class AvatarCardUI : MonoBehaviour
    {
        private GameObject _cardRoot;
        private GameObject _killBanner;
        private Text _killBannerText;
        private Text _portraitInitialText;
        private Image _portraitBg;
        private Text _nameRankText;
        private Text _starsText;
        private Text _statsLeftText;
        private Text _statsRightText;
        private Text _xpLabel;
        private Image _xpFill;
        private Text _hpLabel;
        private Image _hpFill;
        private Text _pinBtnText;

        private ReLoopSquadSandboxController _controller;
        private Action _onOpenInventory;
        private bool _pinnedOpen;
        private float _autoHideTimer;
        private string _lastKillBanner = "";

        public bool IsOpen => _cardRoot != null && _cardRoot.activeSelf;

        public void Build(Transform root, ReLoopSquadSandboxController controller, Action onOpenInventory)
        {
            _controller = controller;
            _onOpenInventory = onOpenInventory;

            // Bottom-center-right modern dark glass tactical card
            _cardRoot = Dev2UiBuilder.CreatePanel(
                root,
                "TacticalAvatarCard",
                new Vector2(0.5f, 0), new Vector2(0.5f, 0),
                new Vector2(0.5f, 0),
                new Vector2(0, 86),
                new Vector2(560, 224),
                new Color(0.05f, 0.08f, 0.12f, 0.96f));

            // Kill / Mode header strip
            _killBanner = Dev2UiBuilder.CreatePanel(
                _cardRoot.transform,
                "KillBanner",
                new Vector2(0, 1), new Vector2(1, 1),
                new Vector2(0.5f, 1),
                Vector2.zero,
                new Vector2(0, 34),
                new Color(0.14f, 0.44f, 0.28f, 0.98f));
            var krt = _killBanner.GetComponent<RectTransform>();
            krt.offsetMin = new Vector2(6, -38);
            krt.offsetMax = new Vector2(-6, -4);

            _killBannerText = Dev2UiBuilder.CreateText(_killBanner.transform, 15, TextAnchor.MiddleLeft, new Vector2(0, 0), new Vector2(0.76f, 1), new Vector2(12, 0), new Vector2(-4, 0), new Color(0.95f, 1f, 0.85f), "FICHE TACTIQUE — EMPLOYÉ RAMASSEUR");
            _killBannerText.fontStyle = FontStyle.Bold;

            var pinBtn = Dev2UiBuilder.CreateButton(_killBanner.transform, "Épingler", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-46, 0), new Vector2(82, 26), new Color(0.16f, 0.48f, 0.72f), () =>
            {
                _pinnedOpen = !_pinnedOpen;
                _autoHideTimer = 0f;
                RefreshPinText();
            }, 12);
            _pinBtnText = pinBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_killBanner.transform, "×", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-6, 0), new Vector2(34, 26), new Color(0.68f, 0.22f, 0.22f), HideCard, 16);

            // Left Portrait Frame (matching tactical unit portrait style)
            var portraitFrame = Dev2UiBuilder.CreatePanel(_cardRoot.transform, "PortraitFrame", new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(0, 0.5f), new Vector2(14, -4), new Vector2(114, 134), new Color(0.10f, 0.16f, 0.22f, 1f));
            _portraitBg = portraitFrame.GetComponent<Image>();
            _portraitInitialText = Dev2UiBuilder.CreateText(portraitFrame.transform, 34, TextAnchor.UpperCenter, new Vector2(0, 0.30f), new Vector2(1, 1), new Vector2(4, 0), new Vector2(-4, -12), Color.white, "♂\nEMP");
            _portraitInitialText.fontStyle = FontStyle.Bold;

            _starsText = Dev2UiBuilder.CreateText(portraitFrame.transform, 15, TextAnchor.LowerCenter, new Vector2(0, 0), new Vector2(1, 0.34f), new Vector2(4, 6), new Vector2(-4, 0), new Color(1f, 0.85f, 0.28f), "★☆☆☆");
            _starsText.fontStyle = FontStyle.Bold;

            // Player Name + Title + Level
            _nameRankText = Dev2UiBuilder.CreateText(_cardRoot.transform, 17, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(1, 1), new Vector2(140, -70), new Vector2(-14, -42), Color.white);
            _nameRankText.fontStyle = FontStyle.Bold;

            // HP Bar & XP Bar
            _hpFill = Dev2UiBuilder.CreateProgressBar(_cardRoot.transform, "CardHpBar", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(140, -76), new Vector2(194, 16), new Color(0.16f, 0.08f, 0.08f), new Color(0.22f, 0.86f, 0.44f));
            _hpLabel = Dev2UiBuilder.CreateText(_hpFill.transform.parent, 12, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Color.white, "PV 100/100");
            _hpLabel.fontStyle = FontStyle.Bold;

            _xpFill = Dev2UiBuilder.CreateProgressBar(_cardRoot.transform, "CardXpBar", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(346, -76), new Vector2(198, 16), new Color(0.12f, 0.14f, 0.22f), new Color(0.95f, 0.72f, 0.16f));
            _xpLabel = Dev2UiBuilder.CreateText(_xpFill.transform.parent, 12, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Color.white, "XP 0/100");
            _xpLabel.fontStyle = FontStyle.Bold;

            // Two Clean Tactical Columns (Combat & Gear)
            _statsLeftText = Dev2UiBuilder.CreateText(_cardRoot.transform, 14, TextAnchor.UpperLeft, new Vector2(0, 0), new Vector2(0.58f, 1), new Vector2(140, 46), new Vector2(-4, -98), new Color(0.86f, 0.95f, 1f));
            _statsRightText = Dev2UiBuilder.CreateText(_cardRoot.transform, 14, TextAnchor.UpperLeft, new Vector2(0.58f, 0), new Vector2(1, 1), new Vector2(6, 46), new Vector2(-12, -98), new Color(0.96f, 0.92f, 0.76f));

            // Quick Bottom Actions inside Card
            Dev2UiBuilder.CreateButton(_cardRoot.transform, "Changer H/F", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(140, 10), new Vector2(130, 32), new Color(0.16f, 0.48f, 0.76f), () =>
            {
                if (_controller == null) return;
                var next = _controller.ActiveWorkerGender == WorkerGender.Male ? WorkerGender.Female : WorkerGender.Male;
                _controller.SetWorkerGender(next);
                RefreshCard();
            }, 13);

            Dev2UiBuilder.CreateButton(_cardRoot.transform, "Inventaire & Équip.", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(280, 10), new Vector2(154, 32), new Color(0.64f, 0.44f, 0.14f), () =>
            {
                _onOpenInventory?.Invoke();
            }, 13);

            Dev2UiBuilder.CreateButton(_cardRoot.transform, "Fermer", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-14, 10), new Vector2(102, 32), new Color(0.32f, 0.36f, 0.42f), HideCard, 13);

            if (_controller != null)
                _controller.OnEnemyKilledDetailed += HandleEnemyKilled;

            _cardRoot.SetActive(false);
        }

        private void OnDestroy()
        {
            if (_controller != null)
                _controller.OnEnemyKilledDetailed -= HandleEnemyKilled;
        }

        private void HandleEnemyKilled(PollueurEnemy enemy, float rewardTnd, int rewardXp)
        {
            string enemyName = enemy != null ? enemy.DisplayName : "Pollueur";
            string tag = enemy != null && enemy.IsBoss ? "★ BOSS VAINCU" : "★ MONSTRE VAINCU";
            _lastKillBanner = $"{tag} : {enemyName}  (+{rewardTnd:F0} TND · +{rewardXp} XP)";

            ShowCard(fromKillEvent: true);
        }

        public void ToggleFromMenu()
        {
            if (IsOpen && _pinnedOpen)
                HideCard();
            else
            {
                _pinnedOpen = true;
                _lastKillBanner = "FICHE TACTIQUE AVATAR — EMPLOYÉ RAMASSEUR";
                ShowCard(fromKillEvent: false);
            }
        }

        public void ShowCard(bool fromKillEvent)
        {
            if (_cardRoot == null) return;
            if (!fromKillEvent)
                _pinnedOpen = true;
            else if (!_pinnedOpen)
                _autoHideTimer = 7.0f;

            if (_killBanner != null)
            {
                var bg = _killBanner.GetComponent<Image>();
                bg.color = fromKillEvent
                    ? new Color(0.76f, 0.34f, 0.10f, 0.98f)
                    : new Color(0.12f, 0.44f, 0.30f, 0.98f);
            }

            _cardRoot.SetActive(true);
            RefreshPinText();
            RefreshCard();
        }

        public void HideCard()
        {
            _pinnedOpen = false;
            _autoHideTimer = 0f;
            _cardRoot?.SetActive(false);
        }

        private void RefreshPinText()
        {
            if (_pinBtnText != null)
                _pinBtnText.text = _pinnedOpen ? "Épinglé ✓" : "Épingler";
        }

        private void Update()
        {
            if (_cardRoot == null || !_cardRoot.activeSelf) return;

            RefreshCard();

            if (!_pinnedOpen && _autoHideTimer > 0f)
            {
                _autoHideTimer -= Time.unscaledDeltaTime;
                if (_autoHideTimer <= 0f)
                    _cardRoot.SetActive(false);
            }
        }

        public void RefreshCard()
        {
            if (_controller == null) return;
            var s = _controller.WeeklyState;

            bool isMale = _controller.ActiveWorkerGender == WorkerGender.Male;
            string genderLabel = isMale ? "Homme (Barbecha)" : "Femme (Barbecha)";
            if (_portraitInitialText != null) _portraitInitialText.text = isMale ? "♂\nEMP" : "♀\nEMP";
            if (_portraitBg != null) _portraitBg.color = isMale ? new Color(0.10f, 0.24f, 0.18f) : new Color(0.12f, 0.20f, 0.30f);

            int starCount = _controller.CitizenPoints >= 400 ? 4 : _controller.CitizenPoints >= 220 ? 3 : _controller.CitizenPoints >= 90 ? 2 : 1;
            if (_starsText != null)
                _starsText.text = new string('★', starCount) + new string('☆', 4 - starCount);

            if (_killBannerText != null && !string.IsNullOrEmpty(_lastKillBanner))
                _killBannerText.text = _lastKillBanner;

            if (_nameRankText != null)
                _nameRankText.text = $"ReLooper • Niv.{_controller.PlayerLevel} ({_controller.CitizenTitle}) — {genderLabel}";

            if (_hpFill != null) _hpFill.fillAmount = _controller.PlayerHpRatio;
            if (_hpLabel != null) _hpLabel.text = $"PV {Mathf.CeilToInt(_controller.PlayerCurrentHp)}/{Mathf.CeilToInt(_controller.PlayerMaxHp)}";

            if (_xpFill != null) _xpFill.fillAmount = (float)_controller.XpIntoLevel / _controller.XpPerLevel;
            if (_xpLabel != null) _xpLabel.text = $"XP {_controller.XpIntoLevel}/{_controller.XpPerLevel} ({_controller.CitizenPoints} pts)";

            if (_statsLeftText != null)
            {
                _statsLeftText.text =
                    $"Dégâts : {_controller.PlayerAttackDamage:F0}   |   Monstres : {_controller.MonstersDefeated}\n" +
                    $"Équipe : {_controller.TotalWorkers} Barbecha   |   Collecté : {_controller.TotalKgCollected:F1} kg\n" +
                    $"Médina : {_controller.RestorationPercent:F0}%   |   Miss. : {_controller.MissionsCompletedCount}";
            }

            if (_statsRightText != null)
            {
                _statsRightText.text =
                    $"Solde : {_controller.TndBalance:F1} TND\n" +
                    $"Épée Éco : Lv.{s.GearSwordLevel}  •  Outil : Lv.{s.GearToolLevel}\n" +
                    $"Armure : Lv.{s.GearArmorLevel}  •  Équip. Éq. : Lv.{_controller.WorkerEquipmentLevel}";
            }
        }
    }
}
