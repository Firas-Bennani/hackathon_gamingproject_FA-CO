"""Confirmation call after delivery (Part D5): the sentences are BUILT FROM BACKEND NUMBERS, not written by the LLM.

Input: the Rafiq tool get_delivery_summary (every quantity, unit price, subtotal, total, share already calculated)
and get_earnings. Output: Darija sentences (Arabic script, Tunisian number words via darija_numbers) said after the
greeting; then the LLM continues (asks how the worker is, handles a payment problem -> request_human_callback).
TO REVIEW BY NATIVE SPEAKER: every Darija template below.
"""
from __future__ import annotations

from typing import Any

from darija_numbers import count_words, kg_words, money_words

MATERIAL_AR = {"pet": "البلاستيك", "can": "الكانيت", "cardboard": "الكرتون", "glass": "البلار", "organic": "العضوي",
               "wood": "الخشب"}
EXTRA_AR = {"distance": "زيادة الطريق", "medina_stairs": "زيادة الدروج والزناقي", "extra_stops": "زيادة الديار",
            "quality_bonus": "بونيس الفرز النظيف", "heat_bonus": "بونيس السخانة",
            "minimum_guarantee": "الضمان على ثمن القشّار", "estimate_guarantee": "الضمان على السوم اللي قبلت بيه"}


def _money(d: dict, key: str) -> str:
    w = d.get(f"{key}_words")
    if isinstance(w, dict):
        return money_words(w)
    return money_words(d.get(key)) if d.get(key) is not None else ""


def _quantity(line: dict) -> str:
    if line.get("unit") == "item":
        return count_words(int(line.get("quantity") or 0), "حبة")
    return kg_words(float(line.get("quantity") or 0))


def _unit(line: dict) -> str:
    return "للحبة" if line.get("unit") == "item" else "للكيلو"


def confirmation_sentences(summary: dict[str, Any], earnings: dict[str, Any] | None = None) -> list[str]:
    """One sentence per material, then total, cash received (or still due), protection saved, month total."""
    out: list[str] = ["رفيق معاك على الميسيون اللي وصلتها اليوم، هاو الحساب."]
    for ln in summary.get("lines") or []:
        mat = MATERIAL_AR.get(ln.get("material"), ln.get("material", ""))
        out.append(f"{mat}: {_quantity(ln)}، بـ{_money(ln, 'unit_price')} {_unit(ln)}، يعني {_money(ln, 'subtotal')}.")
    for ex in summary.get("extras") or []:
        name = EXTRA_AR.get(ex.get("key"), ex.get("key", ""))
        out.append(f"{name}: {_money(ex, 'amount')}.")
    out.append(f"المجموع الكل متاع الميسيون: {_money(summary, 'total')}.")
    if summary.get("paid"):
        paid = summary.get("paid_words") or summary.get("paid_amount")
        how = "كاش" if summary.get("method") in (None, "cash") else "في الواليت"
        out.append(f"وصلك اليوم {money_words(paid)} {how}.")
    else:
        out.append(f"الشريك لازمو يخلصك {_money(summary, 'worker_share')}. كان فما مشكلة، قلّي.")
    if summary.get("protection_saved") is not None:
        out.append(f"و{_money(summary, 'protection_saved')} تحطو في صندوق الحماية متاعك.")
    month = (summary.get("month_total_earned") if summary.get("month_total_earned") is not None
             else (earnings or {}).get("paid_this_month"))
    if month is not None:
        words = summary.get("month_total_earned_words") or (earnings or {}).get("paid_this_month_words") or month
        out.append(f"الشهر هذا، ربحت في المجموع {money_words(words)}.")
    return out


# ---------------------------------------------------------------- payment check call (decision #67)
def payment_check_sentences(summary: dict[str, Any], earnings: dict[str, Any] | None = None) -> list[str]:
    """Collaborator platform: quantity x unit price = subtotal per material, total, the worker's share, protection
    saved, month total, then the question "did you receive X dinars in cash?" (X = the share, from the backend).
    TO REVIEW BY NATIVE SPEAKER."""
    out: list[str] = ["رفيق معاك على الميسيون اللي سلّمتها للشريك اليوم، هاو الحساب."]
    for ln in summary.get("lines") or []:
        mat = MATERIAL_AR.get(ln.get("material"), ln.get("material", ""))
        out.append(f"{mat}: {_quantity(ln)}، بـ{_money(ln, 'unit_price')} {_unit(ln)}، يعني {_money(ln, 'subtotal')}.")
    for ex in summary.get("extras") or []:
        name = EXTRA_AR.get(ex.get("key"), ex.get("key", ""))
        out.append(f"{name}: {_money(ex, 'amount')}.")
    out.append(f"المجموع الكل: {_money(summary, 'total')}.")
    out.append(f"حقك إنت: {_money(summary, 'worker_share')}.")
    if summary.get("protection_saved") is not None:
        out.append(f"و{_money(summary, 'protection_saved')} تحطو في صندوق الحماية متاعك.")
    month = (summary.get("month_total_earned") if summary.get("month_total_earned") is not None
             else (earnings or {}).get("earned_this_month"))
    if month is not None:
        words = summary.get("month_total_earned_words") or (earnings or {}).get("earned_this_month_words") or month
        out.append(f"الشهر هذا، ربحت في المجموع {money_words(words)}.")
    out.append(payment_check_question(summary))
    return out


def payment_check_question(summary: dict[str, Any]) -> str:
    return f"قلّي بالصراحة: وصلك {_money(summary, 'worker_share')} كاش في يدك؟"


def dispute_sentence(result: dict[str, Any]) -> str:
    """After 'no': the amount the cooperative pays from the guarantee (backend number) and where."""
    amount = result.get("cooperative_pays_words") or result.get("cooperative_pays")
    where = "في الميكرو بوان" if result.get("micropoint_name") else "من الكوبيراتيف"
    return f"الكوبيراتيف باش تخلصك {money_words(amount)} {where}، من الضمان اللي حطّو الشريك."


# yes / no in Darija (Arabic + Latin chat), French, English, keypad. TO REVIEW BY NATIVE SPEAKER.
_YES = ["[dtmf 1]", "إيه", "ايه", "اي", "أي", "نعم", "وصلني", "وصلوني", "خلصني", "خلصوني", "تخلصت", "مريقل", "باهي",
        "eyh", "ey", "ih", "na3em", "wselni", "khalesni", "t5alast", "oui", "ouais", "yes", "yeah", "yep", "j'ai reçu",
        "i got", "received"]
_NO = ["[dtmf 2]", "لا", "لالا", "ما وصلني", "ماوصلني", "ما خلصنيش", "ما خلصونيش", "ما تخلصتش", "ما عطانيش", "ما عطاونيش",
       "lala", "ma wselnich", "ma khalesnich", "non", "pas reçu", "pas payé", "no", "nope", "didn't", "did not",
       "not paid", "haven't"]


def yes_no(text: str) -> str | None:
    """'yes' / 'no' / None (unclear). Negative phrases win over positive words ('ما وصلني' contains 'وصلني')."""
    import re

    t = " " + re.sub(r"[،,.!?؟]", " ", (text or "").strip().lower()) + " "
    if t.strip() in ("1",) or "[dtmf 1]" in t:
        return "yes"
    if t.strip() in ("2",) or "[dtmf 2]" in t:
        return "no"
    neg = any(f" {w} " in t or (len(w) > 4 and w in t) for w in _NO)
    pos = any(f" {w} " in t or (len(w) > 4 and w in t) for w in _YES if w not in ("[dtmf 1]",))
    if neg:
        return "no"
    if pos:
        return "yes"
    return None
