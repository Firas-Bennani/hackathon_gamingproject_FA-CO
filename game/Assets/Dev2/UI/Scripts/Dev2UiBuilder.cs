using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UI;
using Unity.Scripting.LifecycleManagement;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// Shared modern uGUI factory featuring procedurally anti-aliased 9-slice rounded pills,
    /// glassmorphic cards, glossy buttons, and crisp mobile-ready typography.
    /// </summary>
    [AutoStaticsCleanup]
    public static partial class Dev2UiBuilder
    {
        private static Font _cachedFont;
        private static Sprite _roundedCardSprite;
        private static Sprite _pillButtonSprite;
        private static Sprite _circleSprite;
        private static Sprite _circleRingSprite;

        public static Font DefaultFont
        {
            get
            {
                if (_cachedFont == null)
                    _cachedFont = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
                return _cachedFont;
            }
        }

        public static Sprite RoundedCardSprite
        {
            get
            {
                if (_roundedCardSprite == null)
                    _roundedCardSprite = CreateRoundedRectSprite(64, 16f, true);
                return _roundedCardSprite;
            }
        }

        public static Sprite PillButtonSprite
        {
            get
            {
                if (_pillButtonSprite == null)
                    _pillButtonSprite = CreateRoundedRectSprite(64, 29f, true);
                return _pillButtonSprite;
            }
        }

        public static Sprite CircleSprite
        {
            get
            {
                if (_circleSprite == null)
                    _circleSprite = CreateCircleSprite(96, false);
                return _circleSprite;
            }
        }

        public static Sprite CircleRingSprite
        {
            get
            {
                if (_circleRingSprite == null)
                    _circleRingSprite = CreateCircleSprite(96, true);
                return _circleRingSprite;
            }
        }

        private static Sprite CreateRoundedRectSprite(int size, float cornerRadius, bool subtleGloss)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            float half = size * 0.5f;
            float r = Mathf.Clamp(cornerRadius, 2f, half - 1f);
            float innerHalf = half - r - 0.5f;

            var pixels = new Color32[size * size];
            for (int y = 0; y < size; y++)
            {
                float ny = (float)y / (size - 1);
                float dy = Mathf.Max(0f, Mathf.Abs((y + 0.5f) - half) - innerHalf);
                for (int x = 0; x < size; x++)
                {
                    float dx = Mathf.Max(0f, Mathf.Abs((x + 0.5f) - half) - innerHalf);
                    float dist = Mathf.Sqrt(dx * dx + dy * dy) - r;
                    float alpha = Mathf.Clamp01(0.5f - dist);
                    float shade = 1f;
                    if (subtleGloss)
                    {
                        float topHighlight = ny > 0.52f ? (ny - 0.52f) * 0.22f : 0f;
                        float bottomShade = ny < 0.35f ? (0.35f - ny) * 0.24f : 0f;
                        float rim = dist > -2.2f && dist < 0.2f ? 0.14f : 0f;
                        shade = Mathf.Clamp(0.95f + topHighlight - bottomShade + rim, 0.72f, 1.15f);
                    }
                    byte v = (byte)Mathf.Clamp(Mathf.RoundToInt(255f * Mathf.Min(1f, shade)), 0, 255);
                    byte a = (byte)Mathf.RoundToInt(alpha * 255f);
                    pixels[y * size + x] = new Color32(v, v, v, a);
                }
            }
            tex.SetPixels32(pixels);
            tex.Apply();

            int b = Mathf.Clamp(Mathf.RoundToInt(cornerRadius + 2f), 4, size / 2 - 2);
            return Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f, 0, SpriteMeshType.FullRect, new Vector4(b, b, b, b));
        }

        private static Sprite CreateCircleSprite(int size, bool ringOnly)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            float half = size * 0.5f;
            float outerR = half - 1.5f;
            float innerR = outerR - 6f;

            var pixels = new Color32[size * size];
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float d = Vector2.Distance(new Vector2(x + 0.5f, y + 0.5f), new Vector2(half, half));
                    float alpha = ringOnly
                        ? Mathf.Clamp01(0.5f - (d - outerR)) * Mathf.Clamp01(0.5f + (d - innerR))
                        : Mathf.Clamp01(0.5f - (d - outerR));
                    byte a = (byte)Mathf.RoundToInt(alpha * 255f);
                    pixels[y * size + x] = new Color32(255, 255, 255, a);
                }
            }
            tex.SetPixels32(pixels);
            tex.Apply();
            return Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
        }

        public static GameObject CreatePanel(Transform parent, string name, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, Vector2 size, Color color, bool withBorder = true, bool rounded = true)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var img = go.AddComponent<Image>();
            img.color = color;
            if (rounded)
            {
                img.sprite = RoundedCardSprite;
                img.type = Image.Type.Sliced;
            }
            if (withBorder)
            {
                var outline = go.AddComponent<Outline>();
                outline.effectColor = new Color(0.85f, 0.96f, 1f, 0.22f);
                outline.effectDistance = new Vector2(1.4f, -1.4f);
            }
            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
            return go;
        }

        public static Text CreateText(Transform parent, int fontSize, TextAnchor alignment, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color color, string initialText = "")
        {
            var go = new GameObject("Text");
            go.transform.SetParent(parent, false);
            var txt = go.AddComponent<Text>();
            txt.font = DefaultFont;
            txt.fontSize = fontSize;
            txt.alignment = alignment;
            txt.color = color;
            txt.text = initialText;
            var sh = go.AddComponent<Shadow>();
            sh.effectColor = new Color(0f, 0f, 0f, 0.78f);
            sh.effectDistance = new Vector2(1.5f, -1.5f);

            var rt = txt.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            return txt;
        }

        public static Button CreateButton(Transform parent, string label, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, Vector2 size, Color bgColor, UnityAction onClick, int fontSize = 18, bool isPill = true)
        {
            var go = new GameObject("Btn_" + label);
            go.transform.SetParent(parent, false);
            var img = go.AddComponent<Image>();
            img.color = bgColor;
            img.sprite = isPill ? PillButtonSprite : RoundedCardSprite;
            img.type = Image.Type.Sliced;

            var outline = go.AddComponent<Outline>();
            outline.effectColor = new Color(1f, 1f, 1f, 0.38f);
            outline.effectDistance = new Vector2(1.6f, -1.6f);

            var shadow = go.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.55f);
            shadow.effectDistance = new Vector2(0f, -3.5f);

            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;

            var btn = go.AddComponent<Button>();
            var colors = btn.colors;
            colors.highlightedColor = new Color(1.08f, 1.08f, 1.08f, 1f);
            colors.pressedColor = new Color(0.84f, 0.84f, 0.84f, 1f);
            btn.colors = colors;
            if (onClick != null) btn.onClick.AddListener(onClick);

            float padX = size.x < 48f ? 2f : 10f;
            var txt = CreateText(go.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(padX, 2), new Vector2(-padX, -2), Color.white, label);
            txt.fontStyle = FontStyle.Bold;
            return btn;
        }

        public static Button CreateCircleButton(Transform parent, string label, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, float diameter, Color bgColor, Color ringColor, UnityAction onClick, int fontSize = 16)
        {
            var go = new GameObject("CircleBtn_" + label);
            go.transform.SetParent(parent, false);
            var img = go.AddComponent<Image>();
            img.sprite = CircleSprite;
            img.color = bgColor;

            var ringGo = new GameObject("Ring");
            ringGo.transform.SetParent(go.transform, false);
            var ringImg = ringGo.AddComponent<Image>();
            ringImg.sprite = CircleRingSprite;
            ringImg.color = ringColor;
            ringImg.raycastTarget = false;
            var ringRt = ringImg.rectTransform;
            ringRt.anchorMin = Vector2.zero;
            ringRt.anchorMax = Vector2.one;
            ringRt.offsetMin = new Vector2(-3, -3);
            ringRt.offsetMax = new Vector2(3, 3);

            var shadow = go.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.6f);
            shadow.effectDistance = new Vector2(0f, -3f);

            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = new Vector2(diameter, diameter);

            var btn = go.AddComponent<Button>();
            if (onClick != null) btn.onClick.AddListener(onClick);

            var txt = CreateText(go.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(6, 6), new Vector2(-6, -6), Color.white, label);
            txt.fontStyle = FontStyle.Bold;
            return btn;
        }

        public static Image CreateProgressBar(Transform parent, string name, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, Vector2 size, Color bgColor, Color fillColor)
        {
            var bg = CreatePanel(parent, name, anchorMin, anchorMax, pivot, pos, size, bgColor, true, true);
            var fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(bg.transform, false);
            var fill = fillGo.AddComponent<Image>();
            fill.sprite = PillButtonSprite;
            fill.type = Image.Type.Filled;
            fill.fillMethod = Image.FillMethod.Horizontal;
            fill.color = fillColor;
            var frt = fill.rectTransform;
            frt.anchorMin = Vector2.zero;
            frt.anchorMax = Vector2.one;
            frt.offsetMin = new Vector2(2, 2);
            frt.offsetMax = new Vector2(-2, -2);
            return fill;
        }
    }
}
