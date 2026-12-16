// ReMedina — live neighbourhood events: WebSocket (System.Net.WebSockets, no package) with a 2 s HTTP polling fallback.
using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;

namespace ReMedina
{
    public class ReMedinaEvents : MonoBehaviour
    {
        /// <summary>(type, raw JSON). Always raised on the main thread.</summary>
        public event Action<string, string> OnEvent;
        public bool Connected => _ws != null && _ws.State == WebSocketState.Open;
        public bool Polling { get; private set; }
        public const float PollSeconds = 2f;

        private ClientWebSocket _ws;
        private CancellationTokenSource _cts;
        private readonly ConcurrentQueue<string> _inbox = new ConcurrentQueue<string>();
        private string _nb;
        private string _lastPolled;   // last event seen by polling (dedupe)
        private bool _pollPrimed;

        /// <summary>Start listening (idempotent). Called automatically by scenes that subscribe; safe to call again.</summary>
        public void Connect(string nb = null)
        {
            nb = nb ?? RM.NeighbourhoodId;
            if (_nb == nb && (_ws != null || Polling)) return;
            _nb = nb;
            StopAllCoroutines();
            StartCoroutine(Run());
        }

        public void Disconnect()
        {
            StopAllCoroutines();
            Polling = false;
            try { _cts?.Cancel(); } catch { }
            _ws = null; _nb = null;
        }

        private IEnumerator Run()
        {
            while (true)
            {
                // 1) try the WebSocket
                string wsUrl = RM.S.ServerUrl.Replace("https://", "wss://").Replace("http://", "ws://") + "/ws/neighbourhood/" + _nb;
                _cts = new CancellationTokenSource();
                var ws = new ClientWebSocket();
                Task t = null;
                try { t = ws.ConnectAsync(new Uri(wsUrl), _cts.Token); } catch (Exception e) { Debug.LogWarning("[ReMedina] ws " + e.Message); }
                float t0 = Time.realtimeSinceStartup;
                while (t != null && !t.IsCompleted && Time.realtimeSinceStartup - t0 < 4f) yield return null;
                if (t != null && t.IsCompleted && !t.IsFaulted && ws.State == WebSocketState.Open)
                {
                    _ws = ws; Polling = false;
                    Debug.Log("[ReMedina] WebSocket connected " + wsUrl);
                    var cts = _cts;
                    Task.Run(() => ReceiveLoop(ws, cts.Token));
                    while (ws.State == WebSocketState.Open) yield return new WaitForSeconds(0.5f);
                    _ws = null;
                    Debug.LogWarning("[ReMedina] WebSocket closed, falling back to polling");
                }
                else
                {
                    try { _cts.Cancel(); ws.Dispose(); } catch { }
                }
                // 2) polling fallback for ~20 s, then retry the socket
                Polling = true;
                for (int i = 0; i < 10; i++)
                {
                    bool done = false;
                    RM.Api.Get(ApiPaths.WsEventsPoll, body => { HandlePoll(body); done = true; }, e => done = true);
                    float p0 = Time.realtimeSinceStartup;
                    while (!done && Time.realtimeSinceStartup - p0 < 10f) yield return null;
                    yield return new WaitForSeconds(PollSeconds);
                }
            }
        }

        private async Task ReceiveLoop(ClientWebSocket ws, CancellationToken ct)
        {
            var buf = new byte[16384];
            var sb = new StringBuilder();
            try
            {
                while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
                {
                    var r = await ws.ReceiveAsync(new ArraySegment<byte>(buf), ct);
                    if (r.MessageType == WebSocketMessageType.Close) break;
                    sb.Append(Encoding.UTF8.GetString(buf, 0, r.Count));
                    if (r.EndOfMessage) { _inbox.Enqueue(sb.ToString()); sb.Clear(); }
                }
            }
            catch (Exception) { }
            try { if (ws.State == WebSocketState.Open) await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "", CancellationToken.None); } catch { }
            try { ws.Abort(); } catch { }
        }

        private void HandlePoll(string body)
        {
            var items = SplitJsonArray(body);
            if (items.Count == 0) { _pollPrimed = true; return; }
            int start = 0;
            if (!_pollPrimed) { start = items.Count; _pollPrimed = true; }          // ignore history on first poll
            else if (_lastPolled != null)
            {
                int idx = items.LastIndexOf(_lastPolled);
                start = idx >= 0 ? idx + 1 : 0;
            }
            for (int i = start; i < items.Count; i++) _inbox.Enqueue(items[i]);
            _lastPolled = items[items.Count - 1];
        }

        private void Update()
        {
            while (_inbox.TryDequeue(out var json))
            {
                string type = "";
                try { type = JsonUtility.FromJson<WsEvent>(json)?.type ?? ""; } catch { }
                try { OnEvent?.Invoke(type, json); } catch (Exception e) { Debug.LogException(e); }
            }
        }

        private void OnDestroy() { try { _cts?.Cancel(); } catch { } }

        /// <summary>Splits a top-level JSON array of objects into object strings (JsonUtility cannot parse arrays).</summary>
        public static List<string> SplitJsonArray(string json)
        {
            var list = new List<string>();
            if (string.IsNullOrEmpty(json)) return list;
            int depth = 0, start = -1; bool inStr = false, esc = false;
            for (int i = 0; i < json.Length; i++)
            {
                char c = json[i];
                if (inStr) { if (esc) esc = false; else if (c == '\\') esc = true; else if (c == '"') inStr = false; continue; }
                if (c == '"') inStr = true;
                else if (c == '{') { if (depth == 0) start = i; depth++; }
                else if (c == '}') { depth--; if (depth == 0 && start >= 0) { list.Add(json.Substring(start, i - start + 1)); start = -1; } }
            }
            return list;
        }
    }
}
