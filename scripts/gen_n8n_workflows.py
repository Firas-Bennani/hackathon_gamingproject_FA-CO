"""Generate importable n8n workflow JSON (n8n 1.x format) + test payloads.

  .venv/Scripts/python scripts/gen_n8n_workflows.py

EVERY generated workflow is "TO VERIFY IN EDITOR": node parameters change between n8n versions (spec §15).
Open each one in the n8n editor, run it with its payload from n8n/test_payloads/, fix, then re-export over the file.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rafiq"))
from envload import load_env  # noqa: E402

load_env()  # repo-root .env (python-dotenv), whatever the current directory
WF_DIR = ROOT / "n8n" / "workflows"
PAYLOAD_DIR = ROOT / "n8n" / "test_payloads"
NS = uuid.UUID("6f1c7a52-6f0e-4bb4-9d7e-2f1f3c0a0e11")
VERIFY = "TO VERIFY IN EDITOR"


def uid(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


def node(wf: str, name: str, type_: str, version: float, pos: tuple[int, int], params: dict, **extra) -> dict:
    n = {"parameters": params, "id": uid(wf, name), "name": name, "type": type_, "typeVersion": version,
         "position": list(pos)}
    n.update(extra)
    return n


def link(*targets: str) -> list[dict]:
    return [{"node": t, "type": "main", "index": 0} for t in targets]


def sticky(wf: str, text: str, pos=(-460, -260), w=420, h=300) -> dict:
    return node(wf, "README", "n8n-nodes-base.stickyNote", 1, pos, {"content": text, "height": h, "width": w})


def webhook(wf: str, name: str, path: str, pos, response_mode: str = "responseNode") -> dict:
    return node(wf, name, "n8n-nodes-base.webhook", 2, pos,
                {"httpMethod": "POST", "path": path, "responseMode": response_mode, "options": {}},
                webhookId=uid(wf, name, "webhook"))


def if_node(wf: str, name: str, pos, conditions: list[dict]) -> dict:
    return node(wf, name, "n8n-nodes-base.if", 2, pos, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
            "conditions": [{"id": uid(wf, name, str(i)), **c} for i, c in enumerate(conditions)],
            "combinator": "and"},
        "options": {}})


def cond_equals(left: str, right: str) -> dict:
    return {"leftValue": left, "rightValue": right, "operator": {"type": "string", "operation": "equals"}}


def cond_exists(left: str) -> dict:
    return {"leftValue": left, "rightValue": "", "operator": {"type": "string", "operation": "exists", "singleValue": True}}


def cond_true(left: str) -> dict:
    return {"leftValue": left, "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}


def http_backend(wf: str, name: str, pos, path_expr: str, body_expr: str, method="POST", timeout_ms=1500) -> dict:
    p = {"method": method, "url": "={{ $env.RELOOP_BACKEND_URL }}" + path_expr,
         "sendHeaders": True,
         "headerParameters": {"parameters": [{"name": "X-ReLoop-Key", "value": "={{ $env.RELOOP_SHARED_SECRET }}"}]},
         "options": {"timeout": timeout_ms}}
    if method == "POST":
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body_expr})
    return node(wf, name, "n8n-nodes-base.httpRequest", 4.2, pos, p, onError="continueErrorOutput")


def respond(wf: str, name: str, pos, body: str | None = None, code: int = 200) -> dict:
    if body is None:
        return node(wf, name, "n8n-nodes-base.respondToWebhook", 1.1, pos,
                    {"respondWith": "firstIncomingItem", "options": {"responseCode": code}})
    return node(wf, name, "n8n-nodes-base.respondToWebhook", 1.1, pos,
                {"respondWith": "json", "responseBody": body, "options": {"responseCode": code}})


# n8n Anthropic credential created from .env by start_n8n / setup (decision #64): referenced by id, never the key.
ANTHROPIC_CREDENTIAL = {"id": "rmdnAnthropic0001", "name": "Anthropic (ReMedina n8n, delete after hackathon)"}


def workflow_id(fname: str) -> str:
    """Stable 16-char id so a re-import overwrites the same workflow instead of creating a copy."""
    return "rmdn" + uuid.uuid5(NS, "workflow/" + fname).hex[:12]


def workflow(name: str, nodes: list[dict], connections: dict, tags: list[str], note: str) -> dict:
    return {"id": workflow_id(name), "name": f"ReMedina - {note} [{name}]", "nodes": nodes,
            "connections": connections, "active": False,
            "settings": {"executionOrder": "v1"}, "pinData": {},
            "meta": {"reloop": {"status": VERIFY, "note": note, "generated_by": "scripts/gen_n8n_workflows.py"}},
            "tags": []}


# ------------------------------------------------------------------ tool workflows (§10.3)
TOOLS = [
    # file, webhook path, backend tool, required fields, test payload
    ("wf_tool_profile", "rafiq/profile", "get_worker_profile", ["worker_id"], {"worker_id": "w-am-salah"}),
    ("wf_tool_availability", "rafiq/availability", "set_availability", ["worker_id"],
     {"worker_id": "w-am-salah", "available": True, "area": "bab-souika"}),
    ("wf_tool_heat", "rafiq/heat", "get_heat_status", [], {"area": "bab-souika"}),
    ("wf_tool_missions", "rafiq/missions", "list_available_missions", ["worker_id"], {"worker_id": "w-am-salah"}),
    ("wf_tool_price", "rafiq/price", "get_price_breakdown", ["mission_id"], {"mission_id": "REPLACE_WITH_MISSION_ID"}),
    ("wf_tool_accept", "rafiq/accept", "accept_mission", ["mission_id"],
     {"mission_id": "REPLACE_WITH_MISSION_ID", "worker_id": "w-am-salah"}),
    ("wf_tool_decline", "rafiq/decline", "decline_mission", ["mission_id"],
     {"mission_id": "REPLACE_WITH_MISSION_ID", "worker_id": "w-am-salah"}),
    ("wf_tool_contest", "rafiq/contest", "contest_price", ["mission_id"],
     {"mission_id": "REPLACE_WITH_MISSION_ID", "worker_id": "w-am-salah", "reason_text": "el mizen kan akther"}),
    ("wf_tool_unwell", "rafiq/unwell", "report_unwell", ["worker_id"],
     {"worker_id": "w-karim", "area_or_coords": "bab-souika", "severity": "mild",
      "worker_words": "ma nhessech rou7i labes"}),
    ("wf_tool_shade", "rafiq/shade", "find_shade", [], {"area_or_coords": "36.8046,10.1690"}),
    ("wf_tool_end", "rafiq/end", "end_call", [],
     {"worker_id": "w-am-salah", "summary": "Accepted the Bab Souika mission.", "outcome": "accepted",
      "tools_called": ["list_available_missions", "accept_mission"], "duration_s": 95}),
    # Parts B / D / F (decisions #50-#55)
    ("wf_tool_nearby", "rafiq/nearby", "find_missions_nearby", ["worker_id"],
     {"worker_id": "w-am-salah", "area_or_coords": "bab-souika"}),
    ("wf_tool_notify", "rafiq/notify", "notify_when_available", ["worker_id"],
     {"worker_id": "w-am-salah", "area": "bab-souika", "until": "18:00"}),
    ("wf_tool_callback", "rafiq/callback", "request_human_callback", ["worker_id"],
     {"worker_id": "w-am-salah", "topic": "asks how to register with the CNSS", "urgency": "normal"}),
    ("wf_tool_context", "rafiq/context", "get_worker_context", ["worker_id"], {"worker_id": "w-am-salah"}),
    ("wf_tool_earnings", "rafiq/earnings", "get_earnings", ["worker_id"], {"worker_id": "w-am-salah"}),
    ("wf_tool_pause", "rafiq/pause", "pause_my_mission", ["worker_id"],
     {"worker_id": "w-am-salah", "reason": "cart broken"}),
    ("wf_tool_delivery_summary", "rafiq/delivery-summary", "get_delivery_summary", ["mission_id"],
     {"mission_id": "REPLACE_WITH_DELIVERED_MISSION_ID"}),
    # collaborator platform (decision #67): the worker's yes / no in the payment_check call
    ("wf_tool_cash_received", "rafiq/cash-received", "confirm_cash_received", ["mission_id"],
     {"mission_id": "REPLACE_WITH_CASH_DECLARED_MISSION_ID", "worker_id": "w-am-salah", "received": True,
      "via": "voice"}),
]


# ------------------------------------------------------------------ wf_event_payment_check (decision #67)
def payment_check_event() -> dict:
    """Backend event 'payment_check' (a collaborator declared the cash payment) -> Pipecat /calls/start with
    reason=payment_check. Answers 502 if Pipecat is unreachable so the backend makes the direct call itself."""
    wf = "wf_event_payment_check"
    nodes = [
        sticky(wf, f"## {wf}  ({VERIFY})\nTrigger: backend event `events/payment_check` {{mission_id, worker_id, amount}} "
                   "after a collaborator clicked 'I paid the worker in cash'.\n1. Check secret. 2. Ask Pipecat to call "
                   "the worker (reason=payment_check): Rafiq says the amounts and asks 'did you receive X dinars in "
                   "cash?' (yes/no or keypad 1/2 -> tool confirm_cash_received).\nPipecat down -> 502 -> the backend "
                   "calls PIPECAT_CALLS_URL directly (never blocks the collaborator).", w=520, h=300),
        webhook(wf, "Event payment_check", "events/payment_check", (0, 0)),
        if_node(wf, "Secret OK?", (220, 0), [cond_equals("={{ $json.headers['x-reloop-key'] }}",
                                                          "={{ $env.RELOOP_SHARED_SECRET }}")]),
        node(wf, "Start Rafiq call", "n8n-nodes-base.httpRequest", 4.2, (460, -100), {
            "method": "POST", "url": "={{ $env.PIPECAT_CALLS_URL }}", "sendBody": True, "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify({ worker_id: $json.body.worker_id, reason: 'payment_check', "
                        "mission_id: $json.body.mission_id }) }}",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "X-ReLoop-Key", "value": "={{ $env.RELOOP_SHARED_SECRET }}"}]},
            "options": {"timeout": 3000}}, onError="continueErrorOutput"),
        respond(wf, "Respond", (720, -180), '={"ok": true, "via": "n8n", "reason": "payment_check"}'),
        respond(wf, "Respond fallback", (720, 0),
                '={"ok": false, "error": "pipecat_unavailable", "fallback": "backend_direct_call"}', 502),
        respond(wf, "Respond 401", (460, 140), '={"ok": false, "error": "unauthorized"}', 401),
    ]
    conns = {
        "Event payment_check": {"main": [link("Secret OK?")]},
        "Secret OK?": {"main": [link("Start Rafiq call"), link("Respond 401")]},
        "Start Rafiq call": {"main": [link("Respond"), link("Respond fallback")]},
    }
    return workflow(wf, nodes, conns, ["reloop", "event"], "Payment check call after cash (collaborator platform)")


# ------------------------------------------------------------------ wf_event_bag_created (decision #71)
def bag_created_event() -> dict:
    """Backend event 'bag_created' (a citizen handed over a sorted bag in the game) -> secret check -> 200 ack.
    The execution in n8n is the visible proof that backend events reach n8n. Dispatch stays the morning step
    (POST /dispatch/run), so a game bag never reshuffles the demo mission by itself."""
    wf = "wf_event_bag_created"
    nodes = [
        sticky(wf, f"## {wf}  ({VERIFY})\nTrigger: backend event `events/bag_created` {{bag_id, neighbourhood_id, "
                   "items, handover_type}} after `POST /bags` in the game.\n1. Check secret. 2. Answer 200 (ack).\n"
                   "The bag becomes a mission at the next dispatch (`POST /dispatch/run`, morning step).", w=480, h=240),
        webhook(wf, "Event bag_created", "events/bag_created", (0, 0)),
        if_node(wf, "Secret OK?", (220, 0), [cond_equals("={{ $json.headers['x-reloop-key'] }}",
                                                          "={{ $env.RELOOP_SHARED_SECRET }}")]),
        respond(wf, "Respond", (460, -100),
                '={{ JSON.stringify({ ok: true, via: "n8n", event: "bag_created", bag_id: $json.body.bag_id }) }}'),
        respond(wf, "Respond 401", (460, 120), '={"ok": false, "error": "unauthorized"}', 401),
    ]
    conns = {
        "Event bag_created": {"main": [link("Secret OK?")]},
        "Secret OK?": {"main": [link("Respond"), link("Respond 401")]},
    }
    return workflow(wf, nodes, conns, ["reloop", "event"], "Game bag handed over (event ack)")


def tool_workflow(fname: str, path: str, tool: str, required: list[str]) -> dict:
    conds = [cond_equals("={{ $json.headers['x-reloop-key'] }}", "={{ $env.RELOOP_SHARED_SECRET }}")]
    conds += [cond_exists(f"={{{{ $json.body.{f} }}}}") for f in required]
    nodes = [
        sticky(fname, f"## {fname}  ({VERIFY})\nWebhook `POST /webhook/{path}` -> check X-ReLoop-Key + input -> "
                      f"backend `POST /rafiq/tools/{tool}` -> respond small JSON.\nNo LLM here (speed, determinism). "
                      "Error branch returns 502 so Rafiq falls back to the backend directly.\n"
                      "Needs env: RELOOP_BACKEND_URL, RELOOP_SHARED_SECRET (docker-compose)."),
        webhook(fname, "Webhook", path, (0, 0)),
        if_node(fname, "Secret + input OK?", (220, 0), conds),
        http_backend(fname, "Backend tool", (460, -100), f"/rafiq/tools/{tool}", "={{ JSON.stringify($json.body) }}"),
        respond(fname, "Respond", (720, -180)),
        respond(fname, "Respond fallback", (720, 0),
                '={"ok": false, "error": "backend_unavailable", "fallback": "call_backend_directly"}', 502),
        respond(fname, "Respond 401", (460, 140), '={"ok": false, "error": "unauthorized_or_bad_input"}', 401),
    ]
    conns = {
        "Webhook": {"main": [link("Secret + input OK?")]},
        "Secret + input OK?": {"main": [link("Backend tool"), link("Respond 401")]},
        "Backend tool": {"main": [link("Respond"), link("Respond fallback")]},
    }
    return workflow(fname, nodes, conns, ["reloop", "tool"], f"Rafiq tool {tool}")


# ------------------------------------------------------------------ wf_agent_heat_guardian (draft)
def heat_guardian() -> dict:
    wf = "wf_agent_heat_guardian"
    fallback_msgs = {  # Darija in Arabic script - TO REVIEW BY NATIVE SPEAKER
        "extreme": "رفيق معاك: السخانة برشة اليوم، الخدمة الكل موقوفة. ارتاح في الظل واشرب الماء. ما فما حتى عقوبة.",
        "dangerous": "رفيق معاك: السخانة خطيرة بين الثناش والأربعة. ما تخدمش في الوقت هذا، واشرب الماء.",
        "warm": "رفيق معاك: الطقس سخون شوية اليوم. هز معاك الماء والكاسكيت.",
        "normal": "رفيق معاك: الطقس باهي اليوم.",
    }
    nodes = [
        sticky(wf, f"## {wf}  ({VERIFY})\n1. Every 30 min: Open-Meteo apparent temperature (Bab Souika) -> backend "
                   "`POST /heat/evaluate` (backend decides level + pauses/moves missions + emits the game event).\n"
                   "2. Demo override: backend posts `events/heat_overridden` -> same alert branch.\n"
                   "3. If changed: short Darija alert (Claude Haiku, with a fixed fallback text) -> start a Rafiq call "
                   "per affected worker (Pipecat /calls/start) + SMS (TODO provider).\n"
                   "Credential to create: Anthropic API key (TEAM).", w=520, h=340),
        node(wf, "Every 30 min", "n8n-nodes-base.scheduleTrigger", 1.2, (0, 0),
             {"rule": {"interval": [{"field": "minutes", "minutesInterval": 30}]}}),
        webhook(wf, "Manual run (demo)", "agents/heat-guardian", (0, 160), "onReceived"),
        node(wf, "Open-Meteo", "n8n-nodes-base.httpRequest", 4.2, (240, 60), {
            "url": "https://api.open-meteo.com/v1/forecast",
            "sendQuery": True,
            "queryParameters": {"parameters": [
                {"name": "latitude", "value": "36.8046"}, {"name": "longitude", "value": "10.1690"},
                {"name": "current", "value": "apparent_temperature"}, {"name": "timezone", "value": "auto"}]},
            "options": {"timeout": 5000}}, onError="continueErrorOutput"),
        http_backend(wf, "Backend heat/evaluate", (480, 0), "/heat/evaluate",
                     "={{ JSON.stringify({ area: 'bab-souika', apparent_temp: $json.current.apparent_temperature }) }}",
                     timeout_ms=5000),
        node(wf, "Open-Meteo down (log)", "n8n-nodes-base.noOp", 1, (480, 200), {}),
        if_node(wf, "Level changed?", (720, 0), [cond_true("={{ $json.changed }}")]),
        webhook(wf, "Event heat_overridden", "events/heat_overridden", (480, 380), "onReceived"),
        node(wf, "Normalise override", "n8n-nodes-base.set", 3.4, (720, 380), {
            "mode": "manual", "assignments": {"assignments": [
                {"id": uid(wf, "a1"), "name": "level", "value": "={{ $json.body.level }}", "type": "string"},
                {"id": uid(wf, "a2"), "name": "affected_workers", "value": "={{ $json.body.affected_workers }}", "type": "array"},
                {"id": uid(wf, "a3"), "name": "area", "value": "={{ $json.body.area }}", "type": "string"}]},
            "options": {}}),
        node(wf, "Darija alert (Haiku)", "@n8n/n8n-nodes-langchain.chainLlm", 1.5, (980, 100), {
            "promptType": "define",
            "text": "=Heat level: {{ $json.level }}. Write ONE short sentence in Tunisian Darija (Arabic script, numbers "
                    "as words) telling informal waste collectors the heat level, that missions are adjusted, and that "
                    "refusing has no penalty. No price, no place, no time that is not given here.",
            "hasOutputParser": False}, onError="continueErrorOutput"),
        node(wf, "Claude Haiku", "@n8n/n8n-nodes-langchain.lmChatAnthropic", 1.3, (980, 300), {
            "model": {"__rl": True, "mode": "id", "value": "claude-haiku-5-5"},
            # Haiku 5.5: no temperature (non-default sampling params -> 400); thinking is on, so leave token room
            "options": {"maxTokensToSample": 600}}, credentials={"anthropicApi": ANTHROPIC_CREDENTIAL}),
        node(wf, "Fallback text", "n8n-nodes-base.code", 2, (1220, 240), {
            "jsCode": "const msgs = " + json.dumps(fallback_msgs, ensure_ascii=False) + ";\n"
                      "const level = $('Level changed?').first()?.json.level ?? $('Normalise override').first()?.json.level ?? 'normal';\n"
                      "return [{ json: { level, text: msgs[level] || msgs.normal, source: 'fallback' } }];"}),
        node(wf, "Workers to alert", "n8n-nodes-base.code", 2, (1460, 100), {
            "jsCode": "// TO VERIFY: affected_workers comes from /heat/evaluate or the heat_overridden event\n"
                      "let src;\ntry { src = $('Level changed?').first().json; } catch (e) { src = $('Normalise override').first().json; }\n"
                      "const text = $json.text || $json.response || '';\n"
                      "return (src.affected_workers || []).map(w => ({ json: { worker_id: w, reason: 'heat_alert', level: src.level, text } }));"}),
        node(wf, "Start Rafiq call", "n8n-nodes-base.httpRequest", 4.2, (1700, 100), {
            "method": "POST", "url": "={{ $env.PIPECAT_CALLS_URL }}", "sendBody": True, "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify({ worker_id: $json.worker_id, reason: 'heat_alert', level: $json.level }) }}",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "X-ReLoop-Key", "value": "={{ $env.RELOOP_SHARED_SECRET }}"}]},
            "options": {"timeout": 3000}}, onError="continueRegularOutput"),
        node(wf, "SMS (TODO provider)", "n8n-nodes-base.noOp", 1, (1940, 100), {}),
    ]
    conns = {
        "Every 30 min": {"main": [link("Open-Meteo")]},
        "Manual run (demo)": {"main": [link("Open-Meteo")]},
        "Open-Meteo": {"main": [link("Backend heat/evaluate"), link("Open-Meteo down (log)")]},
        "Backend heat/evaluate": {"main": [link("Level changed?"), []]},
        "Level changed?": {"main": [link("Darija alert (Haiku)"), []]},
        "Event heat_overridden": {"main": [link("Normalise override")]},
        "Normalise override": {"main": [link("Darija alert (Haiku)")]},
        "Darija alert (Haiku)": {"main": [link("Workers to alert"), link("Fallback text")]},
        "Fallback text": {"main": [link("Workers to alert")]},
        "Claude Haiku": {"ai_languageModel": [[{"node": "Darija alert (Haiku)", "type": "ai_languageModel", "index": 0}]]},
        "Workers to alert": {"main": [link("Start Rafiq call")]},
        "Start Rafiq call": {"main": [link("SMS (TODO provider)")]},
    }
    return workflow(wf, nodes, conns, ["reloop", "agent"], "Heat guardian (draft)")


# ------------------------------------------------------------------ wf_agent_wellbeing (draft)
def wellbeing() -> dict:
    wf = "wf_agent_wellbeing"
    nodes = [
        sticky(wf, f"## {wf}  ({VERIFY})\nTrigger: backend event `events/unwell_reported` (sent when Rafiq's tool "
                   "`report_unwell` runs; the backend has ALREADY returned the nearest shade and alerted the contact).\n"
                   "1. Check secret. 2. Claude Haiku classifies severity from the worker's words (can only UPGRADE "
                   "mild -> severe, never downgrade). 3. Severe: URGENT supervisor alert + instruction to call 190. "
                   "Mild: normal supervisor notification.\nCredentials (TEAM): Anthropic API key, SMTP or Telegram.",
               w=520, h=320),
        webhook(wf, "Event unwell_reported", "events/unwell_reported", (0, 0), "onReceived"),
        if_node(wf, "Secret OK?", (220, 0), [cond_equals("={{ $json.headers['x-reloop-key'] }}",
                                                          "={{ $env.RELOOP_SHARED_SECRET }}")]),
        node(wf, "Classify severity (Haiku)", "@n8n/n8n-nodes-langchain.chainLlm", 1.5, (460, -60), {
            "promptType": "define",
            "text": "=A Tunisian waste collector said (Darija, may be transcribed in Latin letters): "
                    "\"{{ $json.body.worker_words }}\".\nAnswer with exactly one word: severe if they mention fainting, "
                    "chest pain, confusion, vomiting, not able to stand or breathe; otherwise mild.",
            "hasOutputParser": False}, onError="continueErrorOutput"),
        node(wf, "Claude Haiku", "@n8n/n8n-nodes-langchain.lmChatAnthropic", 1.3, (460, 160), {
            "model": {"__rl": True, "mode": "id", "value": "claude-haiku-5-5"},
            "options": {"maxTokensToSample": 400}}, credentials={"anthropicApi": ANTHROPIC_CREDENTIAL}),
        node(wf, "Decide severity", "n8n-nodes-base.code", 2, (720, 0), {
            "jsCode": "const ev = $('Event unwell_reported').first().json.body;\n"
                      "const llm = String($json.text || $json.response || '').toLowerCase();\n"
                      "// never downgrade what the backend/Rafiq reported\n"
                      "const severe = ev.severity === 'severe' || llm.includes('severe');\n"
                      "return [{ json: { ...ev, severity_final: severe ? 'severe' : 'mild', llm_raw: llm } }];"}),
        if_node(wf, "Severe?", (960, 0), [cond_equals("={{ $json.severity_final }}", "severe")]),
        node(wf, "URGENT supervisor alert", "n8n-nodes-base.emailSend", 2.1, (1200, -100), {
            "fromEmail": "={{ $env.RELOOP_ALERT_FROM || 'remedina@example.org' }}",
            "toEmail": "={{ $env.RELOOP_SUPERVISOR_EMAIL || 'supervisor@example.org' }}",
            "subject": "=URGENT ReMedina: {{ $json.worker_name }} unwell (severe) - call 190",
            "emailFormat": "text",
            "text": "={{ $json.worker_name }} reported feeling unwell (SEVERE).\nWords: {{ $json.worker_words }}\n"
                    "Nearest shade: {{ $json.shade?.[0]?.name }}\nEmergency contact alerted: {{ $json.contact_alerted }}\n"
                    "ACTION: call the worker now; if no answer or fainting/chest pain: call 190 (SAMU).",
            "options": {}}, onError="continueRegularOutput", disabled=True),  # demo: no SMTP (decision #64)
        node(wf, "Supervisor notification", "n8n-nodes-base.emailSend", 2.1, (1200, 120), {
            "fromEmail": "={{ $env.RELOOP_ALERT_FROM || 'remedina@example.org' }}",
            "toEmail": "={{ $env.RELOOP_SUPERVISOR_EMAIL || 'supervisor@example.org' }}",
            "subject": "=ReMedina: {{ $json.worker_name }} unwell (mild)",
            "emailFormat": "text",
            "text": "={{ $json.worker_name }} feels unwell (mild). Words: {{ $json.worker_words }}. "
                    "Nearest shade: {{ $json.shade?.[0]?.name }}. Contact alerted: {{ $json.contact_alerted }}.",
            "options": {}}, onError="continueRegularOutput", disabled=True),  # alerts: GET /api/v1/admin/alerts
        node(wf, "Rejected (bad secret)", "n8n-nodes-base.noOp", 1, (460, 300), {}),
    ]
    conns = {
        "Event unwell_reported": {"main": [link("Secret OK?")]},
        "Secret OK?": {"main": [link("Classify severity (Haiku)"), link("Rejected (bad secret)")]},
        "Classify severity (Haiku)": {"main": [link("Decide severity"), link("Decide severity")]},
        "Claude Haiku": {"ai_languageModel": [[{"node": "Classify severity (Haiku)", "type": "ai_languageModel", "index": 0}]]},
        "Decide severity": {"main": [link("Severe?")]},
        "Severe?": {"main": [link("URGENT supervisor alert"), link("Supervisor notification")]},
    }
    return workflow(wf, nodes, conns, ["reloop", "agent"], "Wellbeing / emergency (draft)")


def main() -> None:
    WF_DIR.mkdir(parents=True, exist_ok=True)
    PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for fname, path, tool, required, payload in TOOLS:
        (WF_DIR / f"{fname}.json").write_text(json.dumps(tool_workflow(fname, path, tool, required), indent=2,
                                                         ensure_ascii=False), encoding="utf-8")
        (PAYLOAD_DIR / f"{fname}.json").write_text(json.dumps({"path": f"/webhook/{path}", "body": payload},
                                                              indent=2, ensure_ascii=False), encoding="utf-8")
    for fname, wf in (("wf_agent_heat_guardian", heat_guardian()), ("wf_agent_wellbeing", wellbeing()),
                      ("wf_event_payment_check", payment_check_event()),
                      ("wf_event_bag_created", bag_created_event())):
        (WF_DIR / f"{fname}.json").write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
    (PAYLOAD_DIR / "wf_agent_heat_guardian.json").write_text(json.dumps(
        {"path": "/webhook/agents/heat-guardian", "body": {}}, indent=2), encoding="utf-8")
    (PAYLOAD_DIR / "wf_agent_heat_guardian_override.json").write_text(json.dumps(
        {"path": "/webhook/events/heat_overridden",
         "body": {"event": "heat_overridden", "area": "bab-souika", "level": "extreme", "before": "normal",
                  "affected_missions": ["mis_x"], "affected_workers": ["w-am-salah"]}}, indent=2), encoding="utf-8")
    (PAYLOAD_DIR / "wf_agent_wellbeing.json").write_text(json.dumps(
        {"path": "/webhook/events/unwell_reported",
         "body": {"event": "unwell_reported", "report_id": "unw_x", "worker_id": "w-karim", "worker_name": "Karim",
                  "severity": "mild", "worker_words": "nhess rou7i bech nogos, rasi ydour",
                  "shade": [{"name": "Place Bab Souika (arcades)", "minutes": 1}], "contact_alerted": True}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    (PAYLOAD_DIR / "wf_event_payment_check.json").write_text(json.dumps(
        {"path": "/webhook/events/payment_check",
         "body": {"event": "payment_check", "mission_id": "REPLACE_WITH_CASH_DECLARED_MISSION_ID",
                  "worker_id": "w-am-salah", "amount": 37.4}}, indent=2), encoding="utf-8")
    (PAYLOAD_DIR / "wf_event_bag_created.json").write_text(json.dumps(
        {"path": "/webhook/events/bag_created",
         "body": {"event": "bag_created", "bag_id": "bag-yasmine", "neighbourhood_id": "bab-souika",
                  "items": {"pet": 1}, "handover_type": "pickup"}}, indent=2), encoding="utf-8")
    print(f"wrote {len(TOOLS) + 4} workflows to {WF_DIR}")


if __name__ == "__main__":
    main()
