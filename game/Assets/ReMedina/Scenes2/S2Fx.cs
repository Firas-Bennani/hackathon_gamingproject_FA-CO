// ReMedina — small procedural effects for S4–S7: floating damage text, materials, thrown globs, birds, bird song
using UnityEngine;

namespace ReMedina.Scenes2
{
    public static class S2Fx
    {
        public static Material TransparentMat(Color c)
        {
            var sh = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color");
            var m = new Material(sh);
            if (m.HasProperty("_Surface"))
            {
                m.SetFloat("_Surface", 1f); // transparent
                m.SetFloat("_Blend", 0f);
                m.SetOverrideTag("RenderType", "Transparent");
                m.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
                m.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
                m.SetInt("_ZWrite", 0);
                m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                m.renderQueue = 3000;
            }
            m.color = c;
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            return m;
        }

        public static Material LitMat(Color c)
        {
            var sh = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            var m = new Material(sh);
            m.color = c;
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            return m;
        }

        public static void Popup(Vector3 pos, string text, Color color, float life = 1.1f)
        {
            var go = new GameObject("Popup");
            go.transform.position = pos;
            var tm = go.AddComponent<TextMesh>();
            tm.text = text;
            tm.font = S2Ui.Font;
            go.GetComponent<MeshRenderer>().sharedMaterial = S2Ui.Font.material;
            tm.fontSize = 64;
            tm.characterSize = 0.028f;
            tm.anchor = TextAnchor.MiddleCenter;
            tm.color = color;
            go.AddComponent<FloatUp>().Life = life;
        }

        public class FloatUp : MonoBehaviour
        {
            public float Life = 1f;
            float _t;
            TextMesh _tm;
            void Start() { _tm = GetComponent<TextMesh>(); }
            void Update()
            {
                _t += Time.deltaTime;
                transform.position += Vector3.up * Time.deltaTime * 1.2f;
                var cam = Camera.main;
                if (cam != null) transform.rotation = Quaternion.LookRotation(transform.position - cam.transform.position);
                if (_tm != null) { var c = _tm.color; c.a = 1f - _t / Life; _tm.color = c; }
                if (_t >= Life) Destroy(gameObject);
            }
        }

        // ---------- bird song (procedural so it works without audio assets) ----------
        static AudioClip _chirps;
        public static AudioClip BirdSong()
        {
            if (_chirps != null) return _chirps;
            int rate = 22050; float len = 6f;
            var data = new float[(int)(rate * len)];
            var rnd = new System.Random(7);
            float t0 = 0.2f;
            while (t0 < len - 0.5f)
            {
                int notes = rnd.Next(2, 6);
                float f0 = 2600f + (float)rnd.NextDouble() * 1800f;
                for (int n = 0; n < notes; n++)
                {
                    float dur = 0.05f + (float)rnd.NextDouble() * 0.07f;
                    float sweep = (float)(rnd.NextDouble() * 2 - 1) * 1400f;
                    int s0 = (int)(t0 * rate), s1 = Mathf.Min(data.Length, (int)((t0 + dur) * rate));
                    double ph = 0;
                    for (int i = s0; i < s1; i++)
                    {
                        float u = (i - s0) / (float)(s1 - s0);
                        float f = f0 + sweep * u + Mathf.Sin(u * 40f) * 120f;
                        ph += 2 * Mathf.PI * f / rate;
                        float env = Mathf.Sin(u * Mathf.PI);
                        data[i] += (float)System.Math.Sin(ph) * env * 0.22f;
                    }
                    t0 += dur + 0.03f;
                }
                t0 += 0.25f + (float)rnd.NextDouble() * 0.9f;
            }
            _chirps = AudioClip.Create("BirdSong", data.Length, 1, rate, false);
            _chirps.SetData(data, 0);
            return _chirps;
        }

        public static AudioSource PlayLoop(GameObject host, AudioClip clip, float volume)
        {
            var a = host.AddComponent<AudioSource>();
            a.clip = clip; a.loop = true; a.volume = volume; a.spatialBlend = 0f;
            a.Play();
            return a;
        }

