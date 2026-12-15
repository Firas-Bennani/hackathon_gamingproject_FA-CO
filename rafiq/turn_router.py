"""Turn router (Part B1, decision #51): before answering, classify the worker's turn.

  scripted   -> fast path (RAFIQ_LLM_MODEL, low effort, as before): greeting, availability, location, mission offer,
                accept, decline, price explanation, nearby work, closing.
  deliberate -> deliberate path (RAFIQ_THINK_MODEL, adaptive thinking, high effort, structured + fact-checked answer):
                health/body, danger, heat, conflicts, money/payment problems, rights/social protection, family,
                age, confusion, emotions, anything not covered by tools, anything ambiguous.

Safety topics are ALWAYS deliberate. Order: safety keywords -> other deliberate keywords -> scripted vocabulary ->
short model call (structured output, ~1 s) -> deliberate if that call fails (ambiguous = deliberate).
Keywords cover Tunisian Darija in Latin chat-style (3=ع 7=ح 9=ق 5=خ), Arabic script, and French.
TO REVIEW BY NATIVE SPEAKER: the keyword lists (spellings vary a lot).
"""
from __future__ import annotations

import asyncio
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any

SEVERE = [  # fainting, chest pain, confusion, vomiting, cannot stand, very hot and not sweating
    r"t7ay+art", r"ti7t", r"tay7t", r"ta7t", r"tghachit", r"ghab 3liya", r"sadri\s*(y|i)o?u?ja3", r"sedri\s*(y|i)o?u?ja3",
    r"9albi\s*(y|i)o?u?ja3", r"ma\s*n(n)?(a)?j(a)?(e)?mch\s*no9(e)?f", r"ma\s*najemch\s*no9ef", r"nraj+(e|a)3",
    r"9ay+(e|a)(t|it)", r"nterr?ech", r"ma\s*na3rafch\s*win", r"tlakhbatt?", r"ma\s*n3ra9ch", r"ma\s*na3ra9ch",
    "طحت", "طيحت", "تغاشيت", "غاب عليّ", "غاب عليا", "صدري يوجع", "صدري يوجعني", "قلبي يوجع", "ما نجمش نوقف",
    "ما نقدرش نوقف", "نرجع", "نرجّع", "قيأت", "قييت", "ما نعرفش وين", "تلخبطت", "ما نعرقش",
    "évanoui", "evanoui", "poitrine", "vomi", "je vomis", "peux pas me lever", "peux plus me lever", "je tombe",
    "chest pain", "fainted", "vomiting", "can't stand",
]
MILD = [  # unwell / heat, not (yet) severe
    r"ras(i)?\s*(y|i)dour", r"dayekh", r"dawkh", r"ta3ban", r"ta3bana", r"mrid", r"mridh", r"s5ana", r"skhana",
    r"s5ont", r"skhont", r"(el\s*)?7ar+\s*barcha", r"3at(ch|ech)an", r"ma\s*nhessech\s*rou7i", r"mouch\s*labes",
    r"ma\s*3andich\s*ma\b", r"ma3andich\s*ma\b", r"rasi\s*yoja3", r"wja3",
    "راسي يدور", "دايخ", "تعبان", "تعبانة", "مريض", "سخانة", "سخنت", "الحر برشة", "عطشان", "ما نحسش روحي",
    "موش لاباس", "ما عنديش ماء", "يوجعني",
    "fatigué", "fatiguée", "malade", "malaise", "j'ai chaud", "très chaud", "soif", "pas bien", "vertige",
    "dizzy", "sick", "unwell",
]
DELIBERATE = {
    "money": [r"\bflous(i)?\b", r"\bfloussi\b", r"\bdyoun\b", r"\bdin\b", "فلوس", "ديون", "dettes", r"5alas", r"khlas", r"5als", r"khals", r"ykhal+(e)?s", r"y5al+(e)?s",
              r"3tini\s*\d+", r"3tini\s*(flous|dinar)", r"sal+efni", r"selfa", r"avance", r"ma\s*5al+sounich",
              r"wa9tech\s*nekhou", "فلوسي", "خلاص", "يخلصني", "ما خلصونيش", "سلفة", "سلفني", "paiement", "payé",
              "pas payé", "salaire", "usine", r"ma\s*7abe?t?ch\s*t5al+(e)?sni"],
    "rights": [r"\bcnss\b", "cnam", r"ta9a3od", r"retraite", r"assurance", r"7(o)?9ou9", r"droits?", r"carte\s*soins",
               r"nsaj+el", r"tasjil", "الضمان الاجتماعي", "حقوقي", "التقاعد", "نسجل", "تسجيل", "inscri"],
    "family": [r"wild(i|ek)", r"bnti", r"mart?i", r"3ayelti", r"7amla", r"enceinte", r"sghir", r"tfol", r"enfant",
               r"mon fils", r"ma fille", "ولدي", "بنتي", "مرتي", "عايلتي", "حامل", "صغير"],
    "age": [r"\b(1[0-7]|[5-9])\s*(sna|snin|ans|years?)\b", "سنة عمري", r"3omri\s*1[0-7]", r"ena\s*1[0-7]"],
    "conflict": [r"mwaten", r"muwaten", r"sab+ni", r"sbni", r"boulis", r"police", r"7akem", r"wasit", r"semsar",
                 r"intermédiaire", r"middleman", r"t5asemt", r"tkhasemt", r"dharbni", r"dhrabni", r"ma\s*7abech\s*ya3tini",
                 "مواطن", "سبني", "البوليس", "الحاكم", "الوسيط", "السمسار", "تخاصمت", "ضربني",
                 r"y9ol+i\s*soumou"],
    "equipment": [r"tkas+ret", r"t9as+ret", r"karrou?ss?a", r"karossa", r"charrette", r"cassé", "تكسرت", "الكروسة"],
    "emotion": [r"m9al+a9", r"7zin", r"ya2es", r"ta3abt\s*men", r"ma\s*3adch\s*nejem", r"9al+a9ni", r"m3assab",
                "مقلق", "حزين", "يائس", "قلقني", "énervé", "en colère", "fatigué de", "j'en ai marre"],
    "danger": [r"khatar", r"5atar", r"ser9a", r"sra9", r"klab", r"kleb", r"dog", "سرقة", "خطر", "كلاب", "danger", "vol"],
}
SCRIPTED = {  # vocabulary of the scripted flow (whole message must be mostly these)
    "aslema", "3aslema", "salam", "sbe7", "sba7", "el", "khir", "5ir", "labes", "lebes", "hamdoulah", "hamdoullah",
    "7amdoulah", "7amdoullah", "7amdoulillah", "l7amdoulillah", "el7amdoulillah", "lhamdoulillah", "bonjour", "bonsoir", "ahla", "ahlan", "rafiq",
    "ey", "eyh", "eyy", "ih", "na3m", "behi", "bahi", "mriguel", "d'accord", "dacc", "ok", "okay", "oui", "non", "le",
    "la", "lé", "nheb", "n7eb", "t7eb", "nekhdem", "nakhdem", "nekhdmou", "khedma", "5edma", "mission", "fama",
    "chnowa", "chnoua", "chniya", "9addech", "9adech", "soum", "prix", "3lech", "kifech", "7sebtouha", "7sebtou",
    "nekhouha", "nekhou", "na5ouha", "n9bel", "n9bal", "nqbel", "ma", "nhebch", "n7ebch", "n7ebhech", "nhebhech",
    "mouch", "lyoum", "el", "yom", "lyoum?", "choukran", "chokran", "merci", "y3aychek", "ya3tik", "sa7a", "bslema",
    "besslema", "beslema", "au", "revoir", "fi", "bab", "souika", "bnet", "jedid", "halfaouine", "medina", "mdina",
    "9rib", "win", "nafs", "blasa", "kif", "bera7", "tawa", "ena", "ana", "w", "wa", "ya", "3am", "khalti", "barcha",
    "zouz", "wa7da", "okhra", "o5ra", "hedhi", "hedha", "hia", "houa", "3andek", "3andi", "lik", "liya", "7atta",
    "hata", "khidma", "chouf", "nchouf", "deja", "nerta7", "erta7", "nreya7", "rest", "repos", "travail", "travailler",
    "aujourd'hui", "je", "veux", "pas", "c'est", "combien", "pourquoi", "accepte", "refuse", "yes", "no", "hello", "work",
    "today", "how", "much", "where", "near", "another", "kifkif", "ok?", "eh", "theb", "nheb", "yezzi",
    "yizi", "kemelna", "bara", "rabbi", "m3ak", "lyoum",
    "صباح", "الخير", "عسلامة", "السلام", "لاباس", "الحمد", "لله", "إي", "اي", "باهي", "نعم", "لا", "نحب", "نخدم",
    "خدمة", "ميسيون", "فما", "شنوة", "قداش", "السوم", "علاش", "كيفاش", "ناخوها", "نقبل", "ما", "نحبش", "موش", "اليوم",
    "شكرا", "يعيشك", "بالسلامة", "في", "باب", "سويقة", "قريب", "وين", "توا", "أنا", "انا", "و", "يا", "عم", "برشة",
    "أخرى", "اخرى", "نرتاح", "حتى", "عندك",
}
_NUMBER = re.compile(r"(?<![a-z])\d+(?![a-z])")  # "50", not "9addech"


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFC", (text or "").lower())
    t = re.sub(r"[ً-ْـ]", "", t)  # tashkeel, tatweel
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


