// ReMedina — HTTP client for the backend (UnityWebRequest, 8 s timeout, 20 s for images, offline-safe, main-thread callbacks).
using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Networking;

namespace ReMedina
{
    /// <summary>Backend paths used by the typed helpers (adjust here if the backend renames them).</summary>
    public static class ApiPaths
    {
        public const string Health = "/health";
        public const string Citizens = "/api/v1/citizens";                       // POST create, GET /{id}
        public const string Classify = "/api/v1/vision/classify";                // multipart field "image"
        public const string Scans = "/api/v1/scans";
        public const string Bags = "/api/v1/bags";
        public static string Progress(string citizenId) => "/api/v1/citizens/" + citizenId + "/progress"; // individual + collective
        public const string Neighbourhood = "/api/v1/neighbourhoods/";           // GET + nb (boss progress)
        public const string Rewards = "/api/v1/rewards";
        public static string Redeem(string citizenId) => "/api/v1/citizens/" + citizenId + "/redeem";
        public static string NewWeek(string nb) => "/api/v1/neighbourhoods/" + nb + "/new-week";
        public const string WsEventsPoll = "/api/v1/admin/ws-events";
    }

    public class ReMedinaApi : MonoBehaviour
    {
        public const int TimeoutS = 8;
        public const int ImageTimeoutS = 20;
        public const int LocalPointsPerTask = 10;

        public bool Online; // last call succeeded

        private string Url(string path)
        {
            string baseUrl = (RM.S != null ? RM.S.ServerUrl : "http://127.0.0.1:8000").TrimEnd('/');
            if (path.StartsWith("http")) return path;
            return baseUrl + (path.StartsWith("/") ? path : "/" + path);
        }

        // ---------------- raw calls ----------------
        public void Get(string path, Action<string> ok, Action<string> err)
        {
            StartCoroutine(Send(UnityWebRequest.Get(Url(path)), TimeoutS, ok, err));
        }

        public void PostJson(string path, string json, Action<string> ok, Action<string> err)
        {
            var req = new UnityWebRequest(Url(path), "POST");
            req.uploadHandler = new UploadHandlerRaw(System.Text.Encoding.UTF8.GetBytes(string.IsNullOrEmpty(json) ? "{}" : json));
            req.downloadHandler = new DownloadHandlerBuffer();
            req.SetRequestHeader("Content-Type", "application/json");
            StartCoroutine(Send(req, TimeoutS, ok, err));
        }

        /// <summary>Multipart upload; the image goes in field "file" unless fileField is given.</summary>
        public void PostImage(string path, byte[] jpg, Dictionary<string, string> fields, Action<string> ok, Action<string> err)
            => PostImage(path, jpg, fields, ok, err, "file");

        public void PostImage(string path, byte[] jpg, Dictionary<string, string> fields, Action<string> ok, Action<string> err, string fileField)
        {
            var form = new WWWForm();
            if (fields != null) foreach (var kv in fields) form.AddField(kv.Key, kv.Value ?? "");
            if (jpg != null) form.AddBinaryData(fileField, jpg, "photo.jpg", "image/jpeg");
            StartCoroutine(Send(UnityWebRequest.Post(Url(path), form), ImageTimeoutS, ok, err));
        }

        private IEnumerator Send(UnityWebRequest req, int timeout, Action<string> ok, Action<string> err)
        {
            using (req)
            {
                req.timeout = timeout;
                yield return req.SendWebRequest();
                if (req.result == UnityWebRequest.Result.Success)
                {
                    Online = true;
                    string body = req.downloadHandler != null ? req.downloadHandler.text : "";
                    try { ok?.Invoke(body); } catch (Exception e) { Debug.LogException(e); }
                }
                else
                {
                    // HTTP error answer = server reachable
                    Online = req.result == UnityWebRequest.Result.ProtocolError;
                    string msg = req.result == UnityWebRequest.Result.ProtocolError
                        ? "HTTP " + req.responseCode + " " + Short(req.downloadHandler != null ? req.downloadHandler.text : "")
                        : "offline (" + req.error + ")";
                    Debug.LogWarning("[ReMedina] " + req.method + " " + req.url + " -> " + msg);
                    try { err?.Invoke(msg); } catch (Exception e) { Debug.LogException(e); }
                }
            }
        }

        private static string Short(string s) => string.IsNullOrEmpty(s) ? "" : (s.Length > 120 ? s.Substring(0, 120) : s);

