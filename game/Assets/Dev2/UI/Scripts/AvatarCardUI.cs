using System;
using UnityEngine;
using UnityEngine.UI;
using ReLoopTN.Shared;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// AAA RPG Hero Card matching reference styling:
    /// - Smoked dark charcoal panel with crisp gold hairline frame
    /// - Slim lime/cyan horizontal stat bars (STAT === VALUE)
    /// - Hollow gold circular emblem rings & square arsenal slots
    /// - Chamfered SELECT / EQUIP / CLOSE bottom plates
    /// </summary>
    public class AvatarCardUI : MonoBehaviour
    {
        private GameObject _cardRoot;
        private GameObject _killBanner;
        private Text _killBannerText;
        private Text _portraitCodeText;
        private Text _nameRankText;
        private Text _starsText;
        private Image[] _statBars;
        private Text[] _statVals;
        private Text _hpLabel;
        private Image _hpFill;
        private Text _xpLabel;
        private Image _xpFill;
        private Text _pinBtnText;

        private ReLoopSquadSandboxController _controller;
        private Action _onOpenInventory;
        private bool _pinnedOpen;
        private float _autoHideTimer;
        private string _lastKillBanner = "HERO CARD · RELOOP TN";

        public bool IsOpen => _cardRoot != null && _cardRoot.activeSelf;

        public void Build(Transform root, ReLoopSquadSandboxController controller, Action onOpenInventory)
        {
            _controller = controller;
            _onOpenInventory = onOpenInventory;

            _cardRoot = Dev2UiBuilder.CreatePanel(
                root,
                "TacticalAvatarCard",
                new Vector2(0.5f, 0), new Vector2(0.5f, 0),
                new Vector2(0.5f, 0),
                new Vector2(0, 88),
                new Vector2(620, 266),
                Dev2UiBuilder.MedinaNavyCard);

            // Header Ribbon
            _killBanner = Dev2UiBuilder.CreatePanel(
                _cardRoot.transform,
                "KillBanner",
                new Vector2(0, 1), new Vector2(1, 1),
                new Vector2(0.5f, 1),
                Vector2.zero,
                new Vector2(0, 36),
                new Color(0.08f, 0.12f, 0.18f, 0.96f));
            var krt = _killBanner.GetComponent<RectTransform>();
            krt.offsetMin = new Vector2(8, -42); krt.offsetMax = new Vector2(-8, -6);

            _killBannerText = Dev2UiBuilder.CreateText(_killBanner.transform, 14, TextAnchor.MiddleLeft, new Vector2(0, 0), new Vector2(0.75f, 1), new Vector2(12, 0), new Vector2(-4, 0), Dev2UiBuilder.MedinaGoldAccent, _lastKillBanner, true);
            _killBannerText.fontStyle = FontStyle.Bold;

            var pinBtn = Dev2UiBuilder.CreateButton(_killBanner.transform, "PIN", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-44, 0), new Vector2(76, 26), Dev2UiBuilder.MedinaBlueAccent, () =>
            {
                _pinnedOpen = !_pinnedOpen;
                _autoHideTimer = 0f;
                RefreshPinText();
            }, 12);
            _pinBtnText = pinBtn.GetComponentInChildren<Text>();

            Dev2UiBuilder.CreateButton(_killBanner.transform, "×", new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(1, 0.5f), new Vector2(-6, 0), new Vector2(32, 26), Dev2UiBuilder.MedinaTerracotta, HideCard, 15);

            // Left Portrait Medallion + Gear Row
            var portraitFrame = Dev2UiBuilder.CreatePanel(_cardRoot.transform, "PortraitFrame", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(14, -50), new Vector2(118, 160), new Color(0.06f, 0.08f, 0.11f, 0.90f));
            var med = Dev2UiBuilder.CreateMedallion(portraitFrame.transform, "H", Dev2UiBuilder.MedinaNavyCard, Dev2UiBuilder.GoldRimColor, new Vector2(0.5f, 0.66f), new Vector2(0.5f, 0.66f), new Vector2(0.5f, 0.5f), Vector2.zero, 66f, 22);
            _portraitCodeText = med.GetComponentInChildren<Text>();
            _starsText = Dev2UiBuilder.CreateText(portraitFrame.transform, 12, TextAnchor.LowerCenter, new Vector2(0, 0), new Vector2(1, 0.34f), new Vector2(4, 10), new Vector2(-4, 0), Dev2UiBuilder.MedinaGoldAccent, "LEVEL 1", true);
            _starsText.fontStyle = FontStyle.Bold;

            // Title & HP/XP slim bars
            _nameRankText = Dev2UiBuilder.CreateText(_cardRoot.transform, 16, TextAnchor.UpperLeft, new Vector2(0, 1), new Vector2(1, 1), new Vector2(144, -74), new Vector2(-14, -48), Dev2UiBuilder.MedinaCreamText, "", true);
            _nameRankText.fontStyle = FontStyle.Bold;

            _hpFill = Dev2UiBuilder.CreateProgressBar(_cardRoot.transform, "CardHpBar", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(144, -78), new Vector2(220, 14), new Color(0.16f, 0.08f, 0.08f), Dev2UiBuilder.StatLimeBar);
            _hpLabel = Dev2UiBuilder.CreateText(_hpFill.transform.parent, 11, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Color.white, "PV 100/100", true);

            _xpFill = Dev2UiBuilder.CreateProgressBar(_cardRoot.transform, "CardXpBar", new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(374, -78), new Vector2(232, 14), new Color(0.12f, 0.14f, 0.20f), Dev2UiBuilder.StatCyanBar);
            _xpLabel = Dev2UiBuilder.CreateText(_xpFill.transform.parent, 11, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Color.white, "XP 0/100", true);

            // Middle: 5 Exact RPG Stat Bars (DAMAGE, ARMOR, SPEED, ACCURACY, MEDINA)
            var statBox = Dev2UiBuilder.CreatePanel(_cardRoot.transform, "StatBarsContainer", new Vector2(0, 0), new Vector2(0.77f, 1), new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, new Color(0.05f, 0.06f, 0.09f, 0.78f));
            var sbrt = statBox.GetComponent<RectTransform>();
            sbrt.offsetMin = new Vector2(144, 52); sbrt.offsetMax = new Vector2(-4, -98);

            string[] labels = { "DAMAGE", "DEFENSE", "SQUAD", "COLLECTED", "MEDINA" };
            Color[] barCols = { Dev2UiBuilder.StatLimeBar, Dev2UiBuilder.StatCyanBar, Dev2UiBuilder.StatLimeBar, Dev2UiBuilder.StatCyanBar, Dev2UiBuilder.StatLimeBar };
            _statBars = new Image[5];
            _statVals = new Text[5];
            for (int i = 0; i < 5; i++)
            {
                float top = -6 - i * 21;
                var res = Dev2UiBuilder.CreateStatRow(statBox.transform, labels[i], 0.5f, "0", barCols[i], new Vector2(0, 1), new Vector2(1, 1), new Vector2(10, top - 19), new Vector2(-10, top));
                _statBars[i] = res.fill;
                _statVals[i] = res.valText;
            }

            // Right Side: 4 Hollow Gold Circular Emblem Slots (matching Image 1!)
            string[] slots = { "SWD", "SHD", "JET", "BMB" };
            for (int i = 0; i < 4; i++)
            {
                Dev2UiBuilder.CreateMedallion(_cardRoot.transform, slots[i], Dev2UiBuilder.MedinaNavyCard, Dev2UiBuilder.GoldRimColor, new Vector2(1, 1), new Vector2(1, 1), new Vector2(0.5f, 0.5f), new Vector2(-40 - (i % 2) * 56, -124 - (i / 2) * 56), 44f, 10);
            }

            // Bottom Chamfered RPG Buttons (SWITCH H/F, ARSENAL, BACK)
            Dev2UiBuilder.CreateButton(_cardRoot.transform, "SWITCH H/F", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(144, 12), new Vector2(148, 32), Dev2UiBuilder.MedinaBlueAccent, () =>
            {
                if (_controller == null) return;
                var next = _controller.ActiveWorkerGender == WorkerGender.Male ? WorkerGender.Female : WorkerGender.Male;
                _controller.SetWorkerGender(next);
                RefreshCard();
            }, 13);

            Dev2UiBuilder.CreateButton(_cardRoot.transform, "ARSENAL", new Vector2(0, 0), new Vector2(0, 0), new Vector2(0, 0), new Vector2(300, 12), new Vector2(148, 32), Dev2UiBuilder.MedinaEcoGreen, () =>
            {
                _onOpenInventory?.Invoke();
            }, 13);

            Dev2UiBuilder.CreateButton(_cardRoot.transform, "BACK", new Vector2(1, 0), new Vector2(1, 0), new Vector2(1, 0), new Vector2(-14, 12), new Vector2(140, 32), Dev2UiBuilder.MedinaTerracotta, HideCard, 13);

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
            string tag = enemy != null && enemy.IsBoss ? "BOSS DEFEATED" : "ZONE PURIFIED";
            _lastKillBanner = $"{tag} · {enemyName} (+{rewardTnd:F0} TND · +{rewardXp} XP)";
            ShowCard(fromKillEvent: true);
        }

        public void ToggleFromMenu()
        {
            if (IsOpen && _pinnedOpen)
                HideCard();
            else
            {
                _pinnedOpen = true;
                _lastKillBanner = "HERO CARD · RELOOP TN";
                ShowCard(fromKillEvent: false);
            }
        }

        public void ShowCard(bool fromKillEvent)
        {
            if (_cardRoot == null) return;
            if (!fromKillEvent) _pinnedOpen = true;
            else if (!_pinnedOpen) _autoHideTimer = 7.0f;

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
                _pinBtnText.text = _pinnedOpen ? "PINNED" : "PIN";
        }

        private void Update()
        {
            if (_cardRoot == null || !_cardRoot.activeSelf) return;
            RefreshCard();
            if (!_pinnedOpen && _autoHideTimer > 0f)
            {
                _autoHideTimer -= Time.unscaledDeltaTime;
                if (_autoHideTimer <= 0f) _cardRoot.SetActive(false);
            }
        }

        public void RefreshCard()
        {
            if (_controller == null) return;
            var s = _controller.WeeklyState;

            bool isMale = _controller.ActiveWorkerGender == WorkerGender.Male;
            string roleTag = _controller.SelectedProfile == UserProfileType.Citizen ? "Citizen" : "Barbecha";
            if (_portraitCodeText != null) _portraitCodeText.text = isMale ? "H" : "F";
            if (_starsText != null) _starsText.text = $"LVL {_controller.PlayerLevel}\n{s.VirtualWalletTnd:F0} TND";
            if (_killBannerText != null) _killBannerText.text = _lastKillBanner;
            if (_nameRankText != null) _nameRankText.text = $"{_controller.CitizenTitle.ToUpper()}  ·  {roleTag} ({(isMale ? "H" : "F")})";

            if (_hpFill != null) _hpFill.fillAmount = _controller.PlayerHpRatio;
            if (_hpLabel != null) _hpLabel.text = $"HP {Mathf.CeilToInt(_controller.PlayerCurrentHp)}/{Mathf.CeilToInt(_controller.PlayerMaxHp)}";

            if (_xpFill != null) _xpFill.fillAmount = (float)_controller.XpIntoLevel / _controller.XpPerLevel;
            if (_xpLabel != null) _xpLabel.text = $"XP {_controller.XpIntoLevel}/{_controller.XpPerLevel}";

            float defVal = 15 + s.GearShieldLevel * 12 + s.GearArmorLevel * 10;
            float[] fills =
            {
                Mathf.Clamp01(_controller.PlayerAttackDamage / 90f),
                Mathf.Clamp01(defVal / 80f),
                Mathf.Clamp01(_controller.TotalWorkers / 6f),
                Mathf.Clamp01(_controller.TotalKgCollected / 50f),
                Mathf.Clamp01(_controller.RestorationPercent / 100f)
            };
            string[] valTxt =
            {
                $"{_controller.PlayerAttackDamage:F0}",
                $"{defVal:F0}",
                $"{_controller.TotalWorkers}",
                $"{_controller.TotalKgCollected:F0}kg",
                $"{_controller.RestorationPercent:F0}%"
            };

            for (int i = 0; i < 5; i++)
            {
                if (_statBars != null && _statBars[i] != null) _statBars[i].fillAmount = fills[i];
                if (_statVals != null && _statVals[i] != null) _statVals[i].text = valTxt[i];
            }
        }
    }
}
