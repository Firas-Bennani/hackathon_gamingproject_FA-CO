// ReMedina — runtime-built uGUI helpers (canvas 1920x1080 match 0.5, big buttons, labels, checklist rows, toasts).
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace ReMedina
{
    public static class UiKit
    {
        public static readonly Color Primary = new Color(0.05f, 0.45f, 0.42f);   // medina teal
        public static readonly Color Accent = new Color(0.93f, 0.62f, 0.13f);    // saffron
        public static readonly Color Danger = new Color(0.78f, 0.22f, 0.18f);
        public static readonly Color Dark = new Color(0.08f, 0.09f, 0.11f, 0.88f);
        public static readonly Color Light = new Color(0.98f, 0.96f, 0.91f);
        public const int MinButtonHeight = 120;

        private static Font _font;
        public static Font Font => _font != null ? _font : (_font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"));

        /// <summary>Screen-space overlay canvas, reference 1920x1080, match 0.5. Also ensures an EventSystem.</summary>
        public static Canvas Canvas(string name = "UI", int sortOrder = 0, Transform parent = null)
        {
            EnsureEventSystem();
            var go = new GameObject(name, typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            if (parent != null) go.transform.SetParent(parent, false);
            var c = go.GetComponent<Canvas>();
            c.renderMode = RenderMode.ScreenSpaceOverlay;
            c.sortingOrder = sortOrder;
            var s = go.GetComponent<CanvasScaler>();
            s.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            s.referenceResolution = new Vector2(1920, 1080);
            s.matchWidthOrHeight = 0.5f;
            return c;
        }

        public static void EnsureEventSystem()
        {
            if (EventSystem.current != null || UnityEngine.Object.FindAnyObjectByType<EventSystem>() != null) return;
            var es = new GameObject("EventSystem", typeof(EventSystem), typeof(UnityEngine.InputSystem.UI.InputSystemUIInputModule));
            UnityEngine.Object.DontDestroyOnLoad(es);
        }

        /// <summary>Positions a rect: anchor (0..1 both axes, also used as pivot), offset in reference pixels, size.</summary>
        public static RectTransform Place(RectTransform rt, Vector2 anchor, Vector2 pos, Vector2 size)
        {
            rt.anchorMin = rt.anchorMax = rt.pivot = anchor;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
            return rt;
        }

        public static RectTransform Stretch(RectTransform rt, float inset = 0)
        {
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one; rt.pivot = new Vector2(0.5f, 0.5f);
            rt.offsetMin = new Vector2(inset, inset); rt.offsetMax = new Vector2(-inset, -inset);
            return rt;
        }

        public static Image Panel(Transform parent, Color color, string name = "Panel")
        {
            var go = new GameObject(name, typeof(RectTransform), typeof(Image));
            go.transform.SetParent(parent, false);
            var img = go.GetComponent<Image>();
            img.color = color;
            Stretch(img.rectTransform);
            return img;
        }

        public static Text Label(Transform parent, string text, int size = 40, TextAnchor align = TextAnchor.MiddleCenter, Color? color = null)
        {
            var go = new GameObject("Label", typeof(RectTransform), typeof(Text));
            go.transform.SetParent(parent, false);
            var t = go.GetComponent<Text>();
            t.font = Font; t.text = text; t.fontSize = size; t.alignment = align;
            t.color = color ?? Light;
            t.horizontalOverflow = HorizontalWrapMode.Wrap; t.verticalOverflow = VerticalWrapMode.Overflow;
            t.raycastTarget = false;
            Stretch(t.rectTransform);
            return t;
        }

        /// <summary>Big touch button (min 120 px high). Returns the Button; its label is button.GetComponentInChildren&lt;Text&gt;().</summary>
        public static Button Button(Transform parent, string label, Action onClick, Color? bg = null, int fontSize = 44)
        {
            var go = new GameObject("Btn_" + label, typeof(RectTransform), typeof(Image), typeof(Button));
            go.transform.SetParent(parent, false);
            var img = go.GetComponent<Image>();
            img.color = bg ?? Primary;
            var b = go.GetComponent<Button>();
            var cb = b.colors; cb.highlightedColor = new Color(1, 1, 1, 0.92f); cb.pressedColor = new Color(0.8f, 0.8f, 0.8f); b.colors = cb;
            if (onClick != null) b.onClick.AddListener(() => { MusicPlayer.Click(); onClick(); });
            var t = Label(go.transform, label, fontSize);
            t.rectTransform.offsetMin = new Vector2(16, 8); t.rectTransform.offsetMax = new Vector2(-16, -8);
            ((RectTransform)go.transform).sizeDelta = new Vector2(480, MinButtonHeight);
            return b;
        }

        public static Button Button(Transform parent, string label, Action onClick, Vector2 anchor, Vector2 pos, Vector2 size, Color? bg = null)
        {
            var b = Button(parent, label, onClick, bg);
            Place((RectTransform)b.transform, anchor, pos, new Vector2(size.x, Mathf.Max(size.y, 80)));
            return b;
        }

        /// <summary>Checklist row "[ ] text" with SetDone(true) -> green tick.</summary>
        public static ChecklistRow ChecklistRow(Transform parent, string text)
        {
            var go = new GameObject("Row_" + text, typeof(RectTransform), typeof(Image), typeof(ChecklistRow));
            go.transform.SetParent(parent, false);
            go.GetComponent<Image>().color = new Color(0, 0, 0, 0.45f);
            ((RectTransform)go.transform).sizeDelta = new Vector2(760, 90);
            var row = go.GetComponent<ChecklistRow>();
            row.Box = Label(go.transform, "□", 56, TextAnchor.MiddleLeft, Accent);
            row.Box.rectTransform.offsetMin = new Vector2(20, 0);
            row.Text = Label(go.transform, text, 36, TextAnchor.MiddleLeft);
            row.Text.rectTransform.offsetMin = new Vector2(100, 0);
            return row;
        }

        /// <summary>Vertical list container (anchor/pos/size like Place) with spacing; children keep their sizeDelta height.</summary>
        public static RectTransform VList(Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, float spacing = 16)
        {
            var go = new GameObject("VList", typeof(RectTransform), typeof(VerticalLayoutGroup));
            go.transform.SetParent(parent, false);
            var v = go.GetComponent<VerticalLayoutGroup>();
            v.spacing = spacing; v.childControlHeight = false; v.childControlWidth = true; v.childForceExpandHeight = false;
            v.childAlignment = TextAnchor.UpperCenter;
            return Place((RectTransform)go.transform, anchor, pos, size);
        }

        // ---------- toast ----------
        private static Canvas _toastCanvas;

        public static void Toast(string msg, float seconds = 2.5f)
        {
            RM.Ensure();
            if (_toastCanvas == null)
            {
                _toastCanvas = Canvas("ReMedinaToasts", 900, RM.Root.transform);
            }
            var bg = Panel(_toastCanvas.transform, Dark, "Toast");
            Place(bg.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 140), new Vector2(Mathf.Clamp(msg.Length * 24 + 80, 400, 1500), 100));
            bg.raycastTarget = false;
            Label(bg.transform, msg, 38);
            RM.Api.StartCoroutine(KillToast(bg.gameObject, seconds));
        }

        private static IEnumerator KillToast(GameObject go, float s)
        {
            yield return new WaitForSecondsRealtime(s);
            if (go != null) UnityEngine.Object.Destroy(go);
        }
    }

    public class ChecklistRow : MonoBehaviour
    {
        public Text Box, Text;
        public bool Done { get; private set; }
        public void SetDone(bool done)
        {
            Done = done;
            Box.text = done ? "✓" : "□";
            Box.color = done ? new Color(0.35f, 0.85f, 0.4f) : UiKit.Accent;
            Text.color = done ? new Color(0.8f, 0.95f, 0.8f) : UiKit.Light;
        }
    }
}
