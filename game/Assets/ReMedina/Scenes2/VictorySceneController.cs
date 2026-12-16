// ReMedina — S6_Victory: ~20 s skippable fly-over of the restored medina (blue sky, sun, birds, people, colours back)
using ReLoopTN.Environment;
using ReLoopTN.Player;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public class VictorySceneController : MonoBehaviour
    {
        [Header("Set by the scene builder")]
        public MedinaEnvironmentProfile restoredProfile;   // optional: Amal's Medina_Profile_Restored
        public GameObject[] walkerPrefabs;                  // NPC prefabs walking in the street
        public float duration = 20f;
        public float restoreSeconds = 5f;
        public int birdCount = 14;

        MedinaEnvironmentController _env;
        Camera _cam;
        Transform _landmark;
        Vector3 _center;
        Text _caption, _sub;
        float _t;
        bool _done;
        AudioSource _birds;

        readonly (float at, string title, string sub)[] _beats =
        {
            (0.0f, "La Médina respire à nouveau", ""),
            (5.0f, "Les couleurs reviennent sur les portes et les murs", "Grâce à chaque déchet bien trié"),
            (10.0f, "Les rues sont propres, les voisins sortent", "Les barbechas ont été payés équitablement"),
            (15.0f, "Bravo, quartier Bab Souika !", "Semaine {week} terminée"),
        };

        void Start()
        {
            RM.Ensure();
            _env = FindAnyObjectByType<MedinaEnvironmentController>();
            var player = ArenaKit.FindPlayer();
            _center = player.transform.position;
            ArenaKit.SetControls(player, false);
            foreach (var tpc in FindObjectsByType<ThirdPersonCameraController>(FindObjectsSortMode.None)) tpc.enabled = false;
            _cam = Camera.main;
            foreach (var n in new[] { "Tunis_Zitouna_Mosque_Main", "Tunis_Zitouna_Mosque", "Tunis_BabBhar_Gate" })
            {
                var g = GameObject.Find(n);
                if (g != null && Vector3.Distance(g.transform.position, _center) < 120f) { _landmark = g.transform; break; }
            }

            if (_env != null) _env.SetRestorationProgress(0.15f);
            SpawnBirds();
            SpawnWalkers();
            _birds = S2Fx.PlayLoop(gameObject, S2Fx.BirdSong(), 0.55f);
            if (MusicPlayer.Muted) _birds.mute = true;

            var c = S2Ui.Canvas("S6_UI", 20);
            var band = S2Ui.Panel(c.transform, "CaptionBand", new Vector2(0.5f, 0), new Vector2(1920, 230), new Vector2(0, 0), new Color(0, 0, 0, 0.35f));
            band.raycastTarget = false;
            _caption = S2Ui.Label(c.transform, "", 64, new Vector2(0.5f, 0), new Vector2(1700, 90), new Vector2(0, 120), TextAnchor.MiddleCenter, new Color(1f, 0.95f, 0.8f));
            _sub = S2Ui.Label(c.transform, "", 36, new Vector2(0.5f, 0), new Vector2(1700, 60), new Vector2(0, 50));
            S2Ui.Button(c.transform, "PASSER >", new Vector2(1, 1), new Vector2(260, 110), new Vector2(-300, -24), S2Ui.Dark, Finish, 34);
        }

        void SpawnBirds()
        {
            for (int i = 0; i < birdCount; i++)
            {
                float r = Random.Range(6f, 16f);
                S2Fx.Bird(_center + new Vector3(Random.Range(-4f, 4f), 0, Random.Range(-4f, 4f)), r, Random.Range(9f, 15f),
                          Random.Range(0.25f, 0.5f) * (Random.value < 0.5f ? 1 : -1), Random.value * 6.28f);
            }
        }

        void SpawnWalkers()
        {
            if (walkerPrefabs == null) return;
            int n = 0;
            foreach (var prefab in walkerPrefabs)
            {
                if (prefab == null || n >= 8) continue;
                var pos = ArenaKit.RandomGroundPoint(_center, 3f, 10f);
                var go = Instantiate(prefab, pos, Quaternion.Euler(0, Random.Range(0, 360), 0));
                ArenaKit.StripGameplay(go);
                var w = go.AddComponent<Stroller>();
                w.Center = _center;
                n++;
            }
        }

        void Update()
        {
            if (_done) return;
            _t += Time.deltaTime;
            if (_env != null) _env.SetRestorationProgress(Mathf.Lerp(0.15f, 1f, Mathf.SmoothStep(0, 1, _t / restoreSeconds)));

            // Shot 1 (first half): glide towards the Zitouna mosque / medina skyline. Shot 2: slow orbit over the people.
            if (_cam != null)
            {
                float u = Mathf.Clamp01(_t / duration);
                if (_landmark != null && u < 0.5f)
                {
                    float v = u / 0.5f;
                    Vector3 lm = _landmark.position; Vector3 dir = lm - _center; dir.y = 0; dir.Normalize();
                    Vector3 side = Vector3.Cross(Vector3.up, dir);
                    _cam.transform.position = _center - dir * Mathf.Lerp(6f, 2f, v) + side * Mathf.Lerp(-5f, 5f, v) + Vector3.up * Mathf.Lerp(2.5f, 6f, v);
                    _cam.transform.LookAt(lm + Vector3.up * 5f);
                }
                else
                {
                    float w = _landmark != null ? (u - 0.5f) / 0.5f : u;
                    float ang = Mathf.Lerp(-60f, 80f, w) * Mathf.Deg2Rad;
                    float rad = Mathf.Lerp(12f, 8f, w);
                    float h = Mathf.Lerp(7f, 2.2f, Mathf.SmoothStep(0, 1, w));
                    _cam.transform.position = _center + new Vector3(Mathf.Sin(ang) * rad, h, Mathf.Cos(ang) * rad);
                    _cam.transform.LookAt(_center + Vector3.up * Mathf.Lerp(3.5f, 1.6f, w));
                }
            }

            for (int i = _beats.Length - 1; i >= 0; i--)
            {
                if (_t < _beats[i].at) continue;
                _caption.text = _beats[i].title;
                _sub.text = _beats[i].sub.Replace("{week}", S2Net.S != null ? S2Net.S.Week.ToString() : "1");
                float a = Mathf.Clamp01((_t - _beats[i].at) / 0.6f);
                _caption.color = new Color(1f, 0.95f, 0.8f, a);
                break;
            }

            var kb = Keyboard.current;
            if (kb != null && (kb.spaceKey.wasPressedThisFrame || kb.escapeKey.wasPressedThisFrame)) Finish();
            if (_t >= duration) Finish();
        }

        void Finish()
        {
            if (_done) return;
            _done = true;
            if (_env != null) _env.SetRestorationProgress(1f);
            S2Net.Go(S2Net.S7);
        }
    }

    /// Calm stroll for victory-scene people: walk to random nearby points, pause, repeat.
    public class Stroller : MonoBehaviour
    {
        public Vector3 Center; public float Radius = 9f, Speed = 1.1f;
        Vector3 _target; float _wait;
        ReLoopTN.Dev2.ProceduralCharacterMotion _motion;
        Animator _anim;
        void Start() { _motion = GetComponent<ReLoopTN.Dev2.ProceduralCharacterMotion>(); _anim = GetComponentInChildren<Animator>(); Pick(); }
        void Pick() { _target = ArenaKit.RandomGroundPoint(Center, 2f, Radius); }
        void Update()
        {
            if (_wait > 0) { _wait -= Time.deltaTime; SetWalk(false); return; }
            var d = _target - transform.position; d.y = 0;
            if (d.magnitude < 0.3f) { _wait = Random.Range(0.5f, 2.5f); Pick(); return; }
            transform.position += d.normalized * Speed * Time.deltaTime;
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(d), Time.deltaTime * 4f);
            SetWalk(true);
        }
        void SetWalk(bool w)
        {
            _motion?.SetState(w ? ReLoopTN.Dev2.MotionState.Walk : ReLoopTN.Dev2.MotionState.Idle);
            if (_anim != null && _anim.runtimeAnimatorController != null)
                foreach (var p in _anim.parameters)
                    if (p.type == AnimatorControllerParameterType.Float && (p.name == "Speed" || p.name == "MoveSpeed")) _anim.SetFloat(p.name, w ? Speed : 0f);
        }
    }
}
