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

        /// Reports a game bonus (S4 villain win, S5 boss win) to POST /api/v1/game/tasks with a "points" hint.
        /// The server is the source of truth when it answers; whatever it did not credit is added locally,
        /// and offline the whole bonus is local. done(online) always runs.
        public static void ReportBonus(string missionId, string taskId, int player, int neighbourhood, Action<bool> done)
        {
            var s = S; var api = Api;
            if (api == null || s == null || string.IsNullOrEmpty(s.CitizenId))
            { AddLocalPoints(player, neighbourhood); done?.Invoke(false); return; }
            string body = "{\"citizen_id\":\"" + s.CitizenId + "\",\"mission_id\":\"" + missionId + "\",\"task_id\":\"" + taskId +
                          "\",\"neighbourhood_id\":\"" + RM.NeighbourhoodId + "\",\"points\":" + player + "}";
            api.PostJson(ApiPaths.GameTask, body, json =>
            {
                if (TryNumber(json, "player_points", out var pp))
                {
                    TryNumber(json, "neighbourhood_points", out var np);
                    TryNumber(json, "delta", out var d);
                    s.PlayerPoints = (int)pp; s.NeighbourhoodPoints = Math.Max(s.NeighbourhoodPoints, (int)np);
                    int missing = player - (int)d;
                    AddLocalPoints(Math.Max(0, missing), Math.Max(0, neighbourhood - (int)d));
                    done?.Invoke(true);
                }
                else { AddLocalPoints(player, neighbourhood); done?.Invoke(false); }
            }, e => { AddLocalPoints(player, neighbourhood); done?.Invoke(false); });
        }

        /// Adds points locally (always) and saves. Server sync is best effort, done by the caller.
        public static void AddLocalPoints(int player, int neighbourhood)
        {
            var s = S;
            if (s == null) return;
            s.PlayerPoints = Mathf.Max(0, s.PlayerPoints + player);
            s.NeighbourhoodPoints = Mathf.Max(0, s.NeighbourhoodPoints + neighbourhood);
            s.PlayerLevel = 1 + s.PlayerPoints / 100;
            s.NeighbourhoodLevel = 1 + s.NeighbourhoodPoints / 500;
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
