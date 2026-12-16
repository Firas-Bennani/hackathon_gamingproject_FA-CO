// ReMedina — example: how a scene talks to the backend through Core (RM.Api / RM.Events / RM.S).
using UnityEngine;

namespace ReMedina
{
    public class ExampleUsage : MonoBehaviour
    {
        private void Start()
        {
            // Core boots itself (RuntimeInitializeOnLoadMethod); RM.S.ServerUrl comes from Settings (gear) or
            // StreamingAssets/remedina_config.json ({"server_url":"http://192.168.100.3:8000"}).
            RM.Api.Health(ok => Debug.Log("server up: " + ok), err => Debug.Log("server down: " + err));

            // 1) photo -> classification (multipart field "image", 20 s timeout)
            byte[] jpg = PhoneCamera.CaptureJpg();
            RM.Api.ClassifyWaste(jpg, r => Debug.Log($"{r.material} {r.confidence:0.00}"), e => Debug.Log("classify failed: " + e));

            // 2) mission task done -> points (never fails: offline = local points + toast)
            RM.Api.ReportTask("m-week1", "T1", p => Debug.Log($"+{p.delta} -> {p.player_points} pts (offline={p.offline})"), null);

            // 3) bag hand-over with GPS
            PhoneGps.Get((lat, lon, real) =>
                RM.Api.CreateBag("pet", 1.2f, lat, lon, null, json => Debug.Log("bag: " + json), e => Debug.Log(e)));

            // 4) live events (WebSocket, falls back to polling /api/v1/admin/ws-events every 2 s)
            RM.Events.OnEvent += (type, json) => Debug.Log("event " + type + ": " + json);
            RM.Events.Connect("bab-souika");

            // 5) boss / rewards / new week (raw JSON)
            RM.Api.GetBossProgress(json => Debug.Log(json), e => Debug.Log(e));
            RM.Api.GetRewards(json => Debug.Log(json), e => Debug.Log(e));
        }
    }
}