        private static T Parse<T>(string json) where T : class
        {
            try { return JsonUtility.FromJson<T>(json); } catch { return null; }
        }

        // ---------------- typed helpers ----------------
        public void Health(Action<string> ok, Action<string> err) => Get(ApiPaths.Health, ok, err);

        /// <summary>Creates the citizen on the backend the first time (Session.CitizenId), then calls next.</summary>
        private List<Action<string>> _citizenWaiters;

        public void EnsureCitizen(Action<string> next)
        {
            if (_citizenChecked && !string.IsNullOrEmpty(RM.S.CitizenId)) { next?.Invoke(RM.S.CitizenId); return; }
            if (_citizenWaiters != null) { _citizenWaiters.Add(next); return; }   // check/creation already in flight
            _citizenWaiters = new List<Action<string>> { next };
            Action done = () =>
            {
                var w = _citizenWaiters; _citizenWaiters = null;
                foreach (var cb in w) { try { cb?.Invoke(RM.S.CitizenId); } catch (Exception ex) { Debug.LogException(ex); } }
            };
            if (!string.IsNullOrEmpty(RM.S.CitizenId))
            {
                // configured / saved id: keep it unless the backend says 404 (then create a new citizen)
                string id = RM.S.CitizenId;
                Get(ApiPaths.Citizens + "/" + id, r => { _citizenChecked = true; done(); }, e =>
                {
                    if (e.StartsWith("HTTP 404")) { RM.S.CitizenId = ""; CreateCitizen(done); }
                    else done();   // offline: keep the id, check again next time
                });
                return;
            }
            CreateCitizen(done);
        }

        private bool _citizenChecked;

        private void CreateCitizen(Action done)
        {
            var body = new CitizenCreate { display_name = RM.S.DisplayName, neighbourhood_id = RM.NeighbourhoodId };
            PostJson(ApiPaths.Citizens, JsonUtility.ToJson(body), r =>
            {
                var c = Parse<CitizenDto>(r);
                if (c != null && !string.IsNullOrEmpty(c.citizen_id)) { RM.S.CitizenId = c.citizen_id; RM.S.Save(); _citizenChecked = true; }
                done();
            }, e => done());
        }

        public void ClassifyWaste(byte[] jpg, Action<ClassifyResult> ok, Action<string> err)
        {
            PostImage(ApiPaths.Classify, jpg, null, r =>
            {
                var c = Parse<ClassifyResult>(r);
                if (c == null) err?.Invoke("bad classify answer");
                else ok?.Invoke(c);   // check c.status: sure | unsure (show c.guesses) | none
            }, err, "image");
        }

        /// <summary>Hand over a bag: registers a scan for the material then POST /bags. ok gets the raw /bags JSON (BagDto).
        /// Offline: ok gets a local JSON {"bag_id":"local-...","status":"waiting","offline":true} and a toast is shown.</summary>
        public void CreateBag(string material, float weightKg, double lat, double lon, byte[] selfieJpg, Action<string> ok, Action<string> err)
        {
            Action offline = () =>
            {
                UiKit.Toast("Offline — saved locally");
                ok?.Invoke("{\"bag_id\":\"local-" + DateTime.Now.Ticks + "\",\"status\":\"waiting\",\"expected_points\":" +
                           Mathf.RoundToInt(weightKg * 10) + ",\"offline\":true}");
            };
            EnsureCitizen(cid =>
            {
                if (string.IsNullOrEmpty(cid)) { offline(); return; }
                var scan = new ScanCreate { citizen_id = cid, material = material, confidence = 0.9f, image_phash = "game-" + DateTime.Now.Ticks };
                PostJson(ApiPaths.Scans, JsonUtility.ToJson(scan), sr =>
                {
                    var s = Parse<ScanDto>(sr);
                    var bag = new BagCreate { citizen_id = cid, scan_ids = s != null && s.scan_id != null ? new[] { s.scan_id } : new string[0],
                                              lat = lat, lon = lon, weight_kg = weightKg, material = material };
                    PostJson(ApiPaths.Bags, JsonUtility.ToJson(bag), ok, e => { if (Online) err?.Invoke(e); else offline(); });
                }, e => { if (Online) err?.Invoke(e); else offline(); });
            });
            // selfieJpg is optional proof; kept for the API shape (not uploaded by the v1 backend).
        }