def _match(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        pn = _norm(p)
        if re.search(pn, text) if any(c in p for c in "\\[](|?*+") else pn in text:
            return p
    return None


@dataclass
class Route:
    route: str                 # "scripted" | "deliberate"
    reason: str                # why (keyword / topic / model / fallback)
    topic: str = "other"       # safety | money | rights | family | age | conflict | equipment | emotion | ... | flow
    safety: str = "none"       # none | mild | severe  (keyword guess; the deliberate answer may raise it)
    by: str = "rules"          # rules | model | fallback
    ms: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_safety(self) -> bool:
        return self.topic == "safety"

    def as_dict(self) -> dict[str, Any]:
        return {"route": self.route, "reason": self.reason, "topic": self.topic, "safety": self.safety,
                "by": self.by, "ms": self.ms}


def classify_rules(text: str) -> Route | None:
    """Keyword rules. None = unsure (ask the model)."""
    t = _norm(text)
    if t.startswith("[dtmf 3]"):
        return Route("deliberate", "dtmf 3 = unwell", "safety", "mild")
    if t.startswith("[dtmf"):
        return Route("scripted", "dtmf key", "flow")
    if hit := _match(SEVERE, t):
        return Route("deliberate", f"severe symptom '{hit}'", "safety", "severe")
    if hit := _match(MILD, t):
        return Route("deliberate", f"health/heat '{hit}'", "safety", "mild")
    for topic, pats in DELIBERATE.items():
        if hit := _match(pats, t):
            return Route("deliberate", f"{topic} '{hit}'", topic)
    words = re.findall(r"[\w'؟?]+", t)
    if not words:
        return Route("deliberate", "empty / silence", "confusion")
    known = [w for w in words if w.strip("?؟") in SCRIPTED]
    if len(words) <= 9 and len(known) / len(words) >= 0.75 and not _NUMBER.search(t):
        return Route("scripted", "flow vocabulary", "flow")
    return None


ROUTER_SYSTEM = """You route one message from an informal waste collector to Rafiq, a Tunisian voice assistant.
Answer "scripted" ONLY for the normal call flow: greeting, how are you, wanting to work or not, where they are,
asking for a mission or nearby work, accepting or declining a mission, asking the price or why the price, goodbye.
Answer "deliberate" for anything else: health or body, heat, danger, conflicts (citizen, police, middleman), money or
payment problems, rights, social security, family, age, confusion, emotions, questions not about the mission flow,
or anything ambiguous. safety = severe for fainting, chest pain, confusion, vomiting, cannot stand, very hot and not
sweating; mild for other health or heat complaints; none otherwise."""
ROUTER_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["route", "topic", "safety"],
                 "properties": {"route": {"type": "string", "enum": ["scripted", "deliberate"]},
                                "topic": {"type": "string"},
                                "safety": {"type": "string", "enum": ["none", "mild", "severe"]}}}


