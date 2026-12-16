// ReMedina — backend helpers for S4–S7: tolerant JSON reading, offline-safe calls, local points, scene changes
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace ReMedina.Scenes2
{
    public static class S2Net
    {
        public const string S3 = "S3_Neighbourhood", S4 = "S4_Villain", S5 = "S5_Boss", S6 = "S6_Victory", S7 = "S7_Rewards";

        public static Session S { get { RM.Ensure(); return RM.S; } }
        public static ReMedinaApi Api { get { RM.Ensure(); return RM.Api; } }

        public static void Go(string scene)
        {
            Time.timeScale = 1f;
            if (Application.CanStreamedLevelBeLoaded(scene)) SceneFlow.Go(scene);
            else { Debug.LogWarning("[ReMedina] scene not in build list, loading directly: " + scene); SceneManager.LoadScene(scene); }
        }

        /// Game bonus (S4 villain win, S5 boss win). The backend has no game-task endpoint (Core decision): player
        /// points are game points kept in Session; the neighbourhood share goes into Session.TaskBonusNeighbourhood so
        /// it survives the collective refresh. Then GET progress; done(online) always runs.
        public static void ReportBonus(string missionId, string taskId, int player, int neighbourhood, Action<bool> done)
        {
            AddLocalPoints(player, neighbourhood);
            var api = Api;
            if (api == null) { done?.Invoke(false); return; }
            api.GetProgress(p => done?.Invoke(p != null && !p.offline), e => done?.Invoke(false));
        }

        /// Adds (or with negative values spends) points locally and saves. Neighbourhood changes are tracked in
        /// TaskBonusNeighbourhood, which Core adds on top of the backend collective points.
        public static void AddLocalPoints(int player, int neighbourhood)
        {
            var s = S;
            if (s == null) return;
            s.PlayerPoints = Mathf.Max(0, s.PlayerPoints + player);
            s.NeighbourhoodPoints = Mathf.Max(0, s.NeighbourhoodPoints + neighbourhood);
            s.TaskBonusNeighbourhood += neighbourhood;
            s.PlayerLevel = 1 + s.PlayerPoints / 100;
            s.Save();
        }

        // ---------- tolerant JSON (the backend shapes are still moving; never throw) ----------

        public static bool TryNumber(string json, string key, out double value)
        {
            value = 0;
            if (string.IsNullOrEmpty(json)) return false;
            var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"?(-?[0-9]+(?:\\.[0-9]+)?)");
            if (!m.Success) return false;
            return double.TryParse(m.Groups[1].Value, NumberStyles.Float, CultureInfo.InvariantCulture, out value);
        }

        public static string Str(string json, string key, string fallback = "")
        {
            if (string.IsNullOrEmpty(json)) return fallback;
            var m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            return m.Success ? Regex.Unescape(m.Groups[1].Value) : fallback;
        }

        public static bool Bool(string json, string key)
        {
            if (string.IsNullOrEmpty(json)) return false;
            return Regex.IsMatch(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*true");
        }

        /// Returns the flat {...} objects (no nested braces) found in the json — good enough for catalogues.
        public static List<string> FlatObjects(string json)
        {
            var list = new List<string>();
            if (string.IsNullOrEmpty(json)) return list;
            foreach (Match m in Regex.Matches(json, "\\{[^{}]*\\}")) list.Add(m.Value);
            return list;
        }
    }
}
