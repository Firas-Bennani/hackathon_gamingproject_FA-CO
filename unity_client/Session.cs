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
        public string CitizenId = "";        // created on first online call (POST /citizens) if empty
        public string WorkerId = "w-am-salah";
        public string ServerUrl = "";
        public string DisplayName = "Player";
        public int PlayerPoints, PlayerLevel = 1, NeighbourhoodPoints, NeighbourhoodLevel = 1;
        public int Week = 1;
        public bool Muted;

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
            if (string.IsNullOrEmpty(s.ServerUrl)) s.ServerUrl = DefaultServerUrl();
            s.ServerUrl = s.ServerUrl.TrimEnd('/');
            return s;
        }

        /// <summary>Wipe progress (keeps server URL and mute).</summary>
        public void ResetProgress()
        {
            PlayerPoints = 0; PlayerLevel = 1; NeighbourhoodPoints = 0; NeighbourhoodLevel = 1; Week = 1; CitizenId = "";
            Save();
        }

        [Serializable] private class Cfg { public string server_url; }

        public static string DefaultServerUrl()
        {
#if UNITY_EDITOR
            return "http://127.0.0.1:8000";
#else
            try
            {
                string path = Path.Combine(Application.streamingAssetsPath, "remedina_config.json");
                string json = null;
                if (path.Contains("://") || path.Contains(":///"))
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
                if (!string.IsNullOrEmpty(json))
                {
                    var c = JsonUtility.FromJson<Cfg>(json);
                    if (c != null && !string.IsNullOrEmpty(c.server_url)) return c.server_url.TrimEnd('/');
                }
            }
            catch (Exception e) { Debug.LogWarning("[ReMedina] config read failed: " + e.Message); }
            return "http://192.168.100.3:8000";
#endif
        }
    }
}
