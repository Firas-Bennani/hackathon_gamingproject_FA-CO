// ReMedina — S2_Intro: skippable ~26 s intro. Polluted medina fly-through (smoke, litter, dead fish, grey sky),
// citizen at home watching a <15 s ad on the phone, citizen stands up -> S3_Neighbourhood.
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes1
{
    public class IntroCinematic : MonoBehaviour
    {
        [SerializeField] private GameObject maleCitizenPrefab;
        [SerializeField] private GameObject femaleCitizenPrefab;
        [SerializeField] private GameObject[] litterPrefabs;
        [SerializeField] private GameObject fliesPrefab;
        [SerializeField] private Material smokeMaterial;
        [SerializeField] private Material[] roomMaterials; // 0 wall, 1 floor (optional)

        public const string AdSlogan = "You don't have to be a superhero to make a difference.\nJust an active, responsible citizen.";

        private Camera _cam;
        private Text _caption;
        private bool _skipped;
        private Canvas _canvas;
        private GameObject _phone;

        private void Start()
        {
            RM.Ensure();
            _cam = Camera.main;
            if (_cam == null) { var g = new GameObject("IntroCam"); _cam = g.AddComponent<Camera>(); g.tag = "MainCamera"; }
            // Kill any third-person camera driver on the main camera.
            foreach (var mb in _cam.GetComponents<MonoBehaviour>()) if (mb != null && mb.GetType().Name.Contains("Camera") && !(mb is IntroCinematic)) mb.enabled = false;
            _cam.fieldOfView = 55;

            _canvas = UiKit.Canvas("S2_UI", 20);
            _caption = UiKit.Label(_canvas.transform, "", 52, TextAnchor.MiddleCenter, Color.white);
            UiKit.Place(_caption.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 90), new Vector2(1700, 160));
            _caption.gameObject.AddComponent<Outline>().effectColor = new Color(0, 0, 0, 0.9f);
            var skip = UiKit.Button(_canvas.transform, "Skip >>", Skip, new Vector2(1f, 0f), new Vector2(-40, 40), new Vector2(300, 120), new Color(0, 0, 0, 0.55f));
            skip.name = "Btn_Skip";

            MakePolluted();
            StartCoroutine(Run());
        }

        private void Skip()
        {
            if (_skipped) return;
            _skipped = true;
            SceneFlow.Go(SceneFlow.S3);
        }

        // ---------------- polluted medina ----------------
        private Vector3 _spawn, _coast, _fish;

        private void MakePolluted()
        {
            var env = FindAnyObjectByType<ReLoopTN.Environment.MedinaEnvironmentController>();
            if (env != null) { env.SetRestorationProgress(0f); env.ApplyVisualState(0f); }

            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Exponential;
            RenderSettings.fogColor = new Color(0.58f, 0.58f, 0.56f);
            RenderSettings.fogDensity = 0.010f;
            RenderSettings.ambientLight = new Color(0.55f, 0.55f, 0.55f);
            foreach (var l in FindObjectsByType<Light>(FindObjectsSortMode.None))
                if (l.type == LightType.Directional) { l.color = new Color(0.72f, 0.70f, 0.66f); l.intensity *= 1.1f; }
            _cam.clearFlags = CameraClearFlags.SolidColor;
            _cam.backgroundColor = new Color(0.46f, 0.46f, 0.45f);

            var sp = GameObject.Find("PlayerSpawnPoint");
            _spawn = sp != null ? sp.transform.position : Vector3.zero;
            var fish = FindIncl("StrandedMarineSilhouette_0");
            var coast = FindIncl("PollutedCoastZone");
            foreach (var t in FindObjectsByType<Transform>(FindObjectsInactive.Include))
                if (t.name.StartsWith("StrandedMarineSilhouette") || t.name == "PollutedCoastZone" || t.name == "PollutedPropsRoot")
                    t.gameObject.SetActive(true);
            _fish = fish != null ? fish.transform.position : _spawn + new Vector3(0, 0, -40);
            _coast = coast != null ? coast.transform.position : _fish;

            // Litter piles + black smoke along the street and at the shore.
            var rnd = new System.Random(7);
            var spots = new List<Vector3>();
            for (int i = 0; i < 7; i++) spots.Add(_spawn + new Vector3((float)rnd.NextDouble() * 20 - 10, 0, (float)rnd.NextDouble() * 24 - 6));
            for (int i = 0; i < 4; i++) spots.Add(_fish + new Vector3((float)rnd.NextDouble() * 16 - 8, 0, -(float)rnd.NextDouble() * 10));
            foreach (var s in spots)
            {
                if (litterPrefabs != null && litterPrefabs.Length > 0)
                    for (int k = 0; k < 7; k++)
                    {
                        var p = litterPrefabs[rnd.Next(litterPrefabs.Length)];
                        if (p == null) continue;
                        var pos = Ground(s + new Vector3((float)rnd.NextDouble() * 3 - 1.5f, 0, (float)rnd.NextDouble() * 3 - 1.5f));
                        var go = Instantiate(p, pos, Quaternion.Euler(0, rnd.Next(360), rnd.Next(2) == 0 ? 90 : 0));
                        go.transform.localScale *= 2.5f;
                        foreach (var c in go.GetComponentsInChildren<Collider>()) c.enabled = false;
                    }
                if (fliesPrefab != null) Instantiate(fliesPrefab, Ground(s) + Vector3.up * 0.5f, Quaternion.identity);
            }
            for (int i = 0; i < spots.Count; i += 2) Smoke(Ground(spots[i]) + new Vector3(2, 0, 6));
            Smoke(_coast + new Vector3(6, 0, 4));
            Smoke(_spawn + new Vector3(-12, 6, 20));
            Smoke(_spawn + new Vector3(14, 7, 26));
        }

        private static GameObject FindIncl(string name)
        {
            foreach (var t in FindObjectsByType<Transform>(FindObjectsInactive.Include)) if (t.name == name) return t.gameObject;
            return null;
        }

        private static Vector3 Ground(Vector3 p)
        {
            if (Physics.Raycast(p + Vector3.up * 30, Vector3.down, out var hit, 60f, ~0, QueryTriggerInteraction.Ignore)) return hit.point;
            return new Vector3(p.x, 0.02f, p.z);
        }

        private void Smoke(Vector3 at)
        {
            var go = new GameObject("BlackSmoke");
            go.transform.position = at;
            go.transform.rotation = Quaternion.Euler(-90, 0, 0);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = 5; main.loop = true; main.prewarm = true;
            main.startLifetime = new ParticleSystem.MinMaxCurve(5f, 8f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(1.2f, 2.4f);
            main.startSize = new ParticleSystem.MinMaxCurve(2.5f, 5f);
            main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.08f, 0.08f, 0.08f, 0.6f), new Color(0.22f, 0.22f, 0.22f, 0.45f));
            main.startRotation = new ParticleSystem.MinMaxCurve(0, Mathf.PI * 2);
            main.maxParticles = 120;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var em = ps.emission; em.rateOverTime = 9;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 14; sh.radius = 0.8f;
            var sz = ps.sizeOverLifetime; sz.enabled = true; sz.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0, 0.6f, 1, 2.2f));
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                      new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, 0.15f), new GradientAlphaKey(0.6f, 0.6f), new GradientAlphaKey(0, 1) });
            col.color = g;
            var vel = ps.velocityOverLifetime; vel.enabled = true; vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(0.6f, 1.2f); vel.y = new ParticleSystem.MinMaxCurve(0f, 0f); vel.z = new ParticleSystem.MinMaxCurve(0.2f, 0.4f);
            var r = go.GetComponent<ParticleSystemRenderer>();
            if (smokeMaterial != null) r.sharedMaterial = smokeMaterial;
            ps.Play();
        }

        // ---------------- timeline ----------------
        private IEnumerator Run()
        {
            // A. Polluted medina fly-through (~10 s)
            // A1: above Bab Bhar square, smoke and litter; A2: the shore with the dead fish.
            StartCoroutine(Captions(new[] { "Tunis medina. Today.", "Black smoke. Litter in every street.", "Dead fish on the shore. A grey sky." }, 3.3f));
            yield return Fly(_spawn + new Vector3(-10, 16, -14), _spawn + new Vector3(0, 0, 6), _spawn + new Vector3(4, 6, -6), _spawn + new Vector3(0, 0, 14), 5.5f);
            if (_skipped) yield break;
            yield return ScreenFader.I.Fade(1f, 0.25f);
            Vector3 fishMid = _fish + new Vector3(7, 0, 1);
            _cam.transform.position = fishMid + new Vector3(-3, 5, -14);
            StartCoroutine(ScreenFader.I.Fade(0f, 0.3f));
            yield return Fly(fishMid + new Vector3(-3, 5, -14), fishMid, fishMid + new Vector3(1, 2.2f, -6), fishMid, 4.5f);
            if (_skipped) yield break;

            // B. At home, on the phone (ad < 15 s)
            yield return ScreenFader.I.Fade(1f, 0.4f);
            var citizen = BuildRoom(out Vector3 camPos, out Vector3 lookAt);
            _cam.clearFlags = CameraClearFlags.SolidColor;
            _cam.backgroundColor = new Color(0.15f, 0.12f, 0.1f);
            RenderSettings.fog = false;
            _cam.transform.position = camPos; _cam.transform.LookAt(lookAt);
            _caption.text = "Meanwhile, at home…";
            yield return ScreenFader.I.Fade(0f, 0.4f);
            yield return new WaitForSeconds(1.2f);
            _caption.text = "";
            yield return PlayAd(12f);
            if (_skipped) yield break;

            // C. The citizen stands up
            _caption.text = "Time to act.";
            if (citizen != null)
            {
                Vector3 from = citizen.transform.position, to = from + new Vector3(0, 0.45f, 0.35f);
                float t = 0;
                while (t < 1.4f && !_skipped)
                {
                    t += Time.deltaTime;
                    citizen.transform.position = Vector3.Lerp(from, to, Mathf.SmoothStep(0, 1, t / 1.4f));
                    _cam.transform.position = Vector3.Lerp(camPos, camPos + new Vector3(0, 0.3f, 0.6f), t / 1.4f);
                    yield return null;
                }
            }
            yield return new WaitForSeconds(1.2f);
            if (!_skipped) { _skipped = true; SceneFlow.Go(SceneFlow.S3); }
        }

        private IEnumerator Fly(Vector3 p0, Vector3 l0, Vector3 p1, Vector3 l1, float dur)
        {
            float t = 0;
            while (t < dur && !_skipped)
            {
                t += Time.deltaTime;
                float k = Mathf.SmoothStep(0, 1, t / dur);
                _cam.transform.position = Vector3.Lerp(p0, p1, k);
                _cam.transform.rotation = Quaternion.LookRotation(Vector3.Lerp(l0, l1, k) - _cam.transform.position);
                yield return null;
            }
        }

        private IEnumerator Captions(string[] lines, float each)
        {
            foreach (var l in lines)
            {
                if (_skipped) yield break;
                _caption.text = l;
                yield return S1Kit.FadeGraphic(_caption, 0, 1, 0.4f);
                yield return new WaitForSeconds(each - 0.4f);
            }
        }

        /// <summary>Small living room far from the medina: wall, window, sofa; the citizen sits (lowered behind the sofa front).</summary>
        private GameObject BuildRoom(out Vector3 camPos, out Vector3 lookAt)
        {
            var o = new Vector3(500, 0, 500);
            var room = new GameObject("Home");
            room.transform.position = o;
            Material wall = roomMaterials != null && roomMaterials.Length > 0 ? roomMaterials[0] : null;
            Material floor = roomMaterials != null && roomMaterials.Length > 1 ? roomMaterials[1] : null;
            Cube(room, "Floor", new Vector3(0, -0.05f, 0), new Vector3(8, 0.1f, 8), floor, new Color(0.55f, 0.38f, 0.25f));
            Cube(room, "BackWall", new Vector3(0, 1.75f, -2.2f), new Vector3(8, 3.5f, 0.2f), wall, new Color(0.93f, 0.89f, 0.80f));
            Cube(room, "SideWall", new Vector3(-3, 1.75f, 0), new Vector3(0.2f, 3.5f, 8), wall, new Color(0.90f, 0.86f, 0.78f));
            var win = Cube(room, "Window", new Vector3(1.6f, 1.9f, -2.08f), new Vector3(1.4f, 1.2f, 0.05f), null, new Color(0.55f, 0.58f, 0.6f));
            win.GetComponent<Renderer>().material.SetColor("_EmissionColor", new Color(0.4f, 0.4f, 0.4f));
            Cube(room, "WindowFrame", new Vector3(1.6f, 1.9f, -2.1f), new Vector3(1.6f, 1.4f, 0.04f), null, new Color(0.13f, 0.32f, 0.62f));
            Cube(room, "SofaSeat", new Vector3(0, 0.25f, -1.2f), new Vector3(2.4f, 0.5f, 1f), null, new Color(0.62f, 0.16f, 0.14f));
            Cube(room, "SofaBack", new Vector3(0, 0.75f, -1.65f), new Vector3(2.4f, 1f, 0.25f), null, new Color(0.55f, 0.13f, 0.12f));
            Cube(room, "SofaArmL", new Vector3(-1.25f, 0.5f, -1.2f), new Vector3(0.2f, 0.6f, 1f), null, new Color(0.55f, 0.13f, 0.12f));
            Cube(room, "SofaArmR", new Vector3(1.25f, 0.5f, -1.2f), new Vector3(0.2f, 0.6f, 1f), null, new Color(0.55f, 0.13f, 0.12f));
            Cube(room, "Rug", new Vector3(0, 0.01f, 0.3f), new Vector3(3, 0.02f, 2), null, new Color(0.10f, 0.40f, 0.45f));
            Cube(room, "Table", new Vector3(0, 0.22f, 0.4f), new Vector3(1.2f, 0.44f, 0.6f), null, new Color(0.35f, 0.22f, 0.12f));

            var lamp = new GameObject("Lamp").AddComponent<Light>();
            lamp.transform.position = o + new Vector3(0.5f, 2.6f, 1.2f);
            lamp.type = LightType.Point; lamp.range = 9; lamp.intensity = 3f; lamp.color = new Color(1f, 0.85f, 0.65f);
            var fill = new GameObject("Fill").AddComponent<Light>();
            fill.transform.position = o + new Vector3(-1.5f, 1.8f, 2.5f);
            fill.type = LightType.Point; fill.range = 8; fill.intensity = 1.5f;

            GameObject citizen = null;
            var prefab = RM.S.AvatarGender == "female" ? femaleCitizenPrefab : maleCitizenPrefab;
            if (prefab == null) prefab = femaleCitizenPrefab != null ? femaleCitizenPrefab : maleCitizenPrefab;
            if (prefab != null)
            {
                citizen = S1Kit.InstantiateVisual(prefab, room.transform, new Vector3(0, -0.42f, -1.05f), Quaternion.identity,
                    typeof(ReLoopTN.Dev2.CivilianNpcController), typeof(CharacterController), typeof(Rigidbody));
                citizen.name = "Citizen";
            }
            camPos = o + new Vector3(0.9f, 1.35f, 2.6f);
            lookAt = o + new Vector3(0, 1.0f, -1.0f);
            return citizen;
        }

        private static GameObject Cube(GameObject parent, string name, Vector3 local, Vector3 scale, Material mat, Color tint)
        {
            var c = GameObject.CreatePrimitive(PrimitiveType.Cube);
            c.name = name;
            c.transform.SetParent(parent.transform, false);
            c.transform.localPosition = local; c.transform.localScale = scale;
            var r = c.GetComponent<Renderer>();
            if (mat != null) r.sharedMaterial = mat;
            else r.material.color = tint;
            return c;
        }

        // ---------------- phone + ad ----------------
        private IEnumerator PlayAd(float seconds)
        {
            _phone = new GameObject("Phone", typeof(RectTransform), typeof(Image));
            _phone.transform.SetParent(_canvas.transform, false);
            _phone.GetComponent<Image>().color = new Color(0.05f, 0.05f, 0.06f);
            UiKit.Place((RectTransform)_phone.transform, new Vector2(0.75f, 0.5f), new Vector2(0, 0), new Vector2(520, 860));
            var screen = UiKit.Panel(_phone.transform, new Color(0.04f, 0.32f, 0.30f), "Screen");
            screen.rectTransform.offsetMin = new Vector2(22, 60); screen.rectTransform.offsetMax = new Vector2(-22, -60);
            var notch = S1Kit.Box(_phone.transform, new Color(0.1f, 0.1f, 0.1f), new Vector2(0.5f, 1f), new Vector2(0, -22), new Vector2(140, 18), "Notch");
            notch.raycastTarget = false;
            StartCoroutine(S1Kit.Pop(_phone.transform, 0.5f, 0.3f));

            var adTag = UiKit.Label(screen.transform, "AD · 0:12", 26, TextAnchor.UpperRight, new Color(1, 1, 1, 0.7f));
            adTag.rectTransform.offsetMin = new Vector2(10, 10); adTag.rectTransform.offsetMax = new Vector2(-16, -12);

            var logo = UiKit.Label(screen.transform, "ReMedina", 76, TextAnchor.MiddleCenter, new Color(1f, 0.85f, 0.35f));
            logo.fontStyle = FontStyle.Bold;
            UiKit.Place(logo.rectTransform, new Vector2(0.5f, 1f), new Vector2(0, -90), new Vector2(500, 110));

            // bins row
            var bins = new GameObject("Bins", typeof(RectTransform));
            bins.transform.SetParent(screen.transform, false);
            UiKit.Place((RectTransform)bins.transform, new Vector2(0.5f, 1f), new Vector2(0, -230), new Vector2(480, 110));
            for (int i = 0; i < 5; i++)
            {
                var b = S1Kit.Box(bins.transform, S1Kit.BinColor(S1Kit.Materials[i]), new Vector2(0.5f, 0.5f), new Vector2(-200 + i * 100, 0), new Vector2(80, 100), "Bin" + i);
                b.transform.localScale = Vector3.zero;
            }

            var hero = UiKit.Label(screen.transform, "", 40, TextAnchor.MiddleCenter, Color.white);
            UiKit.Place(hero.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, -40), new Vector2(480, 330));
            var slogan = UiKit.Label(screen.transform, "", 38, TextAnchor.MiddleCenter, Color.white);
            slogan.fontStyle = FontStyle.Bold;
            UiKit.Place(slogan.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, -60), new Vector2(490, 420));

            var barBg = S1Kit.Box(screen.transform, new Color(1, 1, 1, 0.2f), new Vector2(0.5f, 0f), new Vector2(0, 20), new Vector2(470, 10), "AdBar");
            var bar = S1Kit.Box(barBg.transform, new Color(1f, 0.8f, 0.3f), new Vector2(0f, 0.5f), Vector2.zero, new Vector2(0, 10), "Fill");

            float t = 0; int binShown = 0;
            string[] beats = { "Sort it.", "Hand it to a worker.", "Watch your street come back to life." };
            while (t < seconds && !_skipped)
            {
                t += Time.deltaTime;
                bar.rectTransform.sizeDelta = new Vector2(470 * t / seconds, 10);
                adTag.text = "AD · 0:" + Mathf.Max(0, Mathf.CeilToInt(seconds - t)).ToString("00");
                int shouldShow = Mathf.Min(5, Mathf.FloorToInt(t / 0.5f));
                while (binShown < shouldShow) { StartCoroutine(S1Kit.Pop(bins.transform.GetChild(binShown), 0.3f, 0f)); binShown++; }
                if (t < 6.5f) hero.text = beats[Mathf.Min(2, (int)(t / 2.2f))];
                else
                {
                    hero.text = "";
                    if (slogan.text.Length == 0) { slogan.text = AdSlogan; StartCoroutine(S1Kit.Pop(slogan.transform, 0.5f, 0.5f)); }
                }
                yield return null;
            }
            if (_phone != null) Destroy(_phone);
        }
    }
}
