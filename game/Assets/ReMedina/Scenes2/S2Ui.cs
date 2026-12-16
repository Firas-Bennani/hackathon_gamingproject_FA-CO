// ReMedina — small runtime uGUI helpers for scenes S4–S7 (self-contained so the scenes never depend on UI prefabs)
using System;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public static class S2Ui
    {
        static Font _font;
        public static Font Font => _font != null ? _font : (_font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"));

        public static readonly Color Teal = new Color(0.05f, 0.55f, 0.6f, 0.95f);
        public static readonly Color Ochre = new Color(0.86f, 0.6f, 0.18f, 0.95f);
        public static readonly Color Red = new Color(0.82f, 0.22f, 0.2f, 0.95f);
        public static readonly Color Green = new Color(0.2f, 0.66f, 0.32f, 0.95f);
        public static readonly Color Dark = new Color(0.06f, 0.08f, 0.12f, 0.82f);
        public static readonly Color Grey = new Color(0.4f, 0.42f, 0.46f, 0.9f);

        public static Canvas Canvas(string name, int order = 10)
        {
            EnsureEventSystem();
            var go = new GameObject(name);
            var c = go.AddComponent<Canvas>();
            c.renderMode = RenderMode.ScreenSpaceOverlay;
            c.sortingOrder = order;
            var s = go.AddComponent<CanvasScaler>();
            s.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            s.referenceResolution = new Vector2(1920, 1080);
            s.matchWidthOrHeight = 0.5f;
            go.AddComponent<GraphicRaycaster>();
            return c;
        }

        public static void EnsureEventSystem()
        {
            if (EventSystem.current != null || UnityEngine.Object.FindAnyObjectByType<EventSystem>() != null) return;
            var es = new GameObject("EventSystem");
            es.AddComponent<EventSystem>();
            es.AddComponent<UnityEngine.InputSystem.UI.InputSystemUIInputModule>();
        }

        /// anchor = (x,y) in 0..1 of the parent, pivot same; pos = offset in reference pixels.
        public static RectTransform Rect(Transform parent, string name, Vector2 anchor, Vector2 size, Vector2 pos)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            var rt = (RectTransform)go.transform;
            rt.anchorMin = rt.anchorMax = rt.pivot = anchor;
            rt.sizeDelta = size;
            rt.anchoredPosition = pos;
            return rt;
        }

        public static Image Panel(Transform parent, string name, Vector2 anchor, Vector2 size, Vector2 pos, Color color)
        {
            var rt = Rect(parent, name, anchor, size, pos);
            var img = rt.gameObject.AddComponent<Image>();
            img.color = color;
            return img;
        }

        public static Image FullScreen(Transform parent, string name, Color color)
        {
            var img = Panel(parent, name, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, color);
            var rt = img.rectTransform;
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one; rt.sizeDelta = Vector2.zero;
            return img;
        }

        public static Text Label(Transform parent, string text, int size, Vector2 anchor, Vector2 box, Vector2 pos,
                                 TextAnchor align = TextAnchor.MiddleCenter, Color? color = null)
        {
            var rt = Rect(parent, "Label", anchor, box, pos);
            var t = rt.gameObject.AddComponent<Text>();
            t.font = Font;
            t.fontSize = size;
            t.alignment = align;
            t.color = color ?? Color.white;
            t.text = text;
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            t.raycastTarget = false;
            var sh = rt.gameObject.AddComponent<Shadow>();
            sh.effectColor = new Color(0, 0, 0, 0.6f);
            sh.effectDistance = new Vector2(2, -2);
            return t;
        }

        public static Button Button(Transform parent, string text, Vector2 anchor, Vector2 size, Vector2 pos, Color color, Action onClick, int fontSize = 36)
        {
            var img = Panel(parent, "Btn_" + text, anchor, size, pos, color);
            var b = img.gameObject.AddComponent<Button>();
            var cb = b.colors;
            cb.highlightedColor = new Color(1, 1, 1, 0.9f);
            cb.pressedColor = new Color(0.75f, 0.75f, 0.75f, 1f);
            cb.disabledColor = new Color(0.5f, 0.5f, 0.5f, 0.6f);
            b.colors = cb;
            var t = Label(img.transform, text, fontSize, new Vector2(0.5f, 0.5f), size - new Vector2(16, 8), Vector2.zero);
            t.name = "Text";
            if (onClick != null) b.onClick.AddListener(() => onClick());
            return b;
        }

        public static void SetButtonText(Button b, string text)
        {
            var t = b.GetComponentInChildren<Text>();
            if (t != null) t.text = text;
        }

        /// Horizontal fill bar; returns the fill image (set fillAmount).
        public static Image Bar(Transform parent, string name, Vector2 anchor, Vector2 size, Vector2 pos, Color fill)
        {
            var bg = Panel(parent, name, anchor, size, pos, new Color(0, 0, 0, 0.6f));
            var f = Panel(bg.transform, "Fill", new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.zero, fill);
            var rt = f.rectTransform;
            rt.anchorMin = new Vector2(0, 0); rt.anchorMax = new Vector2(1, 1);
            rt.offsetMin = new Vector2(4, 4); rt.offsetMax = new Vector2(-4, -4);
            f.sprite = WhiteSprite();
            f.type = Image.Type.Filled;
            f.fillMethod = Image.FillMethod.Horizontal;
            f.fillAmount = 1f;
            return f;
        }

        static Sprite _white;
        public static Sprite WhiteSprite()
        {
            if (_white != null) return _white;
            var tex = Texture2D.whiteTexture;
            _white = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f));
            return _white;
        }

        /// Small transient message at the top of the screen.
        public static void Toast(Canvas canvas, string msg, float seconds = 2.5f, Color? color = null)
        {
            if (canvas == null) return;
            var p = Panel(canvas.transform, "Toast", new Vector2(0.5f, 1f), new Vector2(1100, 90), new Vector2(0, -150), color ?? Dark);
            Label(p.transform, msg, 34, new Vector2(0.5f, 0.5f), new Vector2(1060, 84), Vector2.zero);
            UnityEngine.Object.Destroy(p.gameObject, seconds);
        }
    }
}
