// ReMedina — persistent player state (PlayerPrefs) + server URL default from StreamingAssets/remedina_config.json.
using System;
using System.IO;
using UnityEngine;
using UnityEngine.Networking;

namespace ReMedina
{
    [Serializable]
    public class Session
    {
        public string Role = "citizen";      // "citizen" | "worker" | "collaborator"
        public string AvatarGender = "male"; // "male" | "female"
        public string CitizenId = "";        // default from remedina_config.json (seed persona cit-yasmine); POST /citizens only if it 404s
        public string NeighbourhoodId = "";  // default from remedina_config.json (bab-souika)
        public string WorkerId = "w-am-salah";
        public string ServerUrl = "";
        public string DisplayName = "Player";
        public int PlayerPoints, PlayerLevel = 1, NeighbourhoodPoints, NeighbourhoodLevel = 1;
        public int Week = 1;
        public bool Muted;
        public int TaskBonusNeighbourhood;   // game task points added on top of the backend collective points
        public int ServerPointsSeen;         // backend credited points already added to PlayerPoints

        /// <summary>Adds to the local neighbourhood bonus (game tasks) and returns the running total.</summary>
        public int LocalNeighbourhoodBonus(int add) { TaskBonusNeighbourhood += add; return TaskBonusNeighbourhood; }

        private const string Key = "remedina.session.v1";

        public void Save()
        {
            PlayerPrefs.SetString(Key, JsonUtility.ToJson(this));
            PlayerPrefs.Save();
        }

        public static Session Load()
        {
            Session s = null;
            string raw = PlayerPrefs.GetString(Key, "");
            if (!string.IsNullOrEmpty(raw))
            {
                try { s = JsonUtility.FromJson<Session>(raw); } catch { s = null; }
            }
            if (s == null) s = new Session();
            var cfg = Config();
            if (string.IsNullOrEmpty(s.ServerUrl)) s.ServerUrl = DefaultServerUrl();
            if (string.IsNullOrEmpty(s.CitizenId)) s.CitizenId = cfg.citizen_id ?? "";
            if (string.IsNullOrEmpty(s.NeighbourhoodId)) s.NeighbourhoodId = string.IsNullOrEmpty(cfg.neighbourhood_id) ? "bab-souika" : cfg.neighbourhood_id;
            s.ServerUrl = s.ServerUrl.TrimEnd('/');
            return s;
        }

        /// <summary>Wipe progress (keeps server URL and mute).</summary>
        public void ResetProgress()
        {
            PlayerPoints = 0; PlayerLevel = 1; NeighbourhoodPoints = 0; NeighbourhoodLevel = 1; Week = 1; CitizenId = Config().citizen_id ?? ""; TaskBonusNeighbourhood = 0; ServerPointsSeen = 0;
            Save();
        }

        [Serializable] public class Cfg { public string server_url, citizen_id, neighbourhood_id; }
        private static Cfg _cfg;

        /// <summary>StreamingAssets/remedina_config.json {"server_url","citizen_id","neighbourhood_id"} (cached).</summary>
        public static Cfg Config()
        {
            if (_cfg != null) return _cfg;
            string json = null;
            try
            {
                string path = Path.Combine(Application.streamingAssetsPath, "remedina_config.json");
                if (path.Contains("://"))
                {
                    using (var req = UnityWebRequest.Get(path))
                    {
                        var op = req.SendWebRequest();
                        var t0 = DateTime.UtcNow;
                        while (!op.isDone && (DateTime.UtcNow - t0).TotalSeconds < 2) { }
                        if (req.result == UnityWebRequest.Result.Success) json = req.downloadHandler.text;
                    }
                }
                else if (File.Exists(path)) json = File.ReadAllText(path);
            }
            catch (Exception e) { Debug.LogWarning("[ReMedina] config read failed: " + e.Message); }
            try { if (!string.IsNullOrEmpty(json)) _cfg = JsonUtility.FromJson<Cfg>(json); } catch { }
            if (_cfg == null) _cfg = new Cfg { server_url = "http://192.168.100.3:8000", citizen_id = "cit-yasmine", neighbourhood_id = "bab-souika" };
            return _cfg;
        }

        public static string DefaultServerUrl()
        {
#if UNITY_EDITOR
            return "http://127.0.0.1:8000";
#else
            var c = Config();
            return string.IsNullOrEmpty(c.server_url) ? "http://192.168.100.3:8000" : c.server_url.TrimEnd('/');
#endif
        }
    }
}