        /// <summary>Report a finished task (T1..T4). The backend has no task endpoint (its points come from scans, sorts
        /// and bags): the game awards LocalPointsPerTask locally, then refreshes the collective part from
        /// GET /citizens/{id}/progress. Never blocks: offline -> toast + ok(offline=true).</summary>
        public void ReportTask(string missionId, string taskId, Action<PointsResult> ok, Action<string> err)
        {
            RM.S.PlayerPoints += LocalPointsPerTask;
            RM.S.PlayerLevel = 1 + RM.S.PlayerPoints / 100;
            RM.S.Save();
            GetProgressInternal(p => { p.delta = LocalPointsPerTask; p.message = taskId; ok?.Invoke(p); }, true);
        }

        public static PointsResult LocalProgress() => new PointsResult
        {
            player_points = RM.S.PlayerPoints, player_level = RM.S.PlayerLevel,
            neighbourhood_points = RM.S.NeighbourhoodPoints, neighbourhood_level = RM.S.NeighbourhoodLevel, offline = true
        };

        /// <summary>Player (game points, local) + neighbourhood (backend collective). Offline -> local values, never err.</summary>
        public void GetProgress(Action<PointsResult> ok, Action<string> err) => GetProgressInternal(ok, false);

        /// <summary>Last raw /citizens/{id}/progress answer (individual + collective + boss), for HUDs that want more.</summary>
        public ProgressDto LastProgress;

        private void GetProgressInternal(Action<PointsResult> ok, bool addLocalNeighbourhood)
        {
            EnsureCitizen(cid =>
            {
                Action offline = () =>
                {
                    if (addLocalNeighbourhood)
                    {
                        RM.S.NeighbourhoodPoints += LocalPointsPerTask;
                        RM.S.NeighbourhoodLevel = 1 + RM.S.NeighbourhoodPoints / 500;
                        RM.S.Save();
                        UiKit.Toast("Offline — saved locally");
                    }
                    ok?.Invoke(LocalProgress());
                };
                if (string.IsNullOrEmpty(cid)) { offline(); return; }
                Get(ApiPaths.Progress(cid), r =>
                {
                    var pr = Parse<ProgressDto>(r);
                    if (pr == null || pr.collective == null) { offline(); return; }
                    LastProgress = pr;
                    RM.S.NeighbourhoodPoints = pr.collective.collective_points + RM.S.LocalNeighbourhoodBonus(addLocalNeighbourhood ? LocalPointsPerTask : 0);
                    RM.S.NeighbourhoodLevel = Mathf.Max(1, pr.collective.collective_level);
                    if (pr.collective.week_no > 0) RM.S.Week = pr.collective.week_no;
                    RM.S.Save();
                    if (pr.individual != null)
                    {
                        // RM.S.PlayerPoints is the game wallet (local task points, shop spends). Backend credited points
                        // are added once, when they grow (worker confirmed a bag); decreases (server-side redeem) are
                        // already mirrored locally by the scenes, so they are ignored here.
                        int seen = RM.S.ServerPointsSeen;
                        if (seen < 0) seen = 0;
                        if (pr.individual.points > seen) RM.S.PlayerPoints += pr.individual.points - seen;
                        RM.S.ServerPointsSeen = pr.individual.points;
                        RM.S.PlayerLevel = Mathf.Max(1 + RM.S.PlayerPoints / 100, pr.individual.level);
                        RM.S.Save();
                    }
                    var p = LocalProgress(); p.offline = false;
                    ok?.Invoke(p);
                }, e => offline());
            });
        }

        public void GetBossProgress(Action<string> ok, Action<string> err) => Get(ApiPaths.Neighbourhood + RM.NeighbourhoodId, ok, err);
        public void GetRewards(Action<string> ok, Action<string> err) => EnsureCitizen(cid => Get(ApiPaths.Rewards + "?citizen_id=" + cid, ok, err));

        public void Redeem(string rewardId, Action<string> ok, Action<string> err)
        {
            EnsureCitizen(cid => PostJson(ApiPaths.Redeem(cid), JsonUtility.ToJson(new RedeemReq { reward_id = rewardId }), ok, err));
        }

        public void NewWeek(Action<string> ok, Action<string> err)
        {
            PostJson(ApiPaths.NewWeek(RM.NeighbourhoodId), "{}", r => { RM.S.Week++; RM.S.Save(); ok?.Invoke(r); },
                     e => { RM.S.Week++; RM.S.Save(); err?.Invoke(e); });
        }
    }
}