        // ---------- simple flapping birds ----------
        public static GameObject Bird(Vector3 center, float radius, float height, float speed, float phase)
        {
            var root = new GameObject("Bird");
            var mat = LitMat(new Color(0.15f, 0.15f, 0.18f));
            var body = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            Object.Destroy(body.GetComponent<Collider>());
            body.transform.SetParent(root.transform, false);
            body.transform.localScale = new Vector3(0.12f, 0.16f, 0.12f);
            body.transform.localRotation = Quaternion.Euler(90, 0, 0);
            body.GetComponent<Renderer>().sharedMaterial = mat;
            for (int s = -1; s <= 1; s += 2)
            {
                var pivot = new GameObject(s < 0 ? "WingL" : "WingR").transform;
                pivot.SetParent(root.transform, false);
                var w = GameObject.CreatePrimitive(PrimitiveType.Cube);
                Object.Destroy(w.GetComponent<Collider>());
                w.transform.SetParent(pivot, false);
                w.transform.localPosition = new Vector3(0.22f * s, 0, 0);
                w.transform.localScale = new Vector3(0.42f, 0.02f, 0.16f);
                w.GetComponent<Renderer>().sharedMaterial = mat;
            }
            var b = root.AddComponent<BirdFlight>();
            b.Center = center; b.Radius = radius; b.Height = height; b.Speed = speed; b.Phase = phase;
            return root;
        }

        public class BirdFlight : MonoBehaviour
        {
            public Vector3 Center; public float Radius = 10, Height = 12, Speed = 0.4f, Phase;
            Transform _l, _r;
            void Start() { _l = transform.Find("WingL"); _r = transform.Find("WingR"); }
            void Update()
            {
                float a = Phase + Time.time * Speed;
                var p = Center + new Vector3(Mathf.Cos(a) * Radius, Height + Mathf.Sin(a * 2.3f) * 0.8f, Mathf.Sin(a) * Radius);
                var next = Center + new Vector3(Mathf.Cos(a + 0.05f) * Radius, Height, Mathf.Sin(a + 0.05f) * Radius);
                transform.position = p;
                transform.rotation = Quaternion.LookRotation(next - p);
                float flap = Mathf.Sin(Time.time * 14f + Phase * 5f) * 35f;
                if (_l != null) _l.localRotation = Quaternion.Euler(0, 0, flap);
                if (_r != null) _r.localRotation = Quaternion.Euler(0, 0, -flap);
            }
        }
    }

    /// A glob of trash thrown at a position; damages the player if still close on landing.
    public class ThrownGlob : MonoBehaviour
    {
        public Vector3 From, To; public float Duration = 1.1f, Damage = 6f, Radius = 1.4f, Arc = 2.5f;
        public PlayerCombat Target; public string Source = "spirit";
        float _t;
        public static ThrownGlob Throw(Vector3 from, Vector3 to, PlayerCombat target, float dmg, Color col, float duration = 1.1f, float size = 0.45f)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            go.name = "TrashGlob";
            Object.Destroy(go.GetComponent<Collider>());
            go.transform.localScale = Vector3.one * size;
            go.GetComponent<Renderer>().sharedMaterial = S2Fx.LitMat(col);
            var g = go.AddComponent<ThrownGlob>();
            g.From = from; g.To = to; g.Target = target; g.Damage = dmg; g.Duration = duration;
            go.transform.position = from;
            return g;
        }
        void Update()
        {
            _t += Time.deltaTime / Duration;
            var p = Vector3.Lerp(From, To, _t); p.y += Mathf.Sin(Mathf.Clamp01(_t) * Mathf.PI) * Arc;
            transform.position = p;
            transform.Rotate(300 * Time.deltaTime, 200 * Time.deltaTime, 0);
            if (_t >= 1f)
            {
                ReLoopTN.Dev2.GameplayVfxSpawner.SpawnBurst(To, new Color(0.45f, 0.35f, 0.2f), 10, 2.5f, 0.12f);
                if (Target != null)
                {
                    var d = Target.transform.position - To; d.y = 0;
                    if (d.magnitude <= Radius) Target.TakeDamage(Damage, Source);
                }
                Destroy(gameObject);
            }
        }
    }
}
