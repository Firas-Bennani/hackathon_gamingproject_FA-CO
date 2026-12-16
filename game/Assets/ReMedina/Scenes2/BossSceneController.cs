// ReMedina — S5_Boss: equipment shop (individual + neighbourhood points), then the weekly boss weakened by real tonnage
using ReLoopTN.Dev2;
using ReLoopTN.Player;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public class BossSceneController : MonoBehaviour
    {
        [Header("Set by the scene builder")]
        public GameObject bossPrefab;
        public float baseBossHp = 800f;
        public int swordPrice = 60, sword2Price = 120, abilityPrice = 80, shieldPrice = 50;
        public int winRewardPlayer = 150, winRewardNeighbourhood = 100;

        GameObject _player; CitizenPlayerController _ctrl; PlayerCombat _combat;
        BossBrain _boss; PollueurEnemy _bossEnemy;
        Canvas _hud; Text _banner, _bossInfo; Image _bossBar;
        GameObject _shop; Text _shopPoints, _shopStatus;
        Button _bSword, _bAbility, _bShield;
        double _curKg = -1, _targetKg = 1000; bool _online;
        float _weaken;
        bool _fighting, _over;

        void Start()
        {
            RM.Ensure();
            Loadout.ResetIfNewWeek(S2Net.S.Week);
            _player = ArenaKit.FindPlayer();
            _ctrl = _player.GetComponent<CitizenPlayerController>();
            ArenaKit.SetControls(_player, false);
            _hud = S2Ui.Canvas("S5_HUD", 30);
            SpawnBoss();
            BuildShop();
            FetchBossProgress();
        }

        void SpawnBoss()
        {
            Vector3 c = _player.transform.position;
            Vector3 fwd = _player.transform.forward; fwd.y = 0; fwd = fwd.sqrMagnitude > 0.01f ? fwd.normalized : Vector3.forward;
            var pos = ArenaKit.OpenSpot(c, fwd, 7f, 1.3f);
            GameObject go = bossPrefab != null ? Instantiate(bossPrefab, pos, Quaternion.LookRotation(-fwd)) : GameObject.CreatePrimitive(PrimitiveType.Capsule);
            go.name = "WeeklyBoss";
            go.transform.position = pos;
            _bossEnemy = go.GetComponent<PollueurEnemy>() ?? go.AddComponent<PollueurEnemy>();
            _bossEnemy.Configure("Le Grand Pollueur", ReLoopTN.Shared.WasteType.PET, true, baseBossHp, 100);
            ArenaKit.SetBarLabel(go, "Le Grand Pollueur");
            _boss = go.AddComponent<BossBrain>();
            _boss.Enemy = _bossEnemy; _boss.Active = false;
        }

        void FetchBossProgress()
        {
            var api = S2Net.Api;
            if (api == null) { ApplyProgress(); return; }
            api.GetBossProgress(json =>
            {
                if (S2Net.TryNumber(json, "current_kg", out var cur)) { _curKg = cur; _online = true; }
                if (S2Net.TryNumber(json, "target_kg", out var tgt) && tgt > 0) _targetKg = tgt;
                ApplyProgress();
            }, err => ApplyProgress());
        }

        void ApplyProgress()
        {
            if (_curKg < 0) _curKg = 600; // offline estimate so the demo still shows the mechanic
            _weaken = Mathf.Clamp01((float)(_curKg / _targetKg)) * 0.5f;
            float hp = baseBossHp * (1f - _weaken);
            _bossEnemy.Configure("Le Grand Pollueur", ReLoopTN.Shared.WasteType.PET, true, hp, 100);
            string src = _online ? "" : " (hors ligne : estimation)";
            string line = "Cette semaine le quartier a collecté " + Mathf.RoundToInt((float)_curKg) + " kg / " + Mathf.RoundToInt((float)_targetKg) +
                          " kg" + src + "\nLe boss est affaibli de " + Mathf.RoundToInt(_weaken * 100) + " % : " + Mathf.RoundToInt(hp) + " PV au lieu de " + Mathf.RoundToInt(baseBossHp);
            if (_bossInfo != null) _bossInfo.text = line;
        }

        // ---------------- shop ----------------
        void BuildShop()
        {
            var p = S2Ui.Panel(_hud.transform, "Shop", new Vector2(0.5f, 0.5f), new Vector2(1500, 900), Vector2.zero, S2Ui.Dark);
            _shop = p.gameObject;
            S2Ui.Label(p.transform, "Avant le combat : l'armurerie du souk", 56, new Vector2(0.5f, 1), new Vector2(1400, 80), new Vector2(0, -30), TextAnchor.MiddleCenter, new Color(1f, 0.8f, 0.4f));
            _bossInfo = S2Ui.Label(p.transform, "Chargement de la progression du quartier…", 30, new Vector2(0.5f, 1), new Vector2(1400, 100), new Vector2(0, -120), TextAnchor.MiddleCenter, new Color(0.7f, 0.95f, 1f));
            _shopPoints = S2Ui.Label(p.transform, "", 34, new Vector2(0.5f, 1), new Vector2(1400, 50), new Vector2(0, -230));

            _bSword = ShopCard(p.transform, -470, "ÉPÉE", "Plus de dégâts\n(niveau 1 puis 2)", BuySword);
            _bAbility = ShopCard(p.transform, 0, "ATTAQUE SPÉCIALE", "Grosse attaque de zone\nrecharge 9 s, touche même quand il se protège", BuyAbility);
            _bShield = ShopCard(p.transform, 470, "BOUCLIER", "Bloque 90 % des coups\npendant 2 s (recharge 5 s)", BuyShield);

            _shopStatus = S2Ui.Label(p.transform, "Les points dépensés te seront rendus si tu gagnes.", 28, new Vector2(0.5f, 0), new Vector2(1400, 50), new Vector2(0, 190), TextAnchor.MiddleCenter, new Color(1, 1, 1, 0.8f));
            S2Ui.Button(p.transform, "AU COMBAT !", new Vector2(0.5f, 0), new Vector2(520, 130), new Vector2(0, 40), S2Ui.Red, StartFight, 44);
            RefreshShop();
        }

        Button ShopCard(Transform parent, float x, string title, string desc, System.Action buy)
        {
            var card = S2Ui.Panel(parent, "Card_" + title, new Vector2(0.5f, 0.5f), new Vector2(420, 400), new Vector2(x, -40), new Color(1, 1, 1, 0.08f));
            S2Ui.Label(card.transform, title, 38, new Vector2(0.5f, 1), new Vector2(400, 60), new Vector2(0, -20), TextAnchor.MiddleCenter, new Color(1f, 0.85f, 0.5f));
            S2Ui.Label(card.transform, desc, 26, new Vector2(0.5f, 0.5f), new Vector2(390, 160), new Vector2(0, 30));
            return S2Ui.Button(card.transform, "...", new Vector2(0.5f, 0), new Vector2(360, 120), new Vector2(0, 24), S2Ui.Teal, buy, 32);
        }

        int Total => S2Net.S.PlayerPoints + S2Net.S.NeighbourhoodPoints;

        void RefreshShop()
        {
            var s = S2Net.S;
            _shopPoints.text = "Tes points : " + s.PlayerPoints + "   ·   Points du quartier : " + s.NeighbourhoodPoints;
            int swordCost = Loadout.SwordLevel == 0 ? swordPrice : sword2Price;
            SetCard(_bSword, Loadout.SwordLevel >= 2, Loadout.SwordLevel >= 2 ? "ÉPÉE NIV. 2 OK" : "Acheter niv." + (Loadout.SwordLevel + 1) + " : " + swordCost, swordCost);
            SetCard(_bAbility, Loadout.HasAbility, Loadout.HasAbility ? "ÉQUIPÉ" : "Acheter : " + abilityPrice, abilityPrice);
            SetCard(_bShield, Loadout.HasShield, Loadout.HasShield ? "ÉQUIPÉ" : "Acheter : " + shieldPrice, shieldPrice);
        }

        void SetCard(Button b, bool owned, string text, int cost)
        {
            S2Ui.SetButtonText(b, text);
            b.interactable = !owned && Total >= cost;
            b.GetComponent<Image>().color = owned ? S2Ui.Green : S2Ui.Teal;
        }

        bool Pay(int cost)
        {
            var s = S2Net.S;
            if (Total < cost) { _shopStatus.text = "Pas assez de points."; return false; }
            int fromPlayer = Mathf.Min(cost, s.PlayerPoints);
            int fromNb = cost - fromPlayer;
            s.PlayerPoints -= fromPlayer; s.NeighbourhoodPoints -= fromNb;
            Loadout.SpentPlayer += fromPlayer; Loadout.SpentNeighbourhood += fromNb;
            s.Save();
            _shopStatus.text = "Payé : " + fromPlayer + " de tes points" + (fromNb > 0 ? " + " + fromNb + " du quartier" : "") + ".";
            GameplayVfxSpawner.SpawnBurst(_player.transform.position + Vector3.up, new Color(1f, 0.85f, 0.3f), 20, 3f, 0.1f);
            return true;
        }

        void BuySword() { int c = Loadout.SwordLevel == 0 ? swordPrice : sword2Price; if (Loadout.SwordLevel < 2 && Pay(c)) Loadout.SwordLevel++; RefreshShop(); }
        void BuyAbility() { if (!Loadout.HasAbility && Pay(abilityPrice)) Loadout.HasAbility = true; RefreshShop(); }
        void BuyShield() { if (!Loadout.HasShield && Pay(shieldPrice)) Loadout.HasShield = true; RefreshShop(); }

        // ---------------- fight ----------------
        void StartFight()
        {
            Destroy(_shop);
            ArenaKit.Joystick(_hud);
            _combat = PlayerCombat.Attach(_player, _hud, Loadout.HasAbility, Loadout.HasShield);
            _combat.OnDied = Lose;
            _boss.Target = _combat; _boss.Active = true;
            ArenaKit.SetControls(_player, true);
            _banner = ArenaKit.Banner(_hud, "");
            S2Ui.Label(_hud.transform, "LE GRAND POLLUEUR", 34, new Vector2(0.5f, 1), new Vector2(900, 44), new Vector2(0, -150), TextAnchor.MiddleCenter, new Color(1f, 0.6f, 0.5f));
            _bossBar = S2Ui.Bar(_hud.transform, "BossHP", new Vector2(0.5f, 1), new Vector2(900, 40), new Vector2(0, -195), new Color(0.9f, 0.25f, 0.2f));
            _fighting = true;
        }

        void Update()
        {
            if (!_fighting || _over) return;
            if (_bossBar != null && _bossEnemy != null) _bossBar.fillAmount = _bossEnemy.HpRatio;
            if (_banner != null)
                _banner.text = _boss.Open ? "OUVERTURE ! Frappe maintenant !" : "Il se protège : esquive ses tirs, attends le cercle vert";
            if (_bossEnemy == null || _bossEnemy.IsDefeated) Win();
        }

        void Win()
        {
            _over = true;
            _boss.Active = false;
            ArenaKit.SetControls(_player, false);
            int backP = Loadout.SpentPlayer, backN = Loadout.SpentNeighbourhood;
            S2Net.AddLocalPoints(backP, backN);   // refund of the shop (shop spending is local too)
            S2Net.ReportBonus("boss-w" + S2Net.S.Week, "S5_WIN", winRewardPlayer, winRewardNeighbourhood, online => { });
            MusicPlayer.Success();
            Loadout.SpentPlayer = 0; Loadout.SpentNeighbourhood = 0;
            PlayerPrefs.SetInt("rm_boss_won_week", S2Net.S.Week); PlayerPrefs.Save();

            var p = S2Ui.Panel(_hud.transform, "Win", new Vector2(0.5f, 0.5f), new Vector2(1200, 620), Vector2.zero, S2Ui.Dark);
            S2Ui.Label(p.transform, "Le Grand Pollueur est vaincu !", 62, new Vector2(0.5f, 1), new Vector2(1150, 100), new Vector2(0, -40), TextAnchor.MiddleCenter, new Color(0.5f, 1f, 0.6f));
            S2Ui.Label(p.transform,
                "Points rendus : " + backP + " (toi) + " + backN + " (quartier)\n" +
                "Récompense : +" + winRewardPlayer + " points (toi) · +" + winRewardNeighbourhood + " points (quartier)\n" +
                "Merci aux " + Mathf.RoundToInt((float)_curKg) + " kg triés par le quartier cette semaine !",
                34, new Vector2(0.5f, 0.5f), new Vector2(1150, 220), new Vector2(0, 20));
            S2Ui.Button(p.transform, "VOIR LA MÉDINA >", new Vector2(0.5f, 0), new Vector2(520, 130), new Vector2(0, 40), S2Ui.Green, () => S2Net.Go(S2Net.S6), 40);
        }

        void Lose()
        {
            if (_over) return;
            _over = true; _boss.Active = false;
            ArenaKit.SetControls(_player, false);
            if (_banner != null) _banner.text = "";
            var p = S2Ui.Panel(_hud.transform, "Lose", new Vector2(0.5f, 0.5f), new Vector2(1000, 520), Vector2.zero, S2Ui.Dark);
            S2Ui.Label(p.transform, "Le boss t'a repoussé·e…", 56, new Vector2(0.5f, 1), new Vector2(950, 100), new Vector2(0, -50), TextAnchor.MiddleCenter, new Color(1f, 0.6f, 0.5f));
            S2Ui.Label(p.transform, "Ton équipement est gardé. Bouge pour esquiver ses tirs,\nfrappe seulement quand le cercle vert apparaît.", 32, new Vector2(0.5f, 0.5f), new Vector2(950, 120), new Vector2(0, 10));
            S2Ui.Button(p.transform, "RÉESSAYER", new Vector2(0.5f, 0), new Vector2(460, 130), new Vector2(0, 40), S2Ui.Ochre, () => S2Net.Go(S2Net.S5), 42);
        }
    }
}
