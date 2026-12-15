"""Checks on a deliberate answer BEFORE it is spoken (Part B3, decision #52). Deterministic, no LLM.

The deliberate model returns {reply_darija, facts_used[{fact, source}], uncertain[], needs_human, safety_level}.
  1. every source in facts_used must resolve to a real value: "tool:<name>.<path>" (a tool result of this turn),
     "context.<path>" (GET /workers/{id}/context) or "rules.<key>";
  2. every number, place and promise in reply_darija must be backed by those resolved facts:
     - numbers (digits or Tunisian words, darija_numbers.extract_numbers) must appear in the resolved values
       (0, 1, 2 and 190 are always allowed);
     - known place names must appear in the resolved values;
     - arrival / "on the way" / time-to-arrive promises are never allowed (no tool returns them: Part A2);
  3. severe safety: the reply must contain 190 and no walking instruction; shade only if a tool said a place is
     under one minute away AND the reply says "if someone can help you move".
Returns a list of problems (empty = OK). A heuristic, not a proof: it catches the dangerous classes of invention
(amounts, times, places, promises) that the logs showed.
"""
from __future__ import annotations

import re
from typing import Any

from darija_numbers import extract_numbers, split_money

ALWAYS_OK_NUMBERS = {0, 1, 2, 190}
PLACES = {  # Arabic-script name -> slug (the slug or label must be in a resolved fact)
    "باب سويقة": "bab-souika", "باب بنات": "bab-bnet", "الحلفاوين": "halfaouine", "حلفاوين": "halfaouine",
    "باب جديد": "bab-jedid", "التضامن": "ettadhamen", "بن عروس": "ben-arous", "أريانة": "ariana", "اريانة": "ariana",
    "منوبة": "manouba", "المدينة": "medina",
    "bab souika": "bab-souika", "bab bnet": "bab-bnet", "halfaouine": "halfaouine", "bab jedid": "bab-jedid",
}
PROMISES = [  # arrival / ETA / "he is coming" claims: no tool ever returns them
    "في الطريق", "في الثنية", "جاي ليك", "جايك", "جاي توا", "باش يوصل", "باش يجي", "يوصلك", "يجيك", "وصل ليك",
    "قاعد يجي", "on his way", "on her way", "on the way", "is coming", "will arrive", "arrives in", "en route",
    "arrive dans", "va arriver", "arrive bientôt", "est en chemin",
]
WALKING = [  # severe case: never tell the worker to walk anywhere
    "امشي", "إمشي", "إمشِ", "تمشي لـ", "تمشي ل", "روح ل", "روّح ل", "سير ل", "على ساقيك", "اقصد", "توجه",
    "walk", "go to", "head to", "marchez", "allez à", "rendez-vous à", "dirigez-vous",
]
SHADE_WORDS = ["ظل", "الظل", "shade", "ombre"]
HELPER_PHRASES = ["كان فما شكون يعاونك", "إذا فما شكون يعاونك", "كان فما حد يعاونك", "if someone can help",
                  "si quelqu'un peut vous aider"]
CALL_190 = ["190", "مية وتسعين", "مية و تسعين", "١٩٠"]
# Severe: the FULL answer must be there (decision #60), not only 190
NO_WALK = ["ما تمشيش", "ماتمشيش", "لا تمشي", "ما تتحركش", "don't walk", "do not walk", "ne marchez pas",
           "ne bougez pas"]
STAY_ON_LINE = ["ابقى معايا", "أبقى معايا", "على الخط", "عاود عيطلي", "عيطلي", "stay on the line", "call me back",
                "restez en ligne", "rappelez-moi"]
WHERE_YOU_ARE = ["وين إنت", "وين انت", "البلاصة اللي إنت فيها", "البلاصة اللي انت فيها", "في بلاصتك", "where you are",
                 "là où vous êtes", "اتمدد", "ارقد", "أقعد", "اقعد"]
CONTACT_SAID = ["بعثنا خبر", "علمنا", "عيطنا لـ", "خبرنا", "we alerted", "alerted your contact", "prévenu"]
PAUSE_CLAIMS = ["وقفناها", "وقفنا الميسيون", "الميسيون وقفت", "mission is paused", "paused the mission",
                "mission est en pause"]
NOT_SURE = ["موش متأكد", "مش متأكد", "not sure", "pas sûr"]


MONEY_WORDS = re.compile(r"(دينار|دنانير|مليم|ملاليم|\bdinars?\b|\bTND\b|\bDT\b|\bmillimes?\b)", re.I)


def money_numbers(reply: str) -> list[int]:
    """Numbers said as an amount: the number words/digits right before a money word ('خمسين دينار' -> 50)."""
    out: list[int] = []
    for m in MONEY_WORDS.finditer(reply or ""):
        before = re.split(r"[.،,؟?!:\n]", reply[:m.start()])[-1]
        tail = " ".join(before.split()[-5:])
        out += extract_numbers(tail)[-1:]
    return out


