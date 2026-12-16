// ReMedina — persistent top-right buttons on every scene (settings gear + mute) and the Settings panel (server URL, test connection).
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace ReMedina
{
    public class TopBar : MonoBehaviour
    {
        public static TopBar I { get; private set; }
        /// <summary>Distance from the top edge (reference px). Normal scenes: 24. Scenes with Amal's Dev2GameplayHUD
        /// (Menu button + minimap top-right): 330, i.e. below her minimap, above her right-side action buttons.</summary>
        public const float TopOffset = 24f, TopOffsetWithHud = 330f;
        private RectTransform _gearRt, _muteRt;
        private Canvas _canvas;
        private Text _muteLabel;
        private GameObject _panel;
        private InputField _url;
        private Text _status;

        private void Awake()
        {
            I = this;
            _canvas = UiKit.Canvas("ReMedinaTopBar", 800, transform);
            var gear = UiKit.Button(_canvas.transform, "⚙", ToggleSettings, new Vector2(1, 1), new Vector2(-24, -TopOffset), new Vector2(110, 110), UiKit.Dark);
            gear.GetComponentInChildren<Text>().fontSize = 64;
            gear.name = "Btn_Settings"; _gearRt = (RectTransform)gear.transform;
            var mute = UiKit.Button(_canvas.transform, "", ToggleMute, new Vector2(1, 1), new Vector2(-150, -TopOffset), new Vector2(110, 110), UiKit.Dark);
            mute.name = "Btn_Mute"; _muteRt = (RectTransform)mute.transform;
            _muteLabel = mute.GetComponentInChildren<Text>();
            _muteLabel.fontSize = 26;
            _muteLabel.rectTransform.offsetMin = new Vector2(2, 4); _muteLabel.rectTransform.offsetMax = new Vector2(-2, -4);
            RefreshMute();
            SceneManager.sceneLoaded += (s, m) => { FixEventSystems(); _placeCheck = 3; };
        }

        private int _placeCheck = 3;

        private void Update()
        {
            // re-check a few frames after each scene load (HUDs are often built in Start)
            if (_placeCheck <= 0) return;
            _placeCheck--;
            bool hud = FindAnyObjectByType<ReLoopTN.Dev2.Dev2GameplayHUD>() != null;
            float y = hud ? TopOffsetWithHud : TopOffset;
            _gearRt.anchoredPosition = new Vector2(-24, -y);
            _muteRt.anchoredPosition = new Vector2(-150, -y);
        }

        /// <summary>Keep exactly one active EventSystem: our persistent one only when the scene has none.</summary>
        private void FixEventSystems()
        {
            var all = FindObjectsByType<EventSystem>(FindObjectsInactive.Include);
            EventSystem mine = null; int others = 0;
            foreach (var e in all) { if (e.gameObject.scene.name == "DontDestroyOnLoad") mine = e; else if (e.isActiveAndEnabled) others++; }
            if (mine != null) mine.gameObject.SetActive(others == 0);
            else if (others == 0) UiKit.EnsureEventSystem();
        }

        private void ToggleMute()
        {
            MusicPlayer.SetMuted(!MusicPlayer.Muted);
            RefreshMute();
        }

        private void RefreshMute()
        {
            // plain text glyphs (the built-in font has no emoji)
            _muteLabel.text = MusicPlayer.Muted ? "SOUND\nOFF" : "SOUND\nON";
            _muteLabel.color = MusicPlayer.Muted ? UiKit.Danger : UiKit.Light;
        }

        public void ToggleSettings()
        {
            if (_panel == null) BuildPanel();
            bool show = !_panel.activeSelf;
            _panel.SetActive(show);
            if (show) { _url.text = RM.S.ServerUrl; _status.text = "Server: " + RM.S.ServerUrl; }
        }

        private void BuildPanel()
        {
            var dim = UiKit.Panel(_canvas.transform, new Color(0, 0, 0, 0.6f), "SettingsDim");
            _panel = dim.gameObject;
            _panel.transform.SetSiblingIndex(0);
            var box = UiKit.Panel(dim.transform, new Color(0.1f, 0.12f, 0.14f, 0.97f), "SettingsBox");
            UiKit.Place(box.rectTransform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(1200, 760));

            var title = UiKit.Label(box.transform, "Settings / Paramètres", 54);
            UiKit.Place(title.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -30), new Vector2(1100, 80));

            var lbl = UiKit.Label(box.transform, "Server URL (laptop on the same Wi-Fi)", 34, TextAnchor.MiddleLeft);
            UiKit.Place(lbl.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -140), new Vector2(1060, 60));

            // input field
            var inGo = new GameObject("UrlInput", typeof(RectTransform), typeof(Image), typeof(InputField));
            inGo.transform.SetParent(box.transform, false);
            inGo.GetComponent<Image>().color = Color.white;
            UiKit.Place((RectTransform)inGo.transform, new Vector2(0.5f, 1), new Vector2(0, -210), new Vector2(1060, 110));
            var txt = UiKit.Label(inGo.transform, "", 44, TextAnchor.MiddleLeft, Color.black);
            txt.supportRichText = false; txt.raycastTarget = false;
            txt.rectTransform.offsetMin = new Vector2(24, 0); txt.rectTransform.offsetMax = new Vector2(-24, 0);
            var ph = UiKit.Label(inGo.transform, "http://192.168.100.3:8000", 44, TextAnchor.MiddleLeft, new Color(0, 0, 0, 0.35f));
            ph.rectTransform.offsetMin = new Vector2(24, 0); ph.rectTransform.offsetMax = new Vector2(-24, 0);
            _url = inGo.GetComponent<InputField>();
            _url.textComponent = txt; _url.placeholder = ph;
            _url.contentType = InputField.ContentType.Standard; _url.lineType = InputField.LineType.SingleLine;
            _url.keyboardType = TouchScreenKeyboardType.URL;

            _status = UiKit.Label(box.transform, "", 34, TextAnchor.MiddleLeft, UiKit.Accent);
            UiKit.Place(_status.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -350), new Vector2(1060, 90));

            UiKit.Button(box.transform, "Test connection", TestConnection, new Vector2(0, 0), new Vector2(50, 170), new Vector2(520, 120));
            UiKit.Button(box.transform, "Save", SaveUrl, new Vector2(1, 0), new Vector2(-50, 170), new Vector2(520, 120), UiKit.Accent);
            UiKit.Button(box.transform, "Default", () => { _url.text = Session.DefaultServerUrl(); }, new Vector2(0, 0), new Vector2(50, 30), new Vector2(340, 110), UiKit.Dark);
            UiKit.Button(box.transform, "Reset progress", () => { RM.S.ResetProgress(); _status.text = "Progress reset."; },
                new Vector2(0.5f, 0), new Vector2(0, 30), new Vector2(360, 110), UiKit.Danger);
            UiKit.Button(box.transform, "Close", ToggleSettings, new Vector2(1, 0), new Vector2(-50, 30), new Vector2(340, 110), UiKit.Dark);
            _panel.SetActive(false);
        }

        private string CleanUrl()
        {
            string u = (_url.text ?? "").Trim().TrimEnd('/');
            if (u.Length > 0 && !u.StartsWith("http")) u = "http://" + u;
            return u;
        }

        private void SaveUrl()
        {
            string u = CleanUrl();
            if (u.Length == 0) { _status.text = "Enter a URL"; return; }
            RM.S.ServerUrl = u; RM.S.Save();
            _status.text = "Saved: " + u;
            RM.Events.Disconnect(); RM.Events.Connect();
        }

        private void TestConnection()
        {
            string u = CleanUrl();
            if (u.Length == 0) { _status.text = "Enter a URL"; return; }
            string old = RM.S.ServerUrl;
            _status.text = "Testing " + u + " ...";
            RM.Api.Get(u + ApiPaths.Health,
                ok => { _status.text = "OK — server reachable (" + u + ")"; _status.color = new Color(0.4f, 0.9f, 0.45f); },
                e => { _status.text = "Failed: " + e; _status.color = UiKit.Danger; });
        }
    }
}
