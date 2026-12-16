// ReMedina — Core bootstrap: auto-created DontDestroyOnLoad root holding Api, Events, Session, music, top bar (gear + mute).
using UnityEngine;
using UnityEngine.SceneManagement;

namespace ReMedina
{
    public static class RM
    {
        public static ReMedinaApi Api;          // HTTP client
        public static ReMedinaEvents Events;    // WebSocket + 2 s polling fallback
        public static Session S;                // persistent player state (PlayerPrefs)
        public static GameObject Root;

        /// <summary>Neighbourhood of the player (Session, default from remedina_config.json).</summary>
        public static string NeighbourhoodId => S != null && !string.IsNullOrEmpty(S.NeighbourhoodId) ? S.NeighbourhoodId : "bab-souika";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        private static void Boot()
        {
            if (Root != null) return;
            SceneFlow.Busy = false;
            Application.targetFrameRate = 60;
            Screen.sleepTimeout = SleepTimeout.NeverSleep;
            S = Session.Load();
            Root = new GameObject("[ReMedina Core]");
            Object.DontDestroyOnLoad(Root);
            Api = Root.AddComponent<ReMedinaApi>();
            Events = Root.AddComponent<ReMedinaEvents>();
            Root.AddComponent<MusicPlayer>();
            Root.AddComponent<ScreenFader>();
            Root.AddComponent<TopBar>();
            // keep the wallet in sync with the backend (credited points from confirmed bags) on every scene load
            SceneManager.sceneLoaded += (sc, mode) => { if (Api != null) Api.GetProgress(p => { }, e => { }); };
            Debug.Log("[ReMedina] Core ready, server " + S.ServerUrl);
        }

        /// <summary>Make sure Core exists (safe to call from any Awake).</summary>
        public static void Ensure() { if (Root == null) Boot(); }
    }
}