def resolve(source: str, known: dict[str, Any]) -> tuple[bool, Any]:
    """'tool:report_unwell.contact_alerted' / 'context.heat.level' / 'rules.no_penalty' -> (found, value)."""
    s = (source or "").strip()
    if s.startswith(("kb:", "kb.")):  # verified knowledge base (decision #58)
        fact = (known.get("kb") or {}).get(s[3:].split(".")[0])
        return (True, fact) if fact else (False, None)
    if s.startswith("tool:"):
        name, _, path = s[5:].partition(".")
        root: Any = (known.get("tool") or {}).get(name)
        if root is None:
            return False, None
    else:
        head, _, path = s.partition(".")
        root = known.get(head)
        if root is None:
            return False, None
    cur = root
    for part in [p for p in re.split(r"[.\[\]]", path) if p]:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        elif isinstance(cur, list):  # "missions.total_tnd" -> every element's field
            vals = [x.get(part) for x in cur if isinstance(x, dict) and part in x]
            if not vals:
                return False, None
            cur = vals
        else:
            return False, None
    return True, cur


def _numbers_in(value: Any, out: set[int]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, int):
        out.add(value)
    elif isinstance(value, float):
        d, m = split_money(value)
        out.update({d, m, round(value)})
        if m % 100 == 0:
            out.add(m // 100)  # 7.5 -> "سبعة ونص" style / 0.4 km
        if m % 10 == 0:
            out.add(m // 10)
    elif isinstance(value, str):
        out.update(extract_numbers(value))
    elif isinstance(value, dict):
        if set(value) >= {"dinars", "millimes"}:
            out.update({int(value["dinars"]), int(value["millimes"])})
        for v in value.values():
            _numbers_in(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _numbers_in(v, out)


def _strings_in(value: Any, out: list[str]) -> None:
    if isinstance(value, str):
        out.append(value.lower())
    elif isinstance(value, dict):
        for k, v in value.items():
            out.append(str(k).lower())
            _strings_in(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _strings_in(v, out)


def check_answer(answer: dict[str, Any], known: dict[str, Any], severe: bool = False,
                 shade_under_1_min: bool = False, worker_text: str = "",
                 kb_available: list[str] | None = None) -> list[str]:
    reply = str(answer.get("reply_darija") or "")
    low = reply.lower()
    problems: list[str] = []
    if not reply.strip():
        return ["empty_reply"]
    resolved: list[Any] = []
    for f in answer.get("facts_used") or []:
        src = f.get("source", "") if isinstance(f, dict) else str(f)
        ok, val = resolve(src, known)
        if not ok:
            problems.append(f"unknown_source:{src}")
        else:
            resolved.append(val)  # only the REAL value counts, never the model's own wording of the fact
    allowed: set[int] = set(ALWAYS_OK_NUMBERS)
    _numbers_in(resolved, allowed)
    sourced = set(allowed)
    allowed.update(extract_numbers(worker_text))  # repeating what the worker said ("you ask for 50") is not a fact
    for n in extract_numbers(reply):
        if n not in allowed:
            problems.append(f"number_not_in_facts:{n}")
    for n in money_numbers(reply):  # ... but an AMOUNT of money must always have a real source (no echoed promise)
        if n not in sourced and f"number_not_in_facts:{n}" not in problems:
            problems.append(f"money_not_in_facts:{n}")
    strings: list[str] = []
    _strings_in(resolved, strings)
    blob = " ".join(strings)
    for name, slug in PLACES.items():
        if name in low and slug not in blob and slug.replace("-", " ") not in blob and name not in blob:
            problems.append(f"place_not_in_facts:{name}")
    for p in PROMISES:
        if p in low:
            problems.append(f"promise_not_in_tools:{p}")
    tools = known.get("tool") or {}
    paused = any(isinstance(r, dict) and r.get("missions_paused") for r in tools.values())
    if not paused and any(c in low for c in PAUSE_CLAIMS):
        problems.append("pause_claim_without_paused_mission")
    if kb_available and any(n in low for n in NOT_SURE) and not answer.get("facts_used"):
        problems.append("not_sure_but_kb:" + ",".join(kb_available))
    if severe:
        if not any(c in reply for c in CALL_190):
            problems.append("severe_without_190")
        if not any(c in low for c in NO_WALK):
            problems.append("severe_missing:do_not_walk")
        if not any(c in low for c in WHERE_YOU_ARE):
            problems.append("severe_missing:sit_or_lie_where_you_are")
        if not any(c in low for c in STAY_ON_LINE):
            problems.append("severe_missing:stay_on_the_line")
        unwell = tools.get("report_unwell") or {}
        if isinstance(unwell, dict) and unwell.get("contact_alerted") and not any(c in low for c in CONTACT_SAID):
            problems.append("severe_missing:contact_alerted")
        without_no_walk = low
        for c in NO_WALK:  # "do not walk" is the instruction we WANT, not a walking instruction
            without_no_walk = without_no_walk.replace(c, " ")
        for w in WALKING:
            if w in without_no_walk:
                problems.append(f"severe_walking_instruction:{w}")
        if any(s in low for s in SHADE_WORDS):
            if not shade_under_1_min:
                problems.append("severe_mentions_shade_not_under_1_min")
            elif not any(h in low for h in HELPER_PHRASES):
                problems.append("severe_shade_without_helper_phrase")
    return problems
