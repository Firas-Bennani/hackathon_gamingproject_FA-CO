"""Deliberate path pieces (Part B2-B3, decision #51): the structured answer schema, the extra instructions, and the
prompt built from the worker's full context. brain.RafiqBrain runs the loop; fact_check.py checks the answer.

Request shape (checked against the current Anthropic docs, Dec 2026):
  client.messages.create(model=RAFIQ_THINK_MODEL (claude-sonnet-5-5), thinking={"type": "adaptive"},
      output_config={"effort": "high", "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}}, tools=[...])
  - Sonnet 5.5: adaptive thinking is on by default (sent explicitly anyway); effort default is high;
    budget_tokens / thinking "disabled" are rejected; forced tool_choice is rejected (we use auto).
  - Structured outputs work together with client tools; objects need additionalProperties: false.
  - Thinking blocks are passed back unchanged inside this turn's tool loop and never into the fast path's history
    (thinking blocks are bound to the model: the fast path runs on another model).
"""
from __future__ import annotations

import json
from typing import Any

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "required": ["reply_darija", "facts_used", "uncertain", "needs_human", "safety_level", "callback_topic"],
    "properties": {
        "reply_darija": {"type": "string",
                         "description": "What Rafiq says aloud (Darija in Arabic script; French/English if the "
                                        "worker chose it). Max 3 short sentences. Only facts from facts_used."},
        "facts_used": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["fact", "source"],
            "properties": {"fact": {"type": "string"},
                           "source": {"type": "string",
                                      "description": "tool:<tool_name>.<field path> | context.<field path> | "
                                                     "rules.<key>"}}}},
        "uncertain": {"type": "array", "items": {"type": "string"}},
        "needs_human": {"type": "boolean"},
        "safety_level": {"type": "string", "enum": ["none", "mild", "severe"]},
        "callback_topic": {"type": "string", "description": "short English topic for a human callback, or ''"},
    },
}

THINK_INSTRUCTIONS = """DELIBERATE MODE (this turn needs care: health, danger, money, rights, conflict, family, emotion,
or something the normal call flow does not cover).
You receive the worker's full CONTEXT (JSON) and the conversation so far. You may call tools first (report_unwell,
find_shade, request_human_callback, get_heat_status, find_missions_nearby, get_earnings, get_price_breakdown...).
Then answer with the JSON object of the schema:
- reply_darija: what you say aloud, 1 to 3 short spoken sentences, warm and simple. Arabic script for Darija.
- facts_used: EVERY fact your reply states (amount, number, time, place, rule, status, "we alerted your contact"),
  each with its source: "tool:<tool name>.<field>" for a tool result of THIS turn, "context.<path>" for the CONTEXT
  JSON (e.g. context.earnings.paid_this_month, context.heat.level, context.profile.emergency_contact_present), or
  "rules.<key>" (context.rules lists them). A number or place without a source makes the reply rejected.
- KNOWLEDGE BASE: verified ReMedina rules, cite them as "kb:<id>". Use them to give a real answer (daily payment,
  advances, CNSS help, protection fund, guaranteed price vs middleman, right to refuse, heat rules, age 18, partner
  refusing to pay, police, insults, broken cart, pregnancy, no water). Never add promises to them (no CNSS
  eligibility, no dates, no amounts).
- uncertain: what you do not know. Say "not sure" ONLY when the question is outside the tools, the CONTEXT and the
  KNOWLEDGE BASE; then: "a person from the cooperative will call you" (never "I will call you back"), needs_human=true
  and callback_topic.
- A broken cart or equipment: ask if they are hurt FIRST, pause_my_mission (no penalty), and a callback for repair
  support (kb:cart_broken). Say "mission paused" only if a tool returned missions_paused.
- report_unwell is ONLY for body/health symptoms, never for anger, money or conflicts.
- safety_level: severe for fainting, chest pain, confusion, vomiting, cannot stand, very hot and not sweating;
  mild for other health/heat complaints; none otherwise.
SAFETY (checked by code before you are heard):
- severe: ALL FOUR, in at most four very short sentences, nothing else: (a) "اطلب مية وتسعين توا" (call 190 now),
  (b) "ما تمشيش، أقعد ولا اتمدد في البلاصة اللي إنت فيها" (do not walk, sit or lie down where you are),
  (c) "بعثنا خبر للشخص متاعك" ONLY if report_unwell says contact_alerted, (d) "ابقى معايا على الخط، ولا عاود
  عيطلي" (stay on the line or call back).
  Never tell a severe worker to walk anywhere. Mention shade only if report_unwell returned
  shade_under_1_min_if_someone_helps, and then say "if someone can help you move".
- mild: adapt to the situation: dizzy -> nearest shade (name from the tool), water slowly, rest; no water -> the
  water_point from report_unwell + shade; pregnant -> rest, nothing heavy, a doctor or the health centre, 190 if
  strong pain or bleeding. Mission paused only if missions_paused is not empty; always "no penalty".
  Use the place's name_ar from the tool (Arabic script).
- report_unwell only ALERTS the contact (an SMS). Never say the contact is on the way, coming, or arrives in N minutes.
- Never invent rules, amounts, places, times or promises. Never promise money. One question at most."""


