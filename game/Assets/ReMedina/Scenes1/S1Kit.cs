// ReMedina — small UI/visual helpers shared by the S1–S3 and worker-mode scenes (on top of Core UiKit).
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes1
{
    public static class S1Kit
    {
        public static readonly Color Teal = new Color(0.05f, 0.45f, 0.42f, 0.96f);
        public static readonly Color Saffron = new Color(0.86f, 0.55f, 0.10f, 0.96f);
        public static readonly Color Blue = new Color(0.12f, 0.33f, 0.62f, 0.96f);
        public static readonly Color Card = new Color(0.06f, 0.08f, 0.10f, 0.82f);
        public static readonly Color Green = new Color(0.30f, 0.80f, 0.40f);

        /// <summary>Big title with outline + shadow so it reads on any background.</summary>
        public static Text Title(Transform parent, string text, int size, Vector2 anchor, Vector2 pos, Vector2 boxSize, Color? color = null)
        {
            var t = UiKit.Label(parent, text, size, TextAnchor.MiddleCenter, color ?? Color.white);
            t.fontStyle = FontStyle.Bold;
            UiKit.Place(t.rectTransform, anchor, pos, boxSize);
            var o = t.gameObject.AddComponent<Outline>();
            o.effectColor = new Color(0, 0, 0, 0.85f); o.effectDistance = new Vector2(3, -3);
            var s = t.gameObject.AddComponent<Shadow>();
            s.effectColor = new Color(0, 0, 0, 0.6f); s.effectDistance = new Vector2(6, -8);
            return t;
        }

        public static Image Box(Transform parent, Color color, Vector2 anchor, Vector2 pos, Vector2 size, string name = "Box")
        {
            var img = UiKit.Panel(parent, color, name);
            UiKit.Place(img.rectTransform, anchor, pos, size);
            return img;
        }

        /// <summary>Card button: big title + subtitle, whole card clickable.</summary>
        public static Button CardButton(Transform parent, string title, string subtitle, Color bg, Vector2 anchor, Vector2 pos, Vector2 size, Action onClick)
        {
            var b = UiKit.Button(parent, "", onClick, anchor, pos, size, bg);
            b.name = "Card_" + title;
            var tt = UiKit.Label(b.transform, title, 64, TextAnchor.MiddleCenter, Color.white);
            tt.fontStyle = FontStyle.Bold;
            tt.rectTransform.anchorMin = new Vector2(0, 0.45f); tt.rectTransform.anchorMax = new Vector2(1, 1);
            tt.rectTransform.offsetMin = new Vector2(16, 0); tt.rectTransform.offsetMax = new Vector2(-16, -10);
            tt.gameObject.AddComponent<Shadow>().effectColor = new Color(0, 0, 0, 0.5f);
            var st = UiKit.Label(b.transform, subtitle, 32, TextAnchor.UpperCenter, new Color(1, 1, 1, 0.92f));
            st.rectTransform.anchorMin = new Vector2(0, 0); st.rectTransform.anchorMax = new Vector2(1, 0.45f);
            st.rectTransform.offsetMin = new Vector2(24, 12); st.rectTransform.offsetMax = new Vector2(-24, -4);
            return b;
        }

        /// <summary>Background image filling the screen while keeping aspect (envelope).</summary>
        public static RawImage Background(Transform parent, Texture tex)
        {
            var go = new GameObject("Background", typeof(RectTransform), typeof(RawImage), typeof(AspectRatioFitter));
            go.transform.SetParent(parent, false);
            var img = go.GetComponent<RawImage>();
            img.texture = tex; img.raycastTarget = false;
            var f = go.GetComponent<AspectRatioFitter>();
            f.aspectMode = AspectRatioFitter.AspectMode.EnvelopeParent;
            f.aspectRatio = tex != null && tex.height > 0 ? (float)tex.width / tex.height : 16f / 9f;
            UiKit.Stretch((RectTransform)go.transform);
            return img;
        }

        /// <summary>Little "pop" scale animation (unscaled time).</summary>
        public static IEnumerator Pop(Transform t, float dur = 0.35f, float from = 0.6f)
        {
            if (t == null) yield break;
            float e = 0;
            while (e < dur && t != null)
            {
                e += Time.unscaledDeltaTime;
                float k = e / dur;
                t.localScale = Vector3.one * Mathf.Lerp(from, 1f, Mathf.SmoothStep(0, 1, k)) * (1f + 0.12f * Mathf.Sin(k * Mathf.PI));
                yield return null;
            }
            if (t != null) t.localScale = Vector3.one;
        }

        public static IEnumerator FadeGraphic(Graphic g, float from, float to, float dur)
        {
            if (g == null) yield break;
            float e = 0; var c = g.color;
            while (e < dur && g != null)
            {
                e += Time.unscaledDeltaTime;
                c.a = Mathf.Lerp(from, to, e / dur); g.color = c;
                yield return null;
            }
            if (g != null) { c.a = to; g.color = c; }
        }

        /// <summary>Instantiates a prefab with its scripts disabled before Awake (holder inactive), removing behaviours of the given types.</summary>
        public static GameObject InstantiateVisual(GameObject prefab, Transform parent, Vector3 localPos, Quaternion localRot, params Type[] stripTypes)
        {
            if (prefab == null) return null;
            var holder = new GameObject("_holder");
            holder.SetActive(false);
            var go = UnityEngine.Object.Instantiate(prefab, holder.transform);
            foreach (var type in stripTypes)
                foreach (var c in go.GetComponentsInChildren(type, true))
                    UnityEngine.Object.DestroyImmediate(c);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localRotation = localRot;
            UnityEngine.Object.Destroy(holder);
            go.SetActive(true);
            return go;
        }

        public static string MaterialLabel(string m)
        {
            switch (m)
            {
                case "pet": return "Plastic (PET)";
                case "can": return "Aluminium can";
                case "cardboard": return "Cardboard / paper";
                case "glass": return "Glass";
                case "organic": return "Organic";
                default: return m;
            }
        }

        public static string PollueurName(string m)
        {
            switch (m)
            {
                case "pet": return "Plastikor";
                case "can": return "Canetor";
                case "cardboard": return "Kartonix";
                case "glass": return "Verrax";
                case "organic": return "Organox";
                default: return "Plastikor";
            }
        }

        public static Color BinColor(string m)
        {
            switch (m)
            {
                // same scheme as Amal's sorting bins: blue PET, yellow can, green glass, orange cardboard, brown compost
                case "pet": return new Color(0.13f, 0.42f, 0.78f);
                case "can": return new Color(0.85f, 0.68f, 0.08f);
                case "glass": return new Color(0.18f, 0.60f, 0.28f);
                case "cardboard": return new Color(0.88f, 0.45f, 0.10f);
                case "organic": return new Color(0.45f, 0.30f, 0.18f);
                default: return Color.gray;
            }
        }

        public static readonly string[] Materials = { "pet", "can", "glass", "cardboard", "organic" };
    }
}
