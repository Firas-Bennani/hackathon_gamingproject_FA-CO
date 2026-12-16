// ReMedina — S7_Rewards: exchange points for partner rewards (backend catalogue, local fallback) or keep them; start a new week
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public class RewardsSceneController : MonoBehaviour
    {
        public class Reward { public string id, title, partner; public int cost; }

        // Local catalogue used when the backend has none / is offline (ids match the planned backend seed).
        static readonly Reward[] Fallback =
        {
            new Reward { id = "data-5gb", title = "5 Go de données mobiles", partner = "Opérateur partenaire", cost = 300 },
            new Reward { id = "data-1gb", title = "1 Go de données mobiles", partner = "Opérateur partenaire", cost = 80 },
            new Reward { id = "cafe-medina", title = "Thé + bambalouni au café du souk", partner = "Café partenaire", cost = 60 },
            new Reward { id = "hammam", title = "Entrée au hammam du quartier", partner = "Hammam partenaire", cost = 150 },
            new Reward { id = "tree", title = "Un arbre planté au nom du quartier", partner = "Association partenaire", cost = 120 },
        };

        Canvas _c; Text _points, _status, _source;
        RectTransform _list;
        readonly List<(Reward r, Button b)> _rows = new List<(Reward, Button)>();
        bool _busy;

        void Start()
        {
            RM.Ensure();
            _c = S2Ui.Canvas("S7_UI", 10);
            var bg = S2Ui.FullScreen(_c.transform, "Backdrop", new Color(0.03f, 0.12f, 0.15f, 0.78f));
            bg.raycastTarget = false;
            S2Ui.Label(_c.transform, "Récompenses de la semaine", 64, new Vector2(0.5f, 1), new Vector2(1400, 90), new Vector2(0, -40), TextAnchor.MiddleCenter, new Color(1f, 0.85f, 0.45f));
            _points = S2Ui.Label(_c.transform, "", 38, new Vector2(0.5f, 1), new Vector2(1400, 60), new Vector2(0, -135));
            _source = S2Ui.Label(_c.transform, "Chargement du catalogue…", 26, new Vector2(0.5f, 1), new Vector2(1400, 40), new Vector2(0, -190), TextAnchor.MiddleCenter, new Color(1, 1, 1, 0.7f));

            _list = S2Ui.Rect(_c.transform, "List", new Vector2(0.5f, 0.5f), new Vector2(1500, 480), new Vector2(0, -10));
            _status = S2Ui.Label(_c.transform, "", 32, new Vector2(0.5f, 0), new Vector2(1500, 60), new Vector2(0, 200), TextAnchor.MiddleCenter, new Color(0.7f, 1f, 0.75f));

            S2Ui.Button(_c.transform, "GARDER MES POINTS", new Vector2(0.5f, 0), new Vector2(560, 130), new Vector2(-330, 50), S2Ui.Teal, Keep, 36);
            S2Ui.Button(_c.transform, "NOUVELLE SEMAINE >", new Vector2(0.5f, 0), new Vector2(560, 130), new Vector2(330, 50), S2Ui.Green, NewWeek, 36);
            RefreshPoints();
            LoadCatalogue();
        }

        void RefreshPoints()
        {
            var s = S2Net.S;
            _points.text = "Tes points : " + s.PlayerPoints + "   ·   Points du quartier : " + s.NeighbourhoodPoints + "   ·   Semaine " + s.Week;
            foreach (var row in _rows) row.b.interactable = !_busy && s.PlayerPoints >= row.r.cost;
        }

        void LoadCatalogue()
        {
            var api = S2Net.Api;
            if (api == null) { Show(Fallback, false); return; }
            api.GetRewards(json =>
            {
                var list = Parse(json);
                Show(list.Count > 0 ? list.ToArray() : Fallback, list.Count > 0);
            }, err => Show(Fallback, false));
        }

        static List<Reward> Parse(string json)
        {
            var res = new List<Reward>();
            foreach (var o in S2Net.FlatObjects(json))
            {
                string id = S2Net.Str(o, "reward_id", S2Net.Str(o, "id"));
                string title = S2Net.Str(o, "title", S2Net.Str(o, "name", S2Net.Str(o, "label")));
                double cost = -1;
                if (!S2Net.TryNumber(o, "cost_points", out cost) && !S2Net.TryNumber(o, "points", out cost) &&
                    !S2Net.TryNumber(o, "cost", out cost) && !S2Net.TryNumber(o, "price_points", out cost)) cost = -1;
                if (string.IsNullOrEmpty(id) || string.IsNullOrEmpty(title) || cost < 0) continue;
                res.Add(new Reward { id = id, title = title, partner = S2Net.Str(o, "partner", S2Net.Str(o, "partner_name")), cost = (int)cost });
            }
            return res;
        }

        void Show(Reward[] items, bool online)
        {
            _source.text = online ? "Catalogue des partenaires (serveur)" : "Catalogue local (hors ligne) : l'échange sera confirmé plus tard";
            for (int i = 0; i < items.Length && i < 6; i++)
            {
                var r = items[i];
                float y = -i * 92f;
                var row = S2Ui.Panel(_list, "Reward_" + r.id, new Vector2(0.5f, 1), new Vector2(1500, 82), new Vector2(0, y), new Color(1, 1, 1, 0.1f));
                S2Ui.Label(row.transform, r.title, 34, new Vector2(0, 0.5f), new Vector2(900, 80), new Vector2(30, 0), TextAnchor.MiddleLeft);
                S2Ui.Label(row.transform, r.partner, 24, new Vector2(0, 0.5f), new Vector2(300, 80), new Vector2(900, 0), TextAnchor.MiddleLeft, new Color(1, 1, 1, 0.65f));
                var b = S2Ui.Button(row.transform, r.cost + " pts", new Vector2(1, 0.5f), new Vector2(260, 75), new Vector2(-10, 0), S2Ui.Ochre, () => Redeem(r), 32);
                _rows.Add((r, b));
            }
            RefreshPoints();
        }

        void Redeem(Reward r)
        {
            var s = S2Net.S;
            if (_busy || s.PlayerPoints < r.cost) return;
            _busy = true; RefreshPoints();
            _status.text = "Échange en cours…";
            var api = S2Net.Api;
            System.Action local = () =>
            {
                s.PlayerPoints -= r.cost; s.Save();
                var pending = PlayerPrefs.GetString("rm_pending_redeems", "");
                PlayerPrefs.SetString("rm_pending_redeems", pending + (pending.Length > 0 ? "," : "") + r.id); PlayerPrefs.Save();
                _status.text = "Hors ligne : « " + r.title + " » réservé localement (-" + r.cost + " pts)";
                MusicPlayer.Upgrade();
                _busy = false; RefreshPoints();
            };
            if (api == null) { local(); return; }
            api.Redeem(r.id, json =>
            {
                if (S2Net.TryNumber(json, "points", out var bal) || S2Net.TryNumber(json, "balance", out bal) ||
                    S2Net.TryNumber(json, "player_points", out bal)) s.PlayerPoints = (int)bal;
                else s.PlayerPoints -= r.cost;
                s.Save();
                string code = S2Net.Str(json, "code", S2Net.Str(json, "voucher_code"));
                _status.text = "Échangé : « " + r.title + " »" + (code.Length > 0 ? "  code " + code : "") + " !";
                MusicPlayer.Upgrade();
                _busy = false; RefreshPoints();
            }, err => local());
        }

        void Keep()
        {
            _status.text = "Points gardés : ils restent sur ton compte pour la semaine prochaine.";
            MusicPlayer.Click();
        }

        void NewWeek()
        {
            if (_busy) return;
            _busy = true;
            _status.text = "Nouvelle semaine…";
            var api = S2Net.Api;
            if (api == null) { S2Net.S.Week++; S2Net.S.Save(); S2Net.Go(S2Net.S3); return; }
            // Core's NewWeek increments Week (online or offline) and saves.
            api.NewWeek(ok => S2Net.Go(S2Net.S3), err => S2Net.Go(S2Net.S3));
        }
    }
}