def transcript_text(transcript: list[tuple[str, str]], last: int = 12) -> str:
    rows = transcript[-last:]
    return "\n".join(f"{who}: {text}" for who, text in rows) or "(call start)"


def build_user_content(context: dict[str, Any] | None, transcript: list[tuple[str, str]], worker_text: str,
                       route: dict[str, Any], extra: dict[str, Any] | None = None,
                       fetched: dict[str, Any] | None = None, kb_hint: list[str] | None = None,
                       heat_level: str | None = None) -> str:
    parts = ["CONTEXT (cite as context.<path>):", json.dumps(context or {}, ensure_ascii=False, default=str)]
    if fetched:
        parts += ["TOOL RESULTS ALREADY FETCHED THIS TURN (cite as tool:<name>.<field>; do not call them again):",
                  json.dumps(fetched, ensure_ascii=False, default=str)]
    if kb_hint:
        parts.append("KNOWLEDGE BASE facts that answer this message: " + ", ".join(f"kb:{i}" for i in kb_hint) +
                     " -> use them; 'not sure' is NOT acceptable for this message.")
    if heat_level in ("dangerous", "extreme"):
        parts.append(f"HEAT IS {heat_level.upper()} NOW: answer any work request firmly and kindly from kb:heat_rules "
                     "(no missions now, no penalty, work resumes when the heat goes down). Never 'not sure'.")
    if extra:
        parts += ["CALL DATA (cite as context.call.<path>):", json.dumps(extra, ensure_ascii=False, default=str)]
    parts += ["CONVERSATION SO FAR:", transcript_text(transcript),
              f"ROUTER: topic={route.get('topic')} safety_guess={route.get('safety')} ({route.get('reason')})",
              f"WORKER NOW: {worker_text}"]
    return "\n".join(parts)


def parse_answer(content: list[Any]) -> dict[str, Any]:
    """JSON text blocks of the final response -> dict (ValueError if not the schema's object)."""
    raw = "".join(getattr(b, "text", "") for b in content if getattr(b, "type", "") == "text").strip()
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("reply_darija"), str):
        raise ValueError("answer is not the expected object")
    data.setdefault("facts_used", [])
    data.setdefault("uncertain", [])
    data.setdefault("needs_human", False)
    data.setdefault("callback_topic", "")
    if data.get("safety_level") not in ("none", "mild", "severe"):
        data["safety_level"] = "none"
    return data


def fix_request(problems: list[str]) -> str:
    return ("FACT CHECK FAILED before speaking: " + "; ".join(problems) + ". Rewrite the JSON answer: keep only "
            "facts that have a real source (tool result of this turn, context, rules), remove every number, place or "
            "promise without one, follow the SAFETY rules. If you cannot answer honestly, say you are not sure and "
            "that you will ask the cooperative and call back, with needs_human=true.")


SEVERITY_ORDER = {"none": 0, "mild": 1, "severe": 2}


def max_severity(*levels: str | None) -> str:
    return max((lv or "none" for lv in levels), key=lambda lv: SEVERITY_ORDER.get(lv, 0))
