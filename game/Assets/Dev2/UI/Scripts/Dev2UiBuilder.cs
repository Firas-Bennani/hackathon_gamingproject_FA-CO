using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UI;
using Unity.Scripting.LifecycleManagement;

namespace ReLoopTN.Dev2
{
    /// <summary>
    /// AAA RPG / Tactical Showcase uGUI Factory matching ReLoop TN's hero & character UI references:
    /// - Smoked charcoal/slate translucent cards with thin metallic gold or tactical cyan hairline frames
    /// - Chamfered octagonal plates (SELECT emerald, BACK burnt bronze, tactical slate)
    /// - Clean slim horizontal stat bars (STAT === VALUE), sharp square grid slots, hollow gold rings
    /// </summary>
    [AutoStaticsCleanup]
    public static partial class Dev2UiBuilder
    {
        private static Font _cachedFont;
        private static Sprite _chamferCardSprite;
        private static Sprite _chamferButtonSprite;
        private static Sprite _squareSlotSprite;
        private static Sprite _barFillSprite;
        private static Sprite _circleSprite;
        private static Sprite _circleRingSprite;

        // Reference Palette (AAA Dark Hero Showcase + Tactical Cyber-Medina Trim)
        public static readonly Color MedinaNavyCard = new Color(0.055f, 0.068f, 0.098f, 0.84f);
        public static readonly Color MedinaTealCard = new Color(0.075f, 0.095f, 0.135f, 0.88f);
        public static readonly Color MedinaGoldAccent = new Color(0.88f, 0.72f, 0.36f, 1f);
        public static readonly Color MedinaBlueAccent = new Color(0.14f, 0.44f, 0.62f, 0.94f);
        public static readonly Color MedinaEcoGreen = new Color(0.14f, 0.42f, 0.26f, 0.96f);   // SELECT emerald
        public static readonly Color MedinaTerracotta = new Color(0.46f, 0.24f, 0.10f, 0.96f); // BACK bronze
        public static readonly Color MedinaCreamText = new Color(0.95f, 0.94f, 0.90f, 1f);
        public static readonly Color StatLimeBar = new Color(0.56f, 0.86f, 0.28f, 1f);
        public static readonly Color StatCyanBar = new Color(0.16f, 0.86f, 0.70f, 1f);
        public static readonly Color GoldRimColor = new Color(0.82f, 0.66f, 0.34f, 0.75f);
        public static readonly Color CyanRimColor = new Color(0.32f, 0.86f, 0.74f, 0.68f);

