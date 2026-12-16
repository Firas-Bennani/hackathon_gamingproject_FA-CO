using System;
using System.Collections.Generic;
using ReLoopTN.AI;
using ReLoopTN.Dev2;
using ReLoopTN.Environment;
using ReLoopTN.Shared;
using ReLoopTN.World;
using ReMedina;
using UnityEngine;

namespace ReLoopTN.Integration
{
    /// <summary>
    /// Orchestrates MedinaStreet.unity (YoloOnnxDetector, Dev2 UI, HeatwaveWorldController, MedinaEnvironmentController)
    /// with the ReMedina FastAPI backend, YOLO+CLIP Vision service, Rafiq AI agents, n8n workflows, and S1..S7 campaign scenes.
    /// Gracefully stays playable offline if the backend server is not running.
    /// </summary>
    public class ReMedinaGameBridge : MonoBehaviour
    {
        public static ReMedinaGameBridge Instance { get; private set; }

        private ReLoopSquadSandboxController _controller;
        private MedinaEnvironmentController _envController;
        private HeatwaveWorldController _heatController;
        private string _lastScanId;
        private WasteType _lastScanType = WasteType.PET;
        private bool _eventsBound;

        public string LastScanId => _lastScanId;
        public bool IsBackendOnline => RM.Api != null && RM.Api.Online;

        private void Awake()
        {
            Instance = this;
        }

        private void Start()
        {
            RM.Ensure();
            _controller = FindAnyObjectByType<ReLoopSquadSandboxController>();
            _envController = FindAnyObjectByType<MedinaEnvironmentController>();
            _heatController = FindAnyObjectByType<HeatwaveWorldController>();

            BindEvents();

            RM.Api.EnsureCitizen(cid =>
            {
                if (!string.IsNullOrEmpty(cid))
                {
                    RM.Api.GetProgress(SyncProgressToSandbox, _ => { });
                    RM.Events.Connect(RM.NeighbourhoodId);
                }
            });
        }

        private void OnDestroy()
        {
            UnbindEvents();
            if (Instance == this) Instance = null;
        }

        private void BindEvents()
        {
            if (_eventsBound) return;
            _eventsBound = true;
            if (RM.Events != null) RM.Events.OnEvent += HandleBackendWsEvent;
            GameEvents.OnWasteSorted += HandleLocalWasteSorted;
        }

        private void UnbindEvents()
        {
            if (!_eventsBound) return;
            _eventsBound = false;
            if (RM.Events != null) RM.Events.OnEvent -= HandleBackendWsEvent;
            GameEvents.OnWasteSorted -= HandleLocalWasteSorted;
        }

        public static string ToBackendMaterial(WasteType type)
        {
            switch (type)
            {
                case WasteType.PET: return "pet";
                case WasteType.Aluminium: return "can";
                case WasteType.Glass: return "glass";
                case WasteType.Cardboard: return "cardboard";
                case WasteType.Organic: return "organic";
                default: return "pet";
            }
        }

        public static WasteType FromBackendMaterial(string material)
        {
            switch ((material ?? "").Trim().ToLowerInvariant())
            {
                case "pet":
                case "pet_plastic": return WasteType.PET;
                case "can":
                case "alu":
                case "aluminium": return WasteType.Aluminium;
                case "glass": return WasteType.Glass;
                case "cardboard":
                case "paper": return WasteType.Cardboard;
                case "organic": return WasteType.Organic;
                default: return WasteType.PET;
            }
        }

        public void SyncRoleAndGender(UserProfileType profile, WorkerGender gender)
        {
            RM.Ensure();
            RM.S.Role = profile == UserProfileType.Citizen ? "citizen" : "worker";
            RM.S.AvatarGender = gender == WorkerGender.Female ? "female" : "male";
            RM.S.Save();
            RM.Api.EnsureCitizen(_ => { });
        }

        /// <summary>
        /// Registers a local on-device YOLO11s scan onto POST /api/v1/scans (triggers Pollueur WebSocket event).
        /// </summary>
        public void RegisterScan(WasteType category, float confidence, string customHash = null, Action<string> onScanId = null)
        {
            RM.Ensure();
            _lastScanType = category;
            string phash = string.IsNullOrEmpty(customHash)
                ? ("unity-" + ToBackendMaterial(category) + "-" + DateTime.UtcNow.Ticks)
                : customHash;

            RM.Api.EnsureCitizen(cid =>
            {
                if (string.IsNullOrEmpty(cid)) { onScanId?.Invoke(null); return; }
                var req = new ScanCreate
                {
                    citizen_id = cid,
                    material = ToBackendMaterial(category),
                    confidence = Mathf.Clamp01(confidence),
                    image_phash = phash
                };
                RM.Api.PostJson(ApiPaths.Scans, JsonUtility.ToJson(req), raw =>
                {
                    try
                    {
                        var dto = JsonUtility.FromJson<ScanDto>(raw);
                        if (dto != null && !string.IsNullOrEmpty(dto.scan_id))
                        {
                            _lastScanId = dto.scan_id;
                            onScanId?.Invoke(dto.scan_id);
                            return;
                        }
                    }
                    catch { }
                    onScanId?.Invoke(null);
                }, _ => onScanId?.Invoke(null));
            });
        }

        private void HandleLocalWasteSorted(WasteType chosen, bool ok, int deltaPts)
        {
            if (RM.Api == null || string.IsNullOrEmpty(_lastScanId)) return;
            string scanId = _lastScanId;
            _lastScanId = null;
            string body = "{\"chosen_bin\":\"" + ToBackendMaterial(chosen) + "\",\"time_ms\":1850}";
            RM.Api.PostJson(ApiPaths.Scans + "/" + scanId + "/sort", body, _ =>
            {
                RM.Api.GetProgress(SyncProgressToSandbox, _2 => { });
            }, _ => { });
        }

