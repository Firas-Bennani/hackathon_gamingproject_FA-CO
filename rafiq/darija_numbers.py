"""Tunisian Darija numbers (TO REVIEW BY NATIVE SPEAKER): spell amounts/quantities in Arabic script, and find the
numbers a reply states (digits or words) so the fact check can compare them with tool results.

Used by: the confirmation call (amounts said exactly, never rounded), the deliberate-path fact check, tests.
Word list = the prompt's NUMBERS AND MONEY section; every spelling below is a draft for the native-speaker review.
"""
from __future__ import annotations

import re

UNITS = {0: "صفر", 1: "واحد", 2: "زوز", 3: "ثلاثة", 4: "أربعة", 5: "خمسة", 6: "ستة", 7: "سبعة", 8: "ثمنية",
         9: "تسعة", 10: "عشرة", 11: "حداش", 12: "طناش", 13: "ثلطاش", 14: "أربعطاش", 15: "خمسطاش", 16: "سطاش",
         17: "سبعطاش", 18: "ثمنطاش", 19: "تسعطاش"}
TENS = {20: "عشرين", 30: "ثلاثين", 40: "أربعين", 50: "خمسين", 60: "ستين", 70: "سبعين", 80: "ثمانين", 90: "تسعين"}
HUNDREDS = {100: "مية", 200: "ميتين", 300: "ثلاثمية", 400: "ربعمية", 500: "خمسمية", 600: "ستمية", 700: "سبعمية",
            800: "ثمنمية", 900: "تسعمية"}
COMPOUND_UNIT = {2: "اثنين"}  # "اثنين وعشرين" (22): TO REVIEW (زوز is used alone / before a noun)


def to_words(n: int) -> str:
    """0..999999 in Tunisian words: 125 -> 'مية وخمسة وعشرين', 2021 -> 'ألفين وواحد وعشرين'."""
    n = int(n)
    if n < 0:
        return "ناقص " + to_words(-n)
    if n < 20:
        return UNITS[n]
    if n < 100:
        t, u = divmod(n, 10)
        if u == 0:
            return TENS[n]
        return f"{COMPOUND_UNIT.get(u, UNITS[u])} و{TENS[t * 10]}"
    if n < 1000:
        h, rest = divmod(n, 100)
        return HUNDREDS[h * 100] + (f" و{to_words(rest)}" if rest else "")
    th, rest = divmod(n, 1000)
    head = {1: "ألف", 2: "ألفين"}.get(th) or (f"{to_words(th)} آلاف" if th <= 10 else f"{to_words(th)} ألف")
    return head + (f" و{to_words(rest)}" if rest else "")


def split_money(amount: float) -> tuple[int, int]:
    millimes = int(round(float(amount) * 1000))
    return millimes // 1000, millimes % 1000


def money_words(amount: float | dict | None) -> str:
    """17.021 (or {dinars:17, millimes:21}) -> 'سبعطاش دينار وواحد وعشرين مليم'; 18.5 -> 'ثمنطاش دينار ونص'.
    'ونص' only for exactly 500 millimes. Never rounds."""
    if amount is None:
        return ""
    d, m = (int(amount["dinars"]), int(amount["millimes"])) if isinstance(amount, dict) else split_money(amount)
    if d == 0:
        return f"{to_words(m)} مليم"
    head = "دينار" if d == 1 else f"{to_words(d)} دينار"
    if m == 0:
        return head
    if m == 500:
        return f"{head} ونص"
    return f"{head} و{to_words(m)} مليم"


def kg_words(kg: float) -> str:
    """8.437 -> 'ثمنية كيلو وربعمية وسبعة وثلاثين غرام' (exact, no rounding beyond the gram)."""
    grams = int(round(float(kg) * 1000))
    k, g = divmod(grams, 1000)
    if k == 0:
        return f"{to_words(g)} غرام"
    head = "كيلو" if k == 1 else f"{to_words(k)} كيلو"
    if g == 0:
        return head
    if g == 500:
        return f"{head} ونص"
    return f"{head} و{to_words(g)} غرام"


def count_words(n: int, noun: str = "") -> str:
    return f"{to_words(n)} {noun}".strip()


# ---------------------------------------------------------------- reading numbers back
_WORDS: dict[str, int] = {}
for _d in (UNITS, TENS, HUNDREDS):
    for _v, _w in _d.items():
        _WORDS[_w] = _v
_WORDS.update({"اثنين": 2, "ثنين": 2, "زوز": 2, "ثلاث": 3, "تلاثة": 3, "اربعة": 4, "اربعطاش": 14, "ثمانية": 8,
               "اربعين": 40, "ألف": 1000, "الف": 1000, "ألفين": 2000, "الفين": 2000, "آلاف": 1000, "الاف": 1000,
               "مائة": 100, "ميه": 100, "ثلاثة": 3, "وحدة": 1})
_MSA = {"إحدى عشر": 11, "احدى عشر": 11, "إحدا عشر": 11, "اثنا عشر": 12, "اثني عشر": 12, "ثلاثة عشر": 13}
_PREFIXES = ("وال", "بال", "لل", "ال", "و", "ب", "ل", "بـ")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_TOKEN = re.compile(r"[ء-يً-ْٮ-ۓ]+|\d+(?:[.,:]\d+)?")  # letters, not ، ؟ punctuation


def _word_value(tok: str) -> int | None:
    if tok in _WORDS:
        return _WORDS[tok]
    for p in _PREFIXES:
        if tok.startswith(p) and tok[len(p):] in _WORDS:
            return _WORDS[tok[len(p):]]
        if tok.startswith(p):
            for p2 in _PREFIXES:  # "وبال..." style double prefix
                rest = tok[len(p):]
                if rest.startswith(p2) and rest[len(p2):] in _WORDS:
                    return _WORDS[rest[len(p2):]]
    return None


def extract_numbers(text: str) -> list[int]:
    """Numbers a sentence states, in order: digits (Western / Arabic-Indic; '07:30' -> 7, 30; '17.021' -> 17, 21)
    and Tunisian number words, consecutive words joined ('مية وخمسة وعشرين' -> 125, 'ثلاث مية' -> 300).
    'نص' / 'ربع' are not counted (half / quarter)."""
    text = (text or "").translate(_ARABIC_DIGITS)
    for msa, v in _MSA.items():
        text = text.replace(msa, f" {v} ")
    out: list[int] = []
    group: list[int] = []

    def flush():
        if group:
            total, cur = 0, 0
            for v in group:
                if v in (100, 1000) and 0 < cur < 10:   # ثلاث مية -> 300
                    cur *= v
                elif v >= 1000 and cur:
                    total += cur * v
                    cur = 0
                else:
                    cur += v
            out.append(total + cur)
            group.clear()

    for m in _TOKEN.finditer(text):
        tok = m.group(0)
        if tok[0].isdigit():
            flush()
            for part in re.split(r"[.,:]", tok):
                if part:
                    out.append(int(part))
            continue
        v = _word_value(tok)
        if v is None:
            flush()
            continue
        joined = tok.startswith("و") and tok not in _WORDS  # "وعشرين" continues the number
        if group and not joined and not (v in (100, 1000) and group and group[-1] < 10):
            flush()
        group.append(v)
    flush()
    return out


def has_msa_numbers(text: str) -> bool:
    return any(k in (text or "") for k in _MSA)