        public static Font DefaultFont => _cachedFont != null ? _cachedFont : (_cachedFont = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"));
        public static Sprite RoundedCardSprite => _chamferCardSprite ??= CreateChamferedSprite(64, 6f, 1.5f);
        public static Sprite FramedPanelSprite => RoundedCardSprite;
        public static Sprite PillButtonSprite => _chamferButtonSprite ??= CreateChamferedSprite(64, 7f, 2.0f);
        public static Sprite ArcadeButtonSprite => PillButtonSprite;
        public static Sprite SquareSlotSprite => _squareSlotSprite ??= CreateChamferedSprite(48, 1.5f, 2.0f);
        public static Sprite BarFillSprite => _barFillSprite ??= CreateChamferedSprite(32, 1f, 0f);
        public static Sprite CircleSprite => _circleSprite ??= CreateCircleSprite(96, false);
        public static Sprite CircleRingSprite => _circleRingSprite ??= CreateCircleSprite(96, true);

        private static Sprite CreateChamferedSprite(int size, float chamferPx, float rimWidthPx)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            float half = size * 0.5f;
            float maxExtent = half - 0.5f;
            float chamferLimit = maxExtent * 2f - chamferPx;

            var pixels = new Color32[size * size];
            for (int y = 0; y < size; y++)
            {
                float ny = (float)y / (size - 1);
                float ay = Mathf.Abs((y + 0.5f) - half);
                for (int x = 0; x < size; x++)
                {
                    float ax = Mathf.Abs((x + 0.5f) - half);
                    // Octagonal chamfered SDF: max(|x|, |y|) and (|x| + |y|) diagonal corner cut
                    float boxDist = Mathf.Max(ax, ay) - maxExtent;
                    float diagDist = (ax + ay - chamferLimit) * 0.7071f;
                    float dist = Mathf.Max(boxDist, diagDist);
                    float alpha = Mathf.Clamp01(0.5f - dist);

                    float shade = Mathf.Lerp(0.88f, 1.08f, ny);
                    if (rimWidthPx > 0.1f && dist > -rimWidthPx && dist <= 0.3f)
                        shade = 1.24f; // subtle metallic inner rim

                    byte v = (byte)Mathf.Clamp(Mathf.RoundToInt(225f * shade), 0, 255);
                    byte a = (byte)Mathf.RoundToInt(alpha * 255f);
                    pixels[y * size + x] = new Color32(v, v, v, a);
                }
            }
            tex.SetPixels32(pixels);
            tex.Apply();

            int b = Mathf.Clamp(Mathf.RoundToInt(chamferPx + 4f), 6, size / 2 - 2);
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
            float innerR = outerR - 3.6f; // sleek thin ring matching Image 1 right slots

            var pixels = new Color32[size * size];
            for (int y = 0; y < size; y++)
            {
                float ny = (float)y / (size - 1);
                for (int x = 0; x < size; x++)
                {
                    float d = Vector2.Distance(new Vector2(x + 0.5f, y + 0.5f), new Vector2(half, half));
                    float alpha = ringOnly
                        ? Mathf.Clamp01(0.5f - (d - outerR)) * Mathf.Clamp01(0.5f + (d - innerR))
                        : Mathf.Clamp01(0.5f - (d - outerR));
                    float gloss = ringOnly ? 1f : Mathf.Lerp(0.88f, 1.08f, ny);
                    byte v = (byte)Mathf.Clamp(Mathf.RoundToInt(245f * gloss), 0, 255);
                    byte a = (byte)Mathf.RoundToInt(alpha * 255f);
                    pixels[y * size + x] = new Color32(v, v, v, a);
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

            Color styledColor = color;
            if (color.a > 0.65f && color.r < 0.14f && color.g < 0.14f && color.b < 0.18f)
                styledColor = new Color(0.055f, 0.068f, 0.098f, Mathf.Min(color.a, 0.88f));

            img.color = styledColor;
            if (rounded)
            {
                img.sprite = RoundedCardSprite;
                img.type = Image.Type.Sliced;
            }
            if (withBorder)
            {
                var outline = go.AddComponent<Outline>();
                outline.effectColor = new Color(0.82f, 0.66f, 0.34f, 0.42f); // sleek 1.4px warm metallic hairline
                outline.effectDistance = new Vector2(1.3f, -1.3f);

                var sh = go.AddComponent<Shadow>();
                sh.effectColor = new Color(0f, 0f, 0f, 0.55f);
                sh.effectDistance = new Vector2(0f, -3f);
            }
            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
            return go;
        }

        public static GameObject CreateHeaderRibbon(Transform parent, string title, Color bgColor, Color textColor, float height = 40f, int fontSize = 18)
        {
            var ribbon = CreatePanel(parent, "HeaderRibbon", new Vector2(0, 1), new Vector2(1, 1), new Vector2(0.5f, 1), Vector2.zero, new Vector2(0, height), new Color(bgColor.r * 0.45f, bgColor.g * 0.45f, bgColor.b * 0.55f, 0.92f), true, true);
            var rrt = ribbon.GetComponent<RectTransform>();
            rrt.offsetMin = new Vector2(10, -height - 6);
            rrt.offsetMax = new Vector2(-10, -6);

            var outline = ribbon.GetComponent<Outline>();
            if (outline != null) outline.effectColor = new Color(bgColor.r, bgColor.g, bgColor.b, 0.85f);

            var txt = CreateText(ribbon.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(14, 2), new Vector2(-14, -2), textColor, title, true);
            txt.fontStyle = FontStyle.Bold;
            return ribbon;
        }

        public static GameObject CreateMedallion(Transform parent, string shortCode, Color bgColor, Color ringColor, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, float diameter = 46f, int fontSize = 14)
        {
            var med = CreatePanel(parent, "Medallion_" + shortCode, anchorMin, anchorMax, pivot, pos, new Vector2(diameter, diameter), new Color(0.05f, 0.06f, 0.09f, 0.72f), false, false);
            var img = med.GetComponent<Image>();
            img.sprite = CircleSprite;
            img.type = Image.Type.Simple;

            var ringGo = new GameObject("GoldRing");
            ringGo.transform.SetParent(med.transform, false);
            var rImg = ringGo.AddComponent<Image>();
            rImg.sprite = CircleRingSprite;
            rImg.color = ringColor;
            rImg.raycastTarget = false;
            var rrt = rImg.rectTransform;
            rrt.anchorMin = Vector2.zero; rrt.anchorMax = Vector2.one;
            rrt.offsetMin = new Vector2(-1.5f, -1.5f); rrt.offsetMax = new Vector2(1.5f, 1.5f);

            if (!string.IsNullOrEmpty(shortCode))
            {
                var lbl = CreateText(med.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(4, 2), new Vector2(-4, -2), MedinaCreamText, shortCode, true);
                lbl.fontStyle = FontStyle.Bold;
            }
            return med;
        }

        /// <summary>
        /// Draws a crisp RPG stat row matching the reference images:
        /// LEFT_LABEL     [=======     ]     RIGHT_VALUE
        /// </summary>
        public static (Image fill, Text valText) CreateStatRow(Transform parent, string statName, float normalizedFill, string valueLabel, Color barColor, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax)
        {
            var row = new GameObject("StatRow_" + statName);
            row.transform.SetParent(parent, false);
            var rrt = row.AddComponent<RectTransform>();
            rrt.anchorMin = anchorMin; rrt.anchorMax = anchorMax;
            rrt.offsetMin = offsetMin; rrt.offsetMax = offsetMax;

            CreateText(row.transform, 12, TextAnchor.MiddleLeft, new Vector2(0, 0), new Vector2(0.42f, 1), Vector2.zero, Vector2.zero, new Color(0.84f, 0.84f, 0.82f), statName, true);

            var bg = CreatePanel(row.transform, "Track", new Vector2(0.42f, 0.5f), new Vector2(0.86f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(0, 6f), new Color(0.16f, 0.18f, 0.22f, 0.85f), false, false);
            var bgrt = bg.GetComponent<RectTransform>();
            bgrt.offsetMin = new Vector2(4, -3f); bgrt.offsetMax = new Vector2(-4, 3f);

            var fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(bg.transform, false);
            var fill = fillGo.AddComponent<Image>();
            fill.sprite = BarFillSprite;
            fill.type = Image.Type.Filled;
            fill.fillMethod = Image.FillMethod.Horizontal;
            fill.color = barColor;
            fill.fillAmount = Mathf.Clamp01(normalizedFill);
            var frt = fill.rectTransform;
            frt.anchorMin = Vector2.zero; frt.anchorMax = Vector2.one;
            frt.offsetMin = Vector2.zero; frt.offsetMax = Vector2.zero;

            var valTxt = CreateText(row.transform, 13, TextAnchor.MiddleRight, new Vector2(0.86f, 0), new Vector2(1, 1), Vector2.zero, Vector2.zero, MedinaCreamText, valueLabel, true);
            valTxt.fontStyle = FontStyle.Bold;
            return (fill, valTxt);
        }

        public static Text CreateText(Transform parent, int fontSize, TextAnchor alignment, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color color, string initialText = "", bool bestFit = false)
        {
            var go = new GameObject("Text");
            go.transform.SetParent(parent, false);
            var txt = go.AddComponent<Text>();
            txt.font = DefaultFont;
            txt.fontSize = fontSize;
            txt.alignment = alignment;
            txt.color = color;
            txt.text = initialText;
            if (bestFit)
            {
                txt.resizeTextForBestFit = true;
                txt.resizeTextMinSize = Mathf.Max(9, fontSize - 6);
                txt.resizeTextMaxSize = fontSize;
            }
            var sh = go.AddComponent<Shadow>();
            sh.effectColor = new Color(0f, 0f, 0f, 0.85f);
            sh.effectDistance = new Vector2(1.2f, -1.3f);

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

            // Map button tones cleanly to sleek chamfered RPG plate palette
            Color baseCol = new Color(bgColor.r * 0.72f, bgColor.g * 0.72f, bgColor.b * 0.72f, Mathf.Max(0.90f, bgColor.a));
            Color rimCol = new Color(Mathf.Min(1f, bgColor.r + 0.38f), Mathf.Min(1f, bgColor.g + 0.38f), Mathf.Min(1f, bgColor.b + 0.32f), 0.82f);
            img.color = baseCol;
            img.sprite = isPill ? PillButtonSprite : SquareSlotSprite;
            img.type = Image.Type.Sliced;

            var outline = go.AddComponent<Outline>();
            outline.effectColor = rimCol;
            outline.effectDistance = new Vector2(1.4f, -1.4f);

            var shadow = go.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.65f);
            shadow.effectDistance = new Vector2(0f, -3f);

            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;

            var btn = go.AddComponent<Button>();
            var colors = btn.colors;
            colors.highlightedColor = new Color(1.18f, 1.18f, 1.14f, 1f);
            colors.pressedColor = new Color(0.80f, 0.80f, 0.80f, 1f);
            btn.colors = colors;
            if (onClick != null) btn.onClick.AddListener(onClick);

            float padX = size.x < 48f ? 2f : 10f;
            var txt = CreateText(go.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(padX, 3), new Vector2(-padX, -2), MedinaCreamText, label, true);
            txt.fontStyle = FontStyle.Bold;
            return btn;
        }

        public static Button CreateCircleButton(Transform parent, string label, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, float diameter, Color bgColor, Color ringColor, UnityAction onClick, int fontSize = 16)
        {
            var go = new GameObject("CircleBtn_" + label);
            go.transform.SetParent(parent, false);
            var img = go.AddComponent<Image>();
            img.sprite = CircleSprite;
            img.color = new Color(bgColor.r * 0.78f, bgColor.g * 0.78f, bgColor.b * 0.78f, 0.94f);

            var ringGo = new GameObject("Ring");
            ringGo.transform.SetParent(go.transform, false);
            var ringImg = ringGo.AddComponent<Image>();
            ringImg.sprite = CircleRingSprite;
            ringImg.color = ringColor;
            ringImg.raycastTarget = false;
            var ringRt = ringImg.rectTransform;
            ringRt.anchorMin = Vector2.zero;
            ringRt.anchorMax = Vector2.one;
            ringRt.offsetMin = new Vector2(-2f, -2f);
            ringRt.offsetMax = new Vector2(2f, 2f);

            var shadow = go.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.65f);
            shadow.effectDistance = new Vector2(0f, -3f);

            var rt = img.rectTransform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = pivot;
            rt.anchoredPosition = pos;
            rt.sizeDelta = new Vector2(diameter, diameter);

            var btn = go.AddComponent<Button>();
            if (onClick != null) btn.onClick.AddListener(onClick);

            var txt = CreateText(go.transform, fontSize, TextAnchor.MiddleCenter, Vector2.zero, Vector2.one, new Vector2(6, 6), new Vector2(-6, -6), MedinaCreamText, label, true);
            txt.fontStyle = FontStyle.Bold;
            return btn;
        }

        public static Image CreateProgressBar(Transform parent, string name, Vector2 anchorMin, Vector2 anchorMax, Vector2 pivot, Vector2 pos, Vector2 size, Color bgColor, Color fillColor)
        {
            var bg = CreatePanel(parent, name, anchorMin, anchorMax, pivot, pos, size, new Color(0.12f, 0.14f, 0.18f, 0.90f), true, false);
            var fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(bg.transform, false);
            var fill = fillGo.AddComponent<Image>();
            fill.sprite = BarFillSprite;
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