class TurnRouter:
    def __init__(self, client: Any = None, model: str = "claude-haiku-5-5", timeout_s: float = 1.5):
        self.client, self.model, self.timeout_s = client, model, timeout_s

    async def classify(self, text: str, last_rafiq: str = "") -> Route:
        t0 = time.perf_counter()
        r = classify_rules(text)
        if r is None:
            r = await self._ask_model(text, last_rafiq)
        r.ms = round((time.perf_counter() - t0) * 1000)
        return r

    async def _ask_model(self, text: str, last_rafiq: str) -> Route:
        if self.client is None:
            return Route("deliberate", "unsure, no router model", "other", by="fallback")
        try:
            resp = await asyncio.wait_for(self.client.messages.create(
                model=self.model, max_tokens=200, system=ROUTER_SYSTEM,
                messages=[{"role": "user", "content": f"Rafiq just said: {last_rafiq or '(call start)'}\n"
                                                      f"Worker says: {text}"}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": ROUTER_SCHEMA}}),
                self.timeout_s)
            data = json.loads("".join(b.text for b in resp.content if getattr(b, "type", "") == "text"))
            safety = data.get("safety") if data.get("safety") in ("none", "mild", "severe") else "none"
            route = "deliberate" if safety != "none" else data.get("route", "deliberate")
            if route not in ("scripted", "deliberate"):
                route = "deliberate"
            topic = "safety" if safety != "none" else (data.get("topic") or "other")[:30]
            return Route(route, "model", topic, safety, by="model")
        except Exception as e:  # noqa: BLE001 - timeout / API down / bad JSON: ambiguous = deliberate
            return Route("deliberate", f"router model failed ({type(e).__name__})", "other", by="fallback")