        /// <summary>
        /// Submits Photo+GPS pickup bag via POST /api/v1/bags (triggers n8n bag_created + Barbecha Collector portal).
        /// </summary>
        public void SubmitBagPickup(WasteType category, double lat, double lon, float weightKg, Action<string, bool> onDone)
        {
            RM.Ensure();
            RM.Api.CreateBag(ToBackendMaterial(category), Mathf.Max(0.5f, weightKg), lat, lon, null, raw =>
            {
                try
                {
                    var dto = JsonUtility.FromJson<BagDto>(raw);
                    bool offline = raw != null && raw.Contains("\"offline\":true");
                    if (dto != null && !string.IsNullOrEmpty(dto.bag_id))
                    {
                        onDone?.Invoke(dto.bag_id, !offline);
                        return;
                    }
                }
                catch { }
                onDone?.Invoke("local-bag", false);
            }, _ => onDone?.Invoke("local-bag", false));
        }

        /// <summary>
        /// Encodes a Texture (Webcam, RenderTexture, or Photo) to JPG and sends to POST /api/v1/vision/classify (YOLO + CLIP).
        /// </summary>
        public void ClassifyWithBackendServer(Texture tex, Action<ClassifyResult, string> onDone)
        {
            if (tex == null) { onDone?.Invoke(null, "Texture vide"); return; }
            RM.Ensure();
            byte[] jpg = EncodeTextureToJpg(tex);
            if (jpg == null || jpg.Length == 0) { onDone?.Invoke(null, "Encodage JPEG impossible"); return; }

            RM.Api.ClassifyWaste(jpg, res => onDone?.Invoke(res, null), err => onDone?.Invoke(null, err));
        }

        public void ReportWorkerUnwell(string reason = "heat_fatigue")
        {
            RM.Ensure();
            string wid = string.IsNullOrEmpty(RM.S.WorkerId) ? "w-am-salah" : RM.S.WorkerId;
            string json = "{\"worker_id\":\"" + wid + "\",\"symptoms\":\"" + reason + "\",\"severity\":\"mild\"}";
            RM.Api.PostJson("/api/v1/workers/" + wid + "/unwell", json, _ =>
            {
                _controller?.RaiseStatus("Alerte Bien-Être envoyée à Rafiq & n8n · Zone d'ombre activée !");
            }, _ =>
            {
                _controller?.RaiseStatus("Mode hors-ligne : pause repos Barbecha activée localement.");
            });
        }

        public void OpenCollaboratorDashboard()
        {
            RM.Ensure();
            SceneFlow.OpenDashboard();
        }

        public void OpenSettingsModal()
        {
            RM.Ensure();
            TopBar.I?.ToggleSettings();
        }

        public void OpenCampaignFlow()
        {
            RM.Ensure();
            if (Application.CanStreamedLevelBeLoaded(SceneFlow.S1))
                SceneFlow.Go(SceneFlow.S1);
            else
                _controller?.RaiseStatus("Ajoutez S1_RoleSelect aux Build Settings via menu ReMedina > Set Build Scene List.");
        }

        private void SyncProgressToSandbox(PointsResult p)
        {
            if (p == null || _controller == null) return;
            if (RM.Api != null && RM.Api.LastProgress != null && RM.Api.LastProgress.collective != null)
            {
                float streetPct = RM.Api.LastProgress.collective.street_progress_pct;
                if (streetPct > 0.1f && _envController != null)
                    _envController.SetRestorationProgress(Mathf.Max(_envController.RestorationProgress, streetPct / 100f));
            }
        }

        private void HandleBackendWsEvent(string type, string json)
        {
            if (string.IsNullOrEmpty(type)) return;
            switch (type)
            {
                case "bag_collected":
                    _controller?.NotifyGarbageDeposited(8.0f, 2.0f);
                    _controller?.RaiseStatus("Serveur ReMedina : Un Barbecha a validé un sac QR !");
                    break;
                case "heat_alert":
                    _controller?.SetHeatwave(true);
                    _heatController?.SetHeatLevel(Contracts.HeatLevel.Dangerous);
                    _controller?.RaiseStatus("Agent Heat Guardian (n8n) : Alerte Canicule active dans la Médina !");
                    break;
                case "street_progress":
                    RM.Api?.GetProgress(SyncProgressToSandbox, _ => { });
                    break;
                case "boss_defeated":
                    _controller?.RaiseStatus("Félicitations ! Boss hebdomadaire vaincu collectivement (5 Go débloqués) !");
                    break;
                case "new_week":
                    _controller?.RaiseStatus("Nouvelle semaine lancée sur le serveur ReMedina !");
                    break;
            }
        }

        private static byte[] EncodeTextureToJpg(Texture src)
        {
            if (src is Texture2D t2 && t2.isReadable)
            {
                try { return t2.EncodeToJPG(85); } catch { }
            }
            int w = Mathf.Min(src.width, 640);
            int h = Mathf.Min(src.height, 640);
            var rt = RenderTexture.GetTemporary(w, h, 0, RenderTextureFormat.ARGB32);
            var prev = RenderTexture.active;
            Graphics.Blit(src, rt);
            RenderTexture.active = rt;
            var copy = new Texture2D(w, h, TextureFormat.RGB24, false);
            copy.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            copy.Apply();
            byte[] bytes = copy.EncodeToJPG(85);
            RenderTexture.active = prev;
            RenderTexture.ReleaseTemporary(rt);
            Destroy(copy);
            return bytes;
        }
    }
}
