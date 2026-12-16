// ReMedina — S3_Neighbourhood: "Waste collection" mission (T1 scan with phone camera, T2 selfie + GPS -> bag,
// T3 walk to the collection point, T4 drop in the right bin). Each task: toast + sound + tick + ReportTask + points.
using System.Collections;
using System.Collections.Generic;
using ReLoopTN.Dev2;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes1
{
    public class NeighbourhoodMission : MonoBehaviour
    {
        public const string MissionId = "waste-collection";

        [SerializeField] private GameObject maleCitizenPrefab;
        [SerializeField] private GameObject femaleCitizenPrefab;
        [SerializeField] private GameObject[] pollueurPrefabs;   // Plastikor, Canetor, Verrax, Kartonix, Organox
        [SerializeField] private GameObject collectionPointPrefab; // Amal's MicroPoint (5 coloured bins)
        [SerializeField] private Transform collectionPoint;
        [SerializeField] private float arriveDistance = 4.5f;
        [SerializeField] private string[] hideHerHud = { "DailyMissionsMiniCard", "ObjectivePill" };

        private readonly bool[] _done = new bool[4];
        private ChecklistRow[] _rows;
        private Text _playerLv, _nbLv, _lastGain, _distance, _hint;
        private Image _playerFill, _nbFill;
        private Button _action;
        private Text _actionLabel;
        private GameObject _camModal, _choiceModal, _binPanel, _completeModal;
        private RawImage _camPreview;
        private Text _camTitle, _camStatus;
        private Button _captureBtn;
        private bool _busy;
        private string _material = "pet";
        private float _confidence;
        private string _bagId = "";
        private GameObject _pollueur, _cp, _beacon, _arrow;
        private Canvas _canvas;
        private bool _selfieMode;

        private int CurrentTask { get { for (int i = 0; i < 4; i++) if (!_done[i]) return i; return 4; } }

        private void Start()
        {
            RM.Ensure();
            RM.S.Role = "citizen"; RM.S.Save();
            MedinaRig.SkipHerStartScreen();
            MedinaRig.SetCitizenAvatar(RM.S.AvatarGender, maleCitizenPrefab, femaleCitizenPrefab);
            StartCoroutine(HideHerHudLater());
            BuildUi();
            SetupCollectionPoint();
            RefreshAll();
            RM.Api.GetProgress(p => UpdateLevels(p), e => { });
            UiKit.Toast("Mission: Waste collection — 4 tasks", 3f);
        }

        private IEnumerator HideHerHudLater()
        {
            yield return null; yield return null;
            MedinaRig.SkipHerStartScreen();
            MedinaRig.HideHudObjects(hideHerHud);
        }

        // ------------------------------------------------------------------ UI
        private void BuildUi()
        {
            _canvas = UiKit.Canvas("S3_MissionUI", 30);
            var root = _canvas.transform;

            // Levels HUD (top centre)
            var hud = S1Kit.Box(root, S1Kit.Card, new Vector2(0.5f, 1f), new Vector2(0, -96), new Vector2(980, 120), "LevelsHud");
            hud.raycastTarget = false;
            _playerLv = LevelBlock(hud.transform, new Vector2(0f, 0.5f), new Vector2(20, 0), "You", out _playerFill);
            _nbLv = LevelBlock(hud.transform, new Vector2(1f, 0.5f), new Vector2(-20, 0), "Bab Souika", out _nbFill);

            // Mission checklist (left)
            var panel = S1Kit.Box(root, S1Kit.Card, new Vector2(0f, 0.5f), new Vector2(24, 20), new Vector2(800, 600), "MissionPanel");
            panel.raycastTarget = false;
            var title = UiKit.Label(panel.transform, "Mission: Waste collection", 44, TextAnchor.UpperLeft, new Color(1f, 0.85f, 0.4f));
            title.fontStyle = FontStyle.Bold;
            title.rectTransform.offsetMin = new Vector2(24, 0); title.rectTransform.offsetMax = new Vector2(-16, -18);
            var list = UiKit.VList(panel.transform, new Vector2(0.5f, 1f), new Vector2(0, -90), new Vector2(760, 420), 12);
            string[] names = { "Scan the waste with your phone camera", "Selfie with the waste + GPS (hand-over bag)",
                               "Walk to the collection point", "Drop it in the right bin" };
            _rows = new ChecklistRow[4];
            for (int i = 0; i < 4; i++)
            {
                _rows[i] = UiKit.ChecklistRow(list, (i + 1) + ". " + names[i]);
                _rows[i].Text.fontSize = 32;
            }
            _lastGain = UiKit.Label(panel.transform, "", 32, TextAnchor.LowerLeft, S1Kit.Green);
            _lastGain.rectTransform.offsetMin = new Vector2(24, 18); _lastGain.rectTransform.offsetMax = new Vector2(-16, 0);

            // Distance / hint (top, under the levels)
            _distance = UiKit.Label(root, "", 40, TextAnchor.MiddleCenter, Color.white);
            UiKit.Place(_distance.rectTransform, new Vector2(0.5f, 1f), new Vector2(0, -226), new Vector2(1000, 60));
            _distance.gameObject.AddComponent<Outline>().effectColor = Color.black;
            _hint = UiKit.Label(root, "", 34, TextAnchor.MiddleCenter, new Color(1f, 0.92f, 0.7f));
            UiKit.Place(_hint.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 410), new Vector2(1200, 60));
            _hint.gameObject.AddComponent<Outline>().effectColor = Color.black;

            // Main action button (bottom centre, above her bottom bar)
            _action = UiKit.Button(root, "", OnAction, new Vector2(0.5f, 0f), new Vector2(0, 260), new Vector2(640, 130), S1Kit.Saffron);
            _action.name = "Btn_MissionAction";
            _actionLabel = _action.GetComponentInChildren<Text>();

            BuildCameraModal(root);
            BuildBinPanel(root);
        }

        private Text LevelBlock(Transform parent, Vector2 anchor, Vector2 pos, string who, out Image fill)
        {
            var box = new GameObject("Lv_" + who, typeof(RectTransform));
            box.transform.SetParent(parent, false);
            UiKit.Place((RectTransform)box.transform, anchor, pos, new Vector2(450, 100));
            var t = UiKit.Label(box.transform, who, 34, TextAnchor.UpperLeft, Color.white);
            t.rectTransform.offsetMin = new Vector2(10, 0);
            var bg = S1Kit.Box(box.transform, new Color(1, 1, 1, 0.15f), new Vector2(0f, 0f), new Vector2(10, 12), new Vector2(430, 22), "Bar");
            fill = S1Kit.Box(bg.transform, S1Kit.Green, new Vector2(0f, 0.5f), Vector2.zero, new Vector2(0, 22), "Fill");
            return t;
        }

        private void BuildCameraModal(Transform root)
        {
            var bg = UiKit.Panel(root, new Color(0, 0, 0, 0.88f), "CameraModal");
            _camModal = bg.gameObject;
            _camTitle = UiKit.Label(bg.transform, "", 50, TextAnchor.MiddleCenter, Color.white);
            UiKit.Place(_camTitle.rectTransform, new Vector2(0.5f, 1f), new Vector2(0, -30), new Vector2(1600, 80));
            var frame = S1Kit.Box(bg.transform, Color.white, new Vector2(0.5f, 0.5f), new Vector2(0, 30), new Vector2(1080, 620), "Frame");
            var imgGo = new GameObject("Preview", typeof(RectTransform), typeof(RawImage), typeof(AspectRatioFitter));
            imgGo.transform.SetParent(frame.transform, false);
            _camPreview = imgGo.GetComponent<RawImage>();
            UiKit.Stretch(_camPreview.rectTransform, 8);
            var fit = imgGo.GetComponent<AspectRatioFitter>();
            fit.aspectMode = AspectRatioFitter.AspectMode.FitInParent; fit.aspectRatio = 16f / 9f;
            _camStatus = UiKit.Label(bg.transform, "", 38, TextAnchor.MiddleCenter, new Color(1f, 0.9f, 0.6f));
            UiKit.Place(_camStatus.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 170), new Vector2(1600, 60));
            _captureBtn = UiKit.Button(bg.transform, "Capture", OnCapture, new Vector2(0.5f, 0f), new Vector2(0, 30), new Vector2(460, 130), S1Kit.Teal);
            UiKit.Button(bg.transform, "Cancel", CloseCamera, new Vector2(1f, 0f), new Vector2(-40, 30), new Vector2(300, 120), new Color(0.3f, 0.3f, 0.3f));
            _camModal.SetActive(false);
        }

        private void BuildBinPanel(Transform root)
        {
            var p = S1Kit.Box(root, S1Kit.Card, new Vector2(0.5f, 0f), new Vector2(0, 260), new Vector2(1500, 260), "BinPanel");
            _binPanel = p.gameObject;
            var t = UiKit.Label(p.transform, "Which bin?", 40, TextAnchor.UpperCenter, Color.white);
            t.rectTransform.offsetMax = new Vector2(0, -10);
            for (int i = 0; i < 5; i++)
            {
                string m = S1Kit.Materials[i];
                var b = UiKit.Button(p.transform, S1Kit.MaterialLabel(m), () => DropIn(m), new Vector2(0.5f, 0f), new Vector2(-580 + i * 290, 20), new Vector2(270, 150), S1Kit.BinColor(m));
                b.name = "Bin_" + m;
                var lbl = b.GetComponentInChildren<Text>(); lbl.fontSize = 32; lbl.fontStyle = FontStyle.Bold;
                lbl.gameObject.AddComponent<Outline>().effectColor = new Color(0, 0, 0, 0.8f);
            }
            _binPanel.SetActive(false);
        }

        // ------------------------------------------------------------------ flow
        private void RefreshAll()
        {
            for (int i = 0; i < 4; i++) _rows[i].SetDone(_done[i]);
            int cur = CurrentTask;
            _action.gameObject.SetActive(cur == 0 || cur == 1);
            _binPanel.SetActive(cur == 3);
            if (cur == 0) { _actionLabel.text = "Scan my waste (camera)"; _hint.text = "Point your phone at the waste you want to hand over."; }
            else if (cur == 1) { _actionLabel.text = "Selfie + GPS"; _hint.text = "Take a photo of yourself with the bag: it becomes a pickup for a worker."; }
            else if (cur == 2) _hint.text = "Follow the arrow to the collection point.";
            else if (cur == 3) _hint.text = "Drop your " + S1Kit.MaterialLabel(_material).ToLower() + " in the right bin.";
            else _hint.text = "";
            if (_beacon != null) _beacon.SetActive(cur >= 2 && cur < 4);
            if (_arrow != null) _arrow.SetActive(cur == 2);
            if (cur != 2) _distance.text = "";
        }

        private void OnAction()
        {
            if (_busy) return;
            if (CurrentTask == 0) OpenCamera(false);
            else if (CurrentTask == 1) OpenCamera(true);
        }

        private void OpenCamera(bool selfie)
        {
            _selfieMode = selfie;
            _camModal.SetActive(true);
            _camTitle.text = selfie ? "T2 · Selfie with your waste" : "T1 · Scan the waste";
            _camStatus.text = PhoneCamera.UsingFallback ? "" : "";
            _captureBtn.interactable = true;
            PhoneCamera.Start(_camPreview, selfie);
            var tex = _camPreview.texture;
            if (tex != null && tex.height > 0) _camPreview.GetComponent<AspectRatioFitter>().aspectRatio = (float)tex.width / tex.height;
            _camStatus.text = PhoneCamera.UsingFallback ? "No camera here: using a sample photo" : "";
        }

        private void CloseCamera()
        {
            PhoneCamera.Stop();
            _camModal.SetActive(false);
            _busy = false;
        }

        private void OnCapture()
        {
            if (_busy) return;
            _busy = true;
            _captureBtn.interactable = false;
            byte[] jpg = PhoneCamera.CaptureJpg();
            MusicPlayer.Click();
            if (!_selfieMode) Classify(jpg);
            else SendBag(jpg);
        }

        // ---- T1
        [System.Serializable] private class Cand { public string material; public float confidence; }
        [System.Serializable] private class ClassifyExt
        {
            public string material, status, image_phash;
            public float confidence;
            public Cand[] guesses; public Cand[] candidates;
        }

        private void Classify(byte[] jpg)
        {
            _camStatus.text = "Analysing…";
            RM.Api.PostImage(ApiPaths.Classify, jpg, null, raw =>
            {
                ClassifyExt r = null;
                try { r = JsonUtility.FromJson<ClassifyExt>(raw); } catch { }
                if (r == null) { ClassifiedOffline(); return; }
                if (r.status == "none" || string.IsNullOrEmpty(r.material) && (r.guesses == null || r.guesses.Length == 0))
                {
                    MusicPlayer.Fail();
                    _camStatus.text = "No waste found in the photo — try another one.";
                    _busy = false; _captureBtn.interactable = true;
                    return;
                }
                _confidence = r.confidence;
                var cands = r.guesses != null && r.guesses.Length > 0 ? r.guesses : r.candidates;
                string first = !string.IsNullOrEmpty(r.material) ? r.material : cands[0].material, second = null;
                if (cands != null && cands.Length > 0 && r.status == "unsure" && !string.IsNullOrEmpty(cands[0].material)) first = cands[0].material;
                if (cands != null) foreach (var c in cands) if (c != null && !string.IsNullOrEmpty(c.material) && c.material != first) { second = c.material; break; }
                bool unsure = r.status == "unsure" || (string.IsNullOrEmpty(r.status) && r.confidence < 0.55f);
                CloseCamera();
                if (unsure) AskUnsure(first, second ?? Confusable(first));
                else FinishScan(first);
            }, e =>
            {
                // If server is unreachable OR vision model not installed (503), run on-device YOLO11s ONNX before dummy fallback
                ClassifiedOffline();
            }, "image");
        }

        private void ClassifiedOffline()
        {
            Texture previewTex = _camPreview != null ? _camPreview.texture : null;
            string detectedMat = null;
            float detectedConf = 0f;

            if (previewTex != null)
            {
                var yolo = FindAnyObjectByType<ReLoopTN.AI.YoloOnnxDetector>() ?? gameObject.AddComponent<ReLoopTN.AI.YoloOnnxDetector>();
                var dets = yolo.Detect(previewTex, 0.30f, 0.45f);
                if (dets != null && dets.Count > 0)
                {
                    detectedConf = dets[0].Confidence;
                    detectedMat = ReLoopTN.Integration.ReMedinaGameBridge.ToBackendMaterial(dets[0].WasteCategory);
                }
            }

            CloseCamera();
            if (!string.IsNullOrEmpty(detectedMat))
            {
                _confidence = detectedConf;
                UiKit.Toast($"YOLO11s local : {detectedMat} ({detectedConf * 100f:F0}%)");
                FinishScan(detectedMat);
            }
            else
            {
                UiKit.Toast("Offline — saved locally");
                FinishScan("pet");
            }
        }

        private static string Confusable(string m)
        {
            switch (m)
            {
                case "cardboard": return "organic";
                case "pet": return "glass";
                case "glass": return "pet";
                case "can": return "pet";
                default: return "cardboard";
            }
        }

        private void AskUnsure(string a, string b)
        {
            var bg = UiKit.Panel(_canvas.transform, new Color(0, 0, 0, 0.75f), "UnsureModal");
            _choiceModal = bg.gameObject;
            var t = S1Kit.Title(bg.transform, "Which one is it?  " + S1Kit.MaterialLabel(a) + " or " + S1Kit.MaterialLabel(b) + "?", 60,
                new Vector2(0.5f, 0.5f), new Vector2(0, 180), new Vector2(1700, 120));
            var sub = UiKit.Label(bg.transform, "The camera is not sure. Help it! (paper counts as cardboard)", 36);
            UiKit.Place(sub.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, 90), new Vector2(1400, 60));
            UiKit.Button(bg.transform, S1Kit.MaterialLabel(a), () => { Destroy(_choiceModal); FinishScan(a); }, new Vector2(0.5f, 0.5f), new Vector2(-300, -80), new Vector2(520, 150), S1Kit.BinColor(a));
            UiKit.Button(bg.transform, S1Kit.MaterialLabel(b), () => { Destroy(_choiceModal); FinishScan(b); }, new Vector2(0.5f, 0.5f), new Vector2(300, -80), new Vector2(520, 150), S1Kit.BinColor(b));
            StartCoroutine(S1Kit.Pop(t.transform));
        }

        private void FinishScan(string material)
        {
            _material = material;
            SpawnPollueur(material);
            Complete(0, "Scanned: " + S1Kit.MaterialLabel(material) + "!  " + S1Kit.PollueurName(material) + " appeared!");
        }

        private void SpawnPollueur(string material)
        {
            string want = S1Kit.PollueurName(material);
            GameObject prefab = null;
            if (pollueurPrefabs != null)
                foreach (var p in pollueurPrefabs) if (p != null && p.name == want) { prefab = p; break; }
            if (prefab == null && pollueurPrefabs != null && pollueurPrefabs.Length > 0) prefab = pollueurPrefabs[0];
            if (prefab == null) return;
            var c = MedinaRig.Ctrl;
            Vector3 at = c != null ? c.transform.position + c.transform.forward * 4f : Vector3.zero;
            _pollueur = Instantiate(prefab, at, Quaternion.LookRotation(c != null ? -c.transform.forward : Vector3.back));
            _pollueur.name = "Pollueur_" + want;
            StartCoroutine(S1Kit.Pop(_pollueur.transform, 0.6f, 0.1f));
        }

        // ---- T2
        private void SendBag(byte[] selfie)
        {
            _camStatus.text = "Getting your position…";
            PhoneGps.Get((lat, lon, real) =>
            {
                _camStatus.text = "Registering your bag…";
                RM.Api.CreateBag(_material, 1.0f, lat, lon, selfie, raw =>
                {
                    BagDto b = null;
                    try { b = JsonUtility.FromJson<BagDto>(raw); } catch { }
                    _bagId = b != null && !string.IsNullOrEmpty(b.bag_id) ? b.bag_id : "local";
                    CloseCamera();
                    Complete(1, "Bag registered (" + lat.ToString("F4") + ", " + lon.ToString("F4") + (real ? "" : " demo") + ") — a worker can pick it up");
                }, e =>
                {
                    CloseCamera();
                    UiKit.Toast("Offline — saved locally");
                    Complete(1, "Bag saved locally — it will sync later");
                });
            });
        }

        // ---- T3
        private void SetupCollectionPoint()
        {
            Vector3 pos = collectionPoint != null ? collectionPoint.position : MedinaRig.PlayerPos + new Vector3(0, 0, 22);
            Quaternion rot = collectionPoint != null ? collectionPoint.rotation : Quaternion.identity;
            if (collectionPointPrefab != null)
            {
                _cp = Instantiate(collectionPointPrefab, pos, rot);
                _cp.name = "ReMedina_CollectionPoint";
            }
            // beacon: tall glowing column
            _beacon = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            _beacon.name = "CollectionBeacon";
            Destroy(_beacon.GetComponent<Collider>());
            _beacon.transform.position = pos + rot * new Vector3(0, 0, 2.5f) + Vector3.up * 6f; // behind the bins
            _beacon.transform.localScale = new Vector3(0.6f, 6f, 0.6f);
            var r = _beacon.GetComponent<Renderer>();
            r.material.color = new Color(1f, 0.75f, 0.2f);
            r.material.EnableKeyword("_EMISSION");
            r.material.SetColor("_EmissionColor", new Color(1f, 0.6f, 0.1f) * 2f);
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            // arrow above the player
            _arrow = new GameObject("WaypointArrow");
            var shaft = GameObject.CreatePrimitive(PrimitiveType.Cube);
            shaft.transform.SetParent(_arrow.transform, false);
            shaft.transform.localScale = new Vector3(0.18f, 0.08f, 0.9f);
            shaft.transform.localPosition = new Vector3(0, 0, -0.1f);
            for (int s = -1; s <= 1; s += 2)
            {
                var head = GameObject.CreatePrimitive(PrimitiveType.Cube);
                head.transform.SetParent(_arrow.transform, false);
                head.transform.localScale = new Vector3(0.16f, 0.08f, 0.6f);
                head.transform.localRotation = Quaternion.Euler(0, s * 35f, 0);
                head.transform.localPosition = new Vector3(s * -0.17f, 0, 0.3f);
            }
            foreach (var rr in _arrow.GetComponentsInChildren<Renderer>())
            {
                Destroy(rr.GetComponent<Collider>());
                rr.material.color = new Color(1f, 0.78f, 0.15f);
                rr.material.EnableKeyword("_EMISSION");
                rr.material.SetColor("_EmissionColor", new Color(1f, 0.6f, 0.05f) * 1.5f);
                rr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            _cpPos = pos;
        }

        private Vector3 _cpPos;

        private float _hudCheck;

        private void Update()
        {
            if ((_hudCheck -= Time.unscaledDeltaTime) <= 0f) { _hudCheck = 0.5f; MedinaRig.HideHudObjects(hideHerHud); }
            if (CurrentTask != 2) return;
            Vector3 p = MedinaRig.PlayerPos;
            Vector3 d = _cpPos - p; d.y = 0;
            float dist = d.magnitude;
            _distance.text = "Collection point: " + Mathf.CeilToInt(dist) + " m";
            if (_arrow != null)
            {
                _arrow.transform.position = p + (d.sqrMagnitude > 0.01f ? d.normalized : Vector3.forward) * 1.6f + Vector3.up * 0.35f;
                if (d.sqrMagnitude > 0.01f) _arrow.transform.rotation = Quaternion.LookRotation(d.normalized);
                _arrow.transform.localScale = Vector3.one * 1.6f * (1f + 0.08f * Mathf.Sin(Time.time * 6f));
            }
            if (dist <= arriveDistance) Complete(2, "You reached the collection point!");
        }

        // ---- T4
        private void DropIn(string bin)
        {
            if (CurrentTask != 3 || _busy) return;
            if (bin != _material)
            {
                MusicPlayer.Fail();
                UiKit.Toast("Wrong bin! " + S1Kit.MaterialLabel(_material) + " does not go with " + S1Kit.MaterialLabel(bin).ToLower() + ". Try again.", 2.5f);
                var b = _binPanel.transform.Find("Bin_" + bin);
                if (b != null) StartCoroutine(Shake(b));
                return;
            }
            StartCoroutine(BinBounce(bin));
            if (_pollueur != null)
            {
                var pe = _pollueur.GetComponent<PollueurEnemy>();
                if (pe != null && !pe.IsDefeated) pe.TakeDamage(pe.MaxHp + 1f);
                else Destroy(_pollueur, 0.2f);
            }
            Complete(3, "Right bin! " + S1Kit.PollueurName(_material) + " is defeated.");
        }

        private IEnumerator Shake(Transform t)
        {
            Vector3 o = t.localPosition;
            for (float e = 0; e < 0.4f; e += Time.unscaledDeltaTime)
            {
                t.localPosition = o + new Vector3(Mathf.Sin(e * 60f) * 14f, 0, 0);
                yield return null;
            }
            t.localPosition = o;
        }

        private IEnumerator BinBounce(string material)
        {
            if (_cp == null) yield break;
            string suffix = material == "pet" ? "PET" : material == "can" ? "ALU" : material == "glass" ? "VERRE" : material == "cardboard" ? "CARTON" : "ORG";
            Transform bin = null;
            foreach (var t in _cp.GetComponentsInChildren<Transform>(true)) if (t.name == "StationBin_" + suffix) { bin = t; break; }
            if (bin == null) yield break;
            // a small "bag" flies into the bin
            var bag = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            Destroy(bag.GetComponent<Collider>());
            bag.transform.localScale = Vector3.one * 0.35f;
            bag.GetComponent<Renderer>().material.color = S1Kit.BinColor(material);
            Vector3 a = MedinaRig.PlayerPos + Vector3.up * 1.4f, b = bin.position + Vector3.up * 1.2f;
            for (float e = 0; e < 0.6f; e += Time.deltaTime)
            {
                float k = e / 0.6f;
                bag.transform.position = Vector3.Lerp(a, b, k) + Vector3.up * Mathf.Sin(k * Mathf.PI) * 1.5f;
                yield return null;
            }
            Destroy(bag);
            Vector3 s0 = bin.localScale;
            for (float e = 0; e < 0.35f; e += Time.deltaTime)
            {
                bin.localScale = s0 * (1f + 0.25f * Mathf.Sin(e / 0.35f * Mathf.PI));
                yield return null;
            }
            bin.localScale = s0;
        }

        // ------------------------------------------------------------------ completion + backend
        private void Complete(int task, string message)
        {
            if (_done[task]) return;
            _done[task] = true;
            _busy = false;
            MusicPlayer.Success();
            UiKit.Toast("Task " + (task + 1) + " done: " + message, 3f);
            StartCoroutine(S1Kit.Pop(_rows[task].transform, 0.4f, 0.7f));
            RefreshAll();
            string taskId = "T" + (task + 1);
            RM.Api.ReportTask(MissionId, taskId, p =>
            {
                UpdateLevels(p);
                int d = Mathf.Max(p.delta, 0);
                _lastGain.text = taskId + ": +" + d + " pts for you · +" + d + " for the neighbourhood" + (p.offline ? " (offline)" : "");
                StartCoroutine(S1Kit.Pop(_lastGain.transform, 0.4f, 0.7f));
            }, e => { });
            if (CurrentTask == 4) StartCoroutine(ShowComplete());
        }

        private void UpdateLevels(PointsResult p)
        {
            if (p == null) return;
            _playerLv.text = "You · Level " + Mathf.Max(1, p.player_level) + " · " + p.player_points + " pts";
            _nbLv.text = "Bab Souika · Level " + Mathf.Max(1, p.neighbourhood_level) + " · " + p.neighbourhood_points + " pts";
            _playerFill.rectTransform.sizeDelta = new Vector2(430f * (p.player_points % 100) / 100f, 22);
            _nbFill.rectTransform.sizeDelta = new Vector2(430f * (p.neighbourhood_points % 300) / 300f, 22);
        }

        private IEnumerator ShowComplete()
        {
            yield return new WaitForSeconds(1.6f);
            MusicPlayer.Upgrade();
            var bg = UiKit.Panel(_canvas.transform, new Color(0, 0, 0, 0.7f), "CompleteModal");
            _completeModal = bg.gameObject;
            var card = S1Kit.Box(bg.transform, new Color(0.05f, 0.35f, 0.32f, 0.97f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(1100, 640), "Card");
            var t = S1Kit.Title(card.transform, "Mission complete!", 96, new Vector2(0.5f, 1f), new Vector2(0, -40), new Vector2(1000, 130), new Color(1f, 0.88f, 0.45f));
            var s = UiKit.Label(card.transform,
                "Your " + S1Kit.MaterialLabel(_material).ToLower() + " is sorted and a worker has a new pickup.\n" +
                "You: level " + RM.S.PlayerLevel + " (" + RM.S.PlayerPoints + " pts) · Neighbourhood: level " + RM.S.NeighbourhoodLevel,
                38, TextAnchor.MiddleCenter, Color.white);
            UiKit.Place(s.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, 20), new Vector2(1000, 200));
            UiKit.Button(card.transform, "Face the villain >", () => SceneFlow.Go(SceneFlow.S4), new Vector2(0.5f, 0f), new Vector2(0, 40), new Vector2(620, 140), S1Kit.Saffron);
            StartCoroutine(S1Kit.Pop(card.transform, 0.5f, 0.4f));
        }

        private void OnDestroy() { PhoneCamera.Stop(); }
    }
}
