// ReMedina — S4_Villain: sort 3 waste items into the right bins against a timer while 2 evil spirits throw them back out
using System.Collections.Generic;
using ReLoopTN.Dev2;
using ReLoopTN.Player;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public class VillainSceneController : MonoBehaviour
    {
        [System.Serializable]
        public class WasteKind
        {
            public string id;          // backend material id: pet | can | cardboard | glass | organic
            public string label;       // shown on the bin
            public GameObject wastePrefab;
            public Material binMaterial;
        }

        [Header("Set by the scene builder")]
        public GameObject[] spiritPrefabs;   // exactly 2 are spawned
        public GameObject binPrefab;
        public WasteKind[] kinds;            // 3 kinds used
        public float timeLimit = 90f;
        public float throwBackMin = 11f, throwBackMax = 15f;

        class Item { public GameObject go; public WasteKind kind; public bool sorted, carried, flying; }

        readonly List<Item> _items = new List<Item>();
        readonly List<(GameObject go, WasteKind kind)> _bins = new List<(GameObject, WasteKind)>();
        readonly List<SpiritBrain> _spirits = new List<SpiritBrain>();
        GameObject _player; PlayerCombat _combat; CitizenPlayerController _ctrl;
        Canvas _hud; Text _timerText, _sortText, _banner;
        Item _carried;
        float _timeLeft, _nextThrow, _pickBlockUntil;
        GameObject _ignoreBin;
        bool _running, _over;
        int _spiritsKilled;

        void Start()
        {
            RM.Ensure();
            _player = ArenaKit.FindPlayer();
            _ctrl = _player.GetComponent<CitizenPlayerController>();
            _hud = S2Ui.Canvas("S4_HUD", 30);
            ArenaKit.Joystick(_hud);
            _combat = PlayerCombat.Attach(_player, _hud, false, false);
            _combat.OnDied = () => Lose("Les esprits t'ont épuisé·e !");

            _timerText = S2Ui.Label(_hud.transform, "", 44, new Vector2(1, 1), new Vector2(360, 60), new Vector2(-40, -150), TextAnchor.MiddleRight);
            _sortText = S2Ui.Label(_hud.transform, "", 36, new Vector2(1, 1), new Vector2(620, 60), new Vector2(-40, -205), TextAnchor.MiddleRight);
            _banner = ArenaKit.Banner(_hud, "");
            S2Net.Api?.GetProgress(p => { }, e => { }); // creates the citizen on the server if needed + syncs points
            BuildArena();
            ShowIntro();
        }

        void BuildArena()
        {
            Vector3 c = _player.transform.position;
            Vector3 fwd = _player.transform.forward; fwd.y = 0; fwd = fwd.sqrMagnitude > 0.01f ? fwd.normalized : Vector3.forward;
            Vector3 right = Vector3.Cross(Vector3.up, fwd);

            // Bins in a row ahead of the player.
            int n = Mathf.Min(3, kinds.Length);
            for (int i = 0; i < n; i++)
            {
                var k = kinds[i];
                Vector3 pos = c + fwd * 5.5f + right * ((i - 1) * 2.4f);
                ArenaKit.Ground(pos, c.y, out pos);
                GameObject bin;
                if (binPrefab != null) { bin = Instantiate(binPrefab, pos, Quaternion.LookRotation(-fwd)); ArenaKit.StripGameplay(bin); }
                else { bin = GameObject.CreatePrimitive(PrimitiveType.Cylinder); bin.transform.position = pos + Vector3.up * 0.5f; bin.transform.localScale = new Vector3(0.9f, 0.5f, 0.9f); }
                bin.name = "Bin_" + k.id;
                FitHeight(bin, 1.2f);
                if (k.binMaterial != null)
                    foreach (var r in bin.GetComponentsInChildren<Renderer>()) r.sharedMaterial = k.binMaterial;
                var label = new GameObject("BinLabel");
                label.transform.position = pos + Vector3.up * 1.8f;
                var tm = label.AddComponent<TextMesh>();
                tm.text = k.label; tm.font = S2Ui.Font; tm.fontSize = 64; tm.characterSize = 0.06f;
                tm.anchor = TextAnchor.MiddleCenter; tm.color = Color.white;
                label.GetComponent<MeshRenderer>().sharedMaterial = S2Ui.Font.material;
                label.AddComponent<Billboard>();
                _bins.Add((bin, k));
            }

            // 3 waste items scattered on the square.
            for (int i = 0; i < n; i++)
            {
                var it = new Item { kind = kinds[i] };
                Vector3 wp = ArenaKit.RandomGroundPoint(c, 4f, 9f);
                for (int tries = 0; tries < 20 && NearBin(wp, 3.2f); tries++) wp = ArenaKit.RandomGroundPoint(c, 4f, 9f);
                it.go = SpawnWaste(kinds[i], wp);
                _items.Add(it);
            }

            // EXACTLY 2 evil spirits.
            for (int i = 0; i < 2; i++)
            {
                var prefab = spiritPrefabs != null && spiritPrefabs.Length > 0 ? spiritPrefabs[i % spiritPrefabs.Length] : null;
                Vector3 pos = ArenaKit.RandomGroundPoint(c + fwd * 3f, 6f, 9f);
                GameObject go = prefab != null ? Instantiate(prefab, pos, Quaternion.identity) : GameObject.CreatePrimitive(PrimitiveType.Sphere);
                go.name = "EvilSpirit_" + (i + 1);
                go.transform.position = pos;
                var pe = go.GetComponent<PollueurEnemy>() ?? go.AddComponent<PollueurEnemy>();
                pe.Configure(i == 0 ? "Esprit du Plastique" : "Esprit des Canettes", ReLoopTN.Shared.WasteType.PET, false, 80f, 10);
                ArenaKit.SetBarLabel(go, pe.DisplayName);
                var sb = go.AddComponent<SpiritBrain>();
                sb.Enemy = pe; sb.Target = _combat; sb.Active = false;
                _spirits.Add(sb);
            }
        }

        bool NearBin(Vector3 p, float r)
        {
            foreach (var b in _bins) if (Flat(b.go.transform.position - p) < r) return true;
            return false;
        }

        static void FitHeight(GameObject go, float h)
        {
            var rs = go.GetComponentsInChildren<Renderer>();
            if (rs.Length == 0) return;
            var b = rs[0].bounds; foreach (var r in rs) b.Encapsulate(r.bounds);
            if (b.size.y > 0.01f && (b.size.y > h * 2f || b.size.y < h * 0.4f)) go.transform.localScale *= h / b.size.y;
        }

        GameObject SpawnWaste(WasteKind k, Vector3 pos)
        {
            GameObject go;
            if (k.wastePrefab != null) { go = Instantiate(k.wastePrefab, pos + Vector3.up * 0.3f, Quaternion.identity); ArenaKit.StripGameplay(go); }
            else { go = GameObject.CreatePrimitive(PrimitiveType.Cube); go.transform.position = pos + Vector3.up * 0.3f; go.transform.localScale = Vector3.one * 0.4f; }
            foreach (var col in go.GetComponentsInChildren<Collider>()) col.enabled = false;
            foreach (var rb in go.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;
            go.name = "Waste_" + k.id;
            FitHeight(go, 0.5f);
            go.AddComponent<Bobbing>();
            return go;
        }

        void ShowIntro()
        {
            Time.timeScale = 1f;
            var panel = S2Ui.Panel(_hud.transform, "Intro", new Vector2(0.5f, 0.5f), new Vector2(1200, 640), Vector2.zero, S2Ui.Dark);
            S2Ui.Label(panel.transform, "Le Pollueur attaque la place !", 56, new Vector2(0.5f, 1), new Vector2(1150, 90), new Vector2(0, -40), TextAnchor.MiddleCenter, new Color(1f, 0.8f, 0.4f));
            S2Ui.Label(panel.transform,
                "Ramasse les 3 déchets et dépose chacun dans le bon bac avant la fin du temps.\n" +
                "Deux esprits du Pollueur renversent les bacs et te lancent des ordures : esquive en bougeant et frappe-les avec ATTAQUE.\n" +
                "Battre les esprits arrête les renversements et donne des points bonus.",
                32, new Vector2(0.5f, 0.5f), new Vector2(1100, 300), new Vector2(0, 10));
            S2Ui.Button(panel.transform, "C'EST PARTI !", new Vector2(0.5f, 0), new Vector2(460, 130), new Vector2(0, 40), S2Ui.Green, () =>
            {
                Destroy(panel.gameObject);
                _running = true;
                _timeLeft = timeLimit;
                _nextThrow = Time.time + Random.Range(throwBackMin, throwBackMax);
                foreach (var s in _spirits) s.Active = true;
            }, 42);
        }

        void Update()
        {
            int sorted = 0; foreach (var it in _items) if (it.sorted) sorted++;
            _sortText.text = "Triés : " + sorted + " / " + _items.Count + "   Esprits : " + AliveSpirits() + " / 2";
            if (!_running || _over) { _timerText.text = _over ? "" : "Temps " + Mathf.CeilToInt(timeLimit) + " s"; return; }

            _timeLeft -= Time.deltaTime;
            _timerText.text = "Temps " + Mathf.CeilToInt(Mathf.Max(0, _timeLeft)) + " s";
            _timerText.color = _timeLeft < 15f ? new Color(1f, 0.4f, 0.3f) : Color.white;
            if (_timeLeft <= 0f) { Lose("Le temps est écoulé !"); return; }

            foreach (var s in _spirits) if (s != null && s.Enemy != null && s.Enemy.IsDefeated && s.Active)
                { s.Active = false; _spiritsKilled++; S2Ui.Toast(_hud, "Esprit vaincu ! +40 points bonus", 2.5f, S2Ui.Green); }

            Vector3 pp = _player.transform.position;
            if (_carried == null && Time.time >= _pickBlockUntil)
            {
                foreach (var it in _items)
                {
                    if (it.sorted || it.flying || it.go == null) continue;
                    if (Flat(it.go.transform.position - pp) < 1.7f) { Pick(it); break; }
                }
                _banner.text = sorted < _items.Count ? "Ramasse un déchet" : "";
            }
            else if (_carried != null)
            {
                _carried.go.transform.position = pp + Vector3.up * 2.1f;
                _banner.text = "Porte : " + _carried.kind.label + " -> bon bac";
                // nearest bin in reach; the bin of a wrong drop is ignored until the player walks away from it
                int best = -1; float bestD = 1.9f;
                for (int i = 0; i < _bins.Count; i++)
                {
                    float d = Flat(_bins[i].go.transform.position - pp);
                    if (_bins[i].go == _ignoreBin) { if (d > 2.6f) _ignoreBin = null; continue; }
                    if (d < bestD) { bestD = d; best = i; }
                }
                if (best >= 0) Drop(_bins[best].go, _bins[best].kind);
            }

            if (sorted > 0 && AliveSpirits() > 0 && Time.time >= _nextThrow)
            {
                _nextThrow = Time.time + Random.Range(throwBackMin, throwBackMax);
                ThrowBack();
            }

            if (sorted == _items.Count && _carried == null) Win();
        }

        int AliveSpirits() { int a = 0; foreach (var s in _spirits) if (s != null && s.Alive) a++; return a; }
        static float Flat(Vector3 v) { v.y = 0; return v.magnitude; }

        void Pick(Item it)
        {
            _carried = it; it.carried = true;
            _ctrl?.PlayPickUpAnimation();
            GameplayVfxSpawner.SpawnBurst(it.go.transform.position, new Color(1f, 0.9f, 0.4f), 8, 2f, 0.08f);
        }

        void Drop(GameObject bin, WasteKind kind)
        {
            var it = _carried; _carried = null; it.carried = false;
            _pickBlockUntil = Time.time + 1.5f;
            _ctrl?.PlaySortAnimation();
            if (kind.id == it.kind.id)
            {
                it.sorted = true;
                it.go.SetActive(false);
                GameplayVfxSpawner.SpawnBurst(bin.transform.position + Vector3.up, new Color(0.3f, 1f, 0.45f), 18, 3f, 0.12f);
                S2Fx.Popup(bin.transform.position + Vector3.up * 2.4f, "Bien trié !", new Color(0.4f, 1f, 0.5f));
            }
            else
            {
                _timeLeft -= 5f;
                _ignoreBin = bin;
                Vector3 p = ArenaKit.RandomGroundPoint(bin.transform.position, 1.8f, 2.6f);
                it.go.transform.position = p + Vector3.up * 0.3f;
                S2Fx.Popup(bin.transform.position + Vector3.up * 2.4f, "Mauvais bac ! -5 s", new Color(1f, 0.45f, 0.35f));
                S2Ui.Toast(_hud, "Ce n'est pas le bon bac pour : " + it.kind.label, 2f, S2Ui.Red);
            }
        }

        void ThrowBack()
        {
            Item victim = null;
            foreach (var it in _items) if (it.sorted) { victim = it; break; }
            SpiritBrain thrower = null;
            foreach (var s in _spirits) if (s != null && s.Alive) { thrower = s; break; }
            if (victim == null || thrower == null) return;
            (GameObject go, WasteKind kind) bin = _bins[0];
            foreach (var b in _bins) if (b.kind.id == victim.kind.id) bin = b;
            victim.sorted = false; victim.flying = true;
            victim.go.SetActive(true);
            Vector3 from = bin.go.transform.position + Vector3.up * 1.2f;
            Vector3 to = ArenaKit.RandomGroundPoint(_player.transform.position, 5f, 8f) + Vector3.up * 0.3f;
            StartCoroutine(Fly(victim, from, to));
            thrower.GetComponent<ProceduralCharacterMotion>()?.TriggerAttackPulse();
            S2Ui.Toast(_hud, thrower.Enemy.DisplayName + " a renversé le bac " + victim.kind.label + " !", 2.5f, S2Ui.Red);
        }

        System.Collections.IEnumerator Fly(Item it, Vector3 from, Vector3 to)
        {
            float t = 0;
            while (t < 1f)
            {
                t += Time.deltaTime / 1.2f;
                var p = Vector3.Lerp(from, to, t); p.y += Mathf.Sin(t * Mathf.PI) * 3f;
                it.go.transform.position = p;
                yield return null;
            }
            it.flying = false;
        }

        void Win()
        {
            _over = true; _running = false;
            foreach (var s in _spirits) if (s != null) s.Active = false;
            int bonus = 60 + 40 * _spiritsKilled + Mathf.Max(0, Mathf.RoundToInt(_timeLeft));
            var panel = S2Ui.Panel(_hud.transform, "Win", new Vector2(0.5f, 0.5f), new Vector2(1100, 600), Vector2.zero, S2Ui.Dark);
            S2Ui.Label(panel.transform, "Place nettoyée !", 64, new Vector2(0.5f, 1), new Vector2(1000, 100), new Vector2(0, -40), TextAnchor.MiddleCenter, new Color(0.5f, 1f, 0.6f));
            S2Ui.Label(panel.transform, "Bonus : +" + bonus + " points (toi) · +" + bonus / 2 + " points (quartier)\nEsprits vaincus : " + _spiritsKilled + " / 2",
                36, new Vector2(0.5f, 0.5f), new Vector2(1000, 160), new Vector2(0, 40));
            var status = S2Ui.Label(panel.transform, "Envoi au serveur…", 28, new Vector2(0.5f, 0.5f), new Vector2(1000, 50), new Vector2(0, -70), TextAnchor.MiddleCenter, new Color(1, 1, 1, 0.75f));
            S2Net.ReportBonus("villain-w" + S2Net.S.Week, "S4_WIN", bonus, bonus / 2,
                online => status.text = online ? "Enregistré sur le serveur (OK)" : "Hors ligne : points enregistrés localement");
            MusicPlayer.Success();
            S2Ui.Button(panel.transform, "AFFRONTER LE BOSS >", new Vector2(0.5f, 0), new Vector2(560, 130), new Vector2(0, 40), S2Ui.Red, () => S2Net.Go(S2Net.S5), 40);
        }

        void Lose(string why)
        {
            if (_over) return;
            _over = true; _running = false;
            foreach (var s in _spirits) if (s != null) s.Active = false;
            ArenaKit.SetControls(_player, false);
            var panel = S2Ui.Panel(_hud.transform, "Lose", new Vector2(0.5f, 0.5f), new Vector2(1000, 500), Vector2.zero, S2Ui.Dark);
            S2Ui.Label(panel.transform, why, 54, new Vector2(0.5f, 1), new Vector2(950, 100), new Vector2(0, -50), TextAnchor.MiddleCenter, new Color(1f, 0.6f, 0.5f));
            S2Ui.Label(panel.transform, "Le Pollueur garde la place… pour l'instant.", 34, new Vector2(0.5f, 0.5f), new Vector2(950, 80), new Vector2(0, 20));
            S2Ui.Button(panel.transform, "RÉESSAYER", new Vector2(0.5f, 0), new Vector2(460, 130), new Vector2(0, 40), S2Ui.Ochre, () => S2Net.Go(S2Net.S4), 42);
        }
    }

    public class Billboard : MonoBehaviour
    {
        void LateUpdate()
        {
            var cam = Camera.main;
            if (cam != null) transform.rotation = Quaternion.LookRotation(transform.position - cam.transform.position);
        }
    }

    public class Bobbing : MonoBehaviour
    {
        float _phase;
        void Start() { _phase = Random.value * 6f; }
        void Update() { transform.Rotate(0, 60 * Time.deltaTime, 0, Space.World); }
    }
}
