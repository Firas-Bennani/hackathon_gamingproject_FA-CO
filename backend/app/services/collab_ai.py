"""'ReMedina AI reads it' (decision #67): a DEMO parser backed by a dataset (seed/ai_demo/materials.yaml), no LLM, no
paid API. Deterministic and explainable: it returns what it matched so the card can show it and the user can edit it.

parse_mission_text("J'ai besoin de 500 kg de bouteilles PET avant vendredi", today)
  -> {material: "pet", quantity: 500, unit: "kg", kg: 500, deadline: "2026-12-18", kind_guess: "need", ...}

Handles French, English, Arabic and Tunisian Darija (Arabic script and Latin chat script), Western and Arabic-Indic
digits, number words (cinq cents, three hundred, خمسين, ميا...), tonnes / grams, items (bouteilles, حبة...), relative
deadlines (demain, Friday, غدوة, dans 3 jours, 20/12).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DATA_DIR = Path(__file__).resolve().parents[1] / "seed" / "ai_demo"

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_TASHKEEL = re.compile("[ؐ-ًؚ-ٰٟـ]")


def norm(text: str) -> str:
    """Lower case, Latin accents removed, Arabic diacritics/tatweel removed, alef/ya/ta-marbuta unified, digits ASCII,
    Arabic comma -> comma. The SAME function is applied to the dataset words."""
    t = (text or "").translate(_AR_DIGITS).replace("،", ",").replace("’", "'").lower()
    t = _TASHKEEL.sub("", t)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c) or "؀" <= c <= "ۿ")
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=1)
def dataset() -> dict[str, Any]:
    return yaml.safe_load((DATA_DIR / "materials.yaml").read_text(encoding="utf-8"))


def _is_arabic(word: str) -> bool:
    return any("؀" <= c <= "ۿ" for c in word)


def _pattern(word: str) -> re.Pattern:
    w = re.escape(norm(word))
    if _is_arabic(word):  # Arabic clitics: و ب ف ل ال بال وال لل glued to the word
        return re.compile(rf"(?:^|[^\w])(?:و|ب|ف|ل|ك)?(?:ال|لل)?{w}(?=$|[^\w])")
    return re.compile(rf"(?:^|[^\w]){w}(?:s|x)?(?=$|[^\w])")


@lru_cache(maxsize=1)
def _compiled() -> dict[str, Any]:
    ds = dataset()
    mats = []
    for mat, d in ds["materials"].items():
        for syn in d.get("synonyms", []):
            mats.append((len(norm(str(syn))), mat, str(syn), _pattern(str(syn))))
    counts = []
    for mat, d in ds["materials"].items():
        for w in d.get("countable_words", []):
            counts.append((mat, str(w), _pattern(str(w))))
    units = [(u, str(w), _pattern(str(w))) for u, words in ds["units"].items() for w in words]
    return {"materials": sorted(mats, key=lambda x: -x[0]), "countable": counts, "units": units,
            "need": [(_pattern(str(w)), str(w)) for w in ds["need_words"]],
            "waste": [(_pattern(str(w)), str(w)) for w in ds["waste_words"]]}


# ---------------------------------------------------------------- numbers
_SMALL = {
    # fr
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
    "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
    # en
    "one": 1, "a": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    # ar / darija (normalised: ة -> ه, أ -> ا)
    "واحد": 1, "زوز": 2, "اثنين": 2, "ثلاثه": 3, "ثلاث": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5, "سته": 6,
    "سبعه": 7, "ثمنيه": 8, "تسعه": 9, "عشره": 10, "عشرين": 20, "ثلاثين": 30, "اربعين": 40, "خمسين": 50,
    "ستين": 60, "zouz": 2, "thletha": 3, "arb3a": 4, "khamsa": 5, "3achra": 10, "3echrin": 20, "khamsin": 50,
}
_MULT = {"cent": 100, "cents": 100, "hundred": 100, "hundreds": 100, "مية": 100, "ميه": 100, "مائه": 100, "مايه": 100,
         "miya": 100, "mya": 100, "mille": 1000, "thousand": 1000, "الف": 1000, "alf": 1000}
_HALF = {"demi", "half", "نص", "nos"}


def _number_words(tokens: list[str]) -> tuple[float | None, int, int]:
    """First number written in words -> (value, start index, end index exclusive)."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in _SMALL or t in _MULT:
            if t == "a" and (i + 1 >= len(tokens) or tokens[i + 1] not in _MULT and tokens[i + 1] not in ("ton", "tonne")):
                i += 1
                continue
            total, cur, j = 0.0, 0.0, i
            while j < len(tokens) and (tokens[j] in _SMALL or tokens[j] in _MULT or tokens[j] in ("et", "and", "و")):
                w = tokens[j]
                if w in _SMALL:
                    cur += _SMALL[w]
                elif w in _MULT:
                    cur = max(cur, 1) * _MULT[w]
                    if _MULT[w] >= 1000:
                        total, cur = total + cur, 0
                j += 1
            return total + cur, i, j
        if t in _HALF and i + 1 < len(tokens) and tokens[i + 1] in ("tonne", "ton", "طن"):
            return 0.5, i, i + 1
        i += 1
    return None, -1, -1


_NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:[  ]\d{3})+|\d+(?:[.,]\d+)?)(?![\d])")


def _to_float(s: str) -> float:
    s = s.replace(" ", " ")
    if " " in s:
        return float(s.replace(" ", ""))
    if "," in s and "." not in s:
        a, b = s.split(",")
        return float(a + b) if len(b) == 3 else float(a + "." + b)  # 1,000 -> 1000 ; 2,5 -> 2.5
    return float(s)


# ---------------------------------------------------------------- deadline
_WEEKDAYS = {
    0: ["lundi", "monday", "الاثنين", "اثنين", "الثنين", "tnin", "thnin", "lethnin"],
    1: ["mardi", "tuesday", "الثلاثاء", "ثلاثاء", "الثلاث", "tlath", "thleth"],
    2: ["mercredi", "wednesday", "الاربعاء", "اربعاء", "arb3a", "larb3a"],
    3: ["jeudi", "thursday", "الخميس", "خميس", "khmis", "lekhmis"],
    4: ["vendredi", "friday", "الجمعه", "جمعه", "jom3a", "jem3a", "ljem3a"],
    5: ["samedi", "saturday", "السبت", "سبت", "sebt", "essebt"],
    6: ["dimanche", "sunday", "الاحد", "احد", "a7ad", "la7ad"],
}
_MONTHS = {"janvier": 1, "january": 1, "fevrier": 2, "february": 2, "mars": 3, "march": 3, "avril": 4, "april": 4,
           "mai": 5, "may": 5, "juin": 6, "june": 6, "juillet": 7, "july": 7, "aout": 8, "august": 8,
           "septembre": 9, "september": 9, "octobre": 10, "october": 10, "novembre": 11, "november": 11,
           "decembre": 12, "december": 12, "جانفي": 1, "فيفري": 2, "مارس": 3, "افريل": 4, "ماي": 5, "جوان": 6,
           "جويليه": 7, "اوت": 8, "سبتمبر": 9, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
_REL = [  # (normalised phrase, days) - longest first
    ("apres-demain", 2), ("apres demain", 2), ("day after tomorrow", 2), ("بعد غدوه", 2), ("ba3d ghodwa", 2),
    ("demain", 1), ("tomorrow", 1), ("غدوه", 1), ("غدا", 1), ("ghodwa", 1), ("ghedwa", 1),
    ("aujourd'hui", 0), ("aujourdhui", 0), ("today", 0), ("اليوم", 0), ("lyoum", 0), ("ce soir", 0), ("tonight", 0),
    ("cette semaine", 6), ("this week", 6), ("الجمعه هاذي", 6), ("semaine prochaine", 7), ("next week", 7),
    ("الجمعه الجايه", 7), ("الاسبوع الجاي", 7),
]
_IN_DAYS = [re.compile(r"(?:dans|sous|in|within|d'ici)\s+(\d+)\s*(?:jours?|days?)"),
            re.compile(r"(?:بعد|في|fi|ba3d)\s+(\d+)\s*(?:ايام|يوم|ayem|youm|jours?)"),
            re.compile(r"(\d+)\s*(?:jours?|days?|ايام)")]
_DATE = re.compile(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?!\d)")


def _next_weekday(today: date, wd: int) -> date:
    days = (wd - today.weekday()) % 7
    return today + timedelta(days=days or 7)


def parse_deadline(t: str, today: date) -> tuple[date | None, str, str]:
    """(deadline, matched phrase, text with the phrase removed). t is normalised."""
    m = _DATE.search(t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = (int(y) + 2000 if y and len(y) == 2 else int(y)) if y else today.year
        try:
            dl = date(year, mo, d)
            if not y and dl < today:
                dl = date(year + 1, mo, d)
            return dl, m.group(0), t.replace(m.group(0), " ")
        except ValueError:
            pass
    for name, mo in _MONTHS.items():
        mm = re.search(rf"(\d{{1,2}})\s*(?:er)?\s+{name}\b|\b{name}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t)
        if mm:
            d = int(mm.group(1) or mm.group(2))
            try:
                dl = date(today.year, mo, d)
                if dl < today:
                    dl = date(today.year + 1, mo, d)
                return dl, mm.group(0), t.replace(mm.group(0), " ")
            except ValueError:
                continue
    for rx in _IN_DAYS:
        mm = rx.search(t)
        if mm:
            return today + timedelta(days=int(mm.group(1))), mm.group(0), t.replace(mm.group(0), " ")
    for phrase, days in _REL:
        if _pattern(phrase).search(t):
            return today + timedelta(days=days), phrase, _pattern(phrase).sub(" ", t)
    for wd, names in _WEEKDAYS.items():
        for n in names:
            if _pattern(n).search(t):
                return _next_weekday(today, wd), n, _pattern(n).sub(" ", t)
    return None, "", t


# ---------------------------------------------------------------- main
def _find_unit(t: str, span_end: int) -> tuple[str | None, str]:
    """Unit IMMEDIATELY after the number: '500 kg', '500kg', '2 tonnes', '300 كغ'. Longest unit word wins."""
    after = " " + t[span_end:span_end + 16].lstrip()
    best = None
    for unit, word, rx in _compiled()["units"]:
        mm = rx.match(after)
        if mm and (best is None or len(word) > len(best[1])):
            best = (unit, word)
    return best if best else (None, "")


def _glued_to_word(t: str, end: int) -> bool:
    """'3andi', '5chab' (Darija chat digits) are words, not quantities; '500kg' / '300كغ' are quantities."""
    if end >= len(t) or not (t[end].isalpha()):
        return False
    return _find_unit(t, end)[0] is None


def _material(t: str) -> tuple[str | None, str]:
    for _, mat, syn, rx in _compiled()["materials"]:  # longest synonym first
        if rx.search(t):
            return mat, syn
    return None, ""


def _countable(t: str, material: str | None) -> tuple[str | None, str]:
    for mat, word, rx in _compiled()["countable"]:
        if (material is None or mat == material) and rx.search(t):
            return mat, word
    return None, ""


def _kind(t: str) -> str | None:
    c = _compiled()
    if any(rx.search(t) for rx, _ in c["need"]):
        return "need"
    if any(rx.search(t) for rx, _ in c["waste"]):
        return "waste"
    return None


def worker_type_for(kind: str, kg: float, cfg: dict[str, Any], has_source: bool = False) -> str:
    """Collected from citizens (a need without a source) -> collector (barbecha). A pickup at a company (declared waste,
    or a need with a chosen source) -> rider (livreur) above collab.rider_above_kg, else collector."""
    if kind == "need" and not has_source:
        return "collector"
    return "rider" if kg > float(cfg.get("collab", {}).get("rider_above_kg", 5)) else "collector"


def parse_mission_text(text: str, today: date, cfg: dict[str, Any], default_kind: str | None = None) -> dict[str, Any]:
    t = norm(text)
    deadline, deadline_phrase, rest = parse_deadline(t, today)
    material, mat_word = _material(rest)
    count_mat, count_word = _countable(rest, material)
    if material is None and count_mat is not None:
        material = count_mat  # "500 bouteilles" -> the first material whose items are bottles (PET)
    qty, unit, unit_word = None, None, ""
    for mm in _NUM.finditer(rest):
        if _glued_to_word(rest, mm.end()):
            continue
        u, w = _find_unit(rest, mm.end())
        if qty is None or (u and not unit):
            qty, unit, unit_word = _to_float(mm.group(1)), u, w
            if u:
                break
    if qty is None:
        tokens = re.findall(r"[\w']+", rest)
        val, i, j = _number_words(tokens)
        if val is not None:
            qty = val
            u, w = _find_unit(" ".join(tokens), len(" ".join(tokens[:j])))
            unit, unit_word = u, w
    if qty is None and re.search(r"(?:^|[^\w])(?:une|a|one)\s+(?:tonne|ton)\b|(?:^|[^\w])طن(?=$|[^\w])", rest):
        qty, unit, unit_word = 1.0, "tonne", "tonne"
    mats = cfg["materials"]
    notes: list[str] = []
    if unit == "tonne":
        kg, out_unit, quantity = (qty or 0) * 1000, "kg", (qty or 0) * 1000
    elif unit == "g":
        kg, out_unit, quantity = (qty or 0) / 1000, "kg", (qty or 0) / 1000
    elif unit == "kg":
        kg, out_unit, quantity = qty or 0, "kg", qty or 0
    elif qty is not None and count_word:
        out_unit, quantity = "item", qty
        kg = qty * float(mats.get(material, {}).get("kg_per_item", 0) or 0) if material else 0
    else:
        out_unit, quantity, kg = "kg", qty or 0, qty or 0
        if qty is not None:
            notes.append("unit_assumed_kg")
    missing = [k for k, v in (("material", material), ("quantity", qty)) if v in (None, 0)]
    kind = _kind(t) or default_kind
    ds = dataset()["materials"]
    conf = 1.0 - 0.4 * len(missing) - (0.15 if "unit_assumed_kg" in notes else 0) - (0.1 if kind is None else 0)
    return {
        "ok": not missing, "text": text, "material": material,
        "material_label": ds.get(material, {}).get("label") if material else None,
        "quantity": round(quantity, 3) if qty is not None else None, "unit": out_unit,
        "kg": round(kg, 3) if qty is not None else None,
        "deadline": deadline.isoformat() if deadline else None, "kind_guess": kind,
        "worker_type": worker_type_for(kind or "need", kg or 0, cfg) if material and qty else None,
        "typical_price_tnd_per_kg": ds.get(material, {}).get("typical_price_tnd_per_kg") if material else None,
        "confidence": round(max(conf, 0.0), 2), "missing": missing, "notes": notes,
        "matched": {"material": mat_word or count_word or None, "unit": unit_word or None,
                    "deadline": deadline_phrase or None},
        "engine": "ReMedina AI demo parser (dataset seed/ai_demo/materials.yaml, no LLM)",
    }
