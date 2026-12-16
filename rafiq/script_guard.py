"""Arabic-script check for Darija replies, before TTS (decision #45).

The ar-TN voice reads Latin letters badly, so a Darija reply must be 100% Arabic script (place names, loanwords,
numbers as words). Only the words in ALLOWED_LATIN may stay in Latin letters. French / English calls are not checked.

    status, text = await enforce_arabic_script(reply, rewrite)     # status: ok | rewritten | failed
    failed -> caller plays the "holding" fixed line and logs it.

No Pipecat import: used by brain.py (text mode) and bot.py (voice, ScriptGuardProcessor).
"""
from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable

log = logging.getLogger("rafiq.script_guard")

ALLOWED_LATIN = {"remedina"}  # brand name only (case-insensitive); was "reloop" before the rename (decision #63)
_LATIN_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’\-][A-Za-zÀ-ÖØ-öø-ÿ]+)*")

REWRITE_SYSTEM = (
    "You fix replies of Rafiq, a Tunisian Darija phone assistant, before they go to an Arabic text-to-speech voice.\n"
    "Rewrite the reply ENTIRELY in Arabic script, in Tunisian Darija, with the same meaning and the same facts.\n"
    "- Place names in Arabic script: Bab Souika -> باب سويقة, Medina -> المدينة, Ettadhamen -> التضامن, "
    "Ben Arous -> بن عروس, Ariana -> أريانة, Manouba -> منوبة. Slugs like bab-souika are place names too.\n"
    "- French loanwords in Arabic script: mission -> ميسيون, coopérative -> كوبيراتيف, plastique -> بلاستيك, "
    "canettes -> كانيتات, karton -> كرتون, gants -> قفازات.\n"
    "- Numbers as Tunisian words, with exactly the same value (14 -> أربعطاش, 18.5 -> ثمنطاش ونص).\n"
    "- Only the word ReMedina may stay in Latin letters. No other Latin letter at all.\n"
    "- Never add, remove or change a fact, price, time or place. Output only the rewritten reply, nothing else."
)

Rewriter = Callable[[str], Awaitable[str]]


def is_darija(language: str | None) -> bool:
    return (language or "darija").lower() not in ("fr", "french", "français", "francais", "en", "english")


def latin_words(text: str, allowed: set[str] | None = None) -> list[str]:
    """Latin-letter words in `text` that are not allowed (case-insensitive)."""
    allowed = ALLOWED_LATIN if allowed is None else {a.lower() for a in allowed}
    return [w for w in _LATIN_WORD.findall(text or "") if w.lower() not in allowed]


def needs_rewrite(text: str, language: str | None = "darija") -> bool:
    return is_darija(language) and bool(latin_words(text))


async def enforce_arabic_script(text: str, rewrite: Rewriter | None, language: str | None = "darija"
                                ) -> tuple[str, str, dict[str, Any]]:
    """Returns (status, text, info). status: 'ok' (unchanged), 'rewritten' (fixed by one model call) or
    'failed' (still Latin, or the rewrite call failed): the caller then uses the holding line."""
    bad = latin_words(text) if is_darija(language) else []
    if not bad:
        return "ok", text, {}
    info: dict[str, Any] = {"latin_words": bad, "original": text}
    if rewrite is None:
        log.warning(f"Darija reply has Latin words {bad}; no rewriter -> holding line")
        return "failed", text, {**info, "error": "no_rewriter"}
    try:
        fixed = (await rewrite(text) or "").strip()
    except Exception as e:  # noqa: BLE001 - API error, timeout: never break the call
        log.warning(f"Arabic-script rewrite failed ({type(e).__name__}); holding line")
        return "failed", text, {**info, "error": type(e).__name__}
    still = latin_words(fixed)
    if not fixed or still:
        log.warning(f"Arabic-script rewrite still has Latin words {still}; holding line")
        return "failed", fixed, {**info, "rewritten": fixed, "still_latin": still}
    log.info(f"Darija reply rewritten in Arabic script (Latin words were {bad})")
    return "rewritten", fixed, {**info, "rewritten": fixed}


def anthropic_rewriter(client: Any, model: str, max_tokens: int = 1500) -> Rewriter:
    """One non-streaming Messages API call (Anthropic SDK client: sync or async)."""
    async def rewrite(text: str) -> str:
        res = client.messages.create(model=model, max_tokens=max_tokens, system=REWRITE_SYSTEM,
                                     output_config={"effort": "low"},
                                     messages=[{"role": "user", "content": text}])
        if hasattr(res, "__await__"):
            res = await res
        if getattr(res, "stop_reason", None) == "refusal":
            raise RuntimeError("refusal")
        if getattr(res, "stop_reason", None) == "max_tokens":
            # a cut rewrite must never be spoken (severe reply cut mid-sentence, decision #60): treat as failed
            raise RuntimeError("rewrite truncated (max_tokens)")
        return "".join(getattr(b, "text", "") for b in res.content if getattr(b, "type", "") == "text")
    return rewrite


_SENTENCE_END = re.compile(r"([.!?؟。\n]+)")


def split_sentences(buffer: str) -> tuple[list[str], str]:
    """Complete sentences in `buffer` and the unfinished rest (used by the streaming voice guard)."""
    parts = _SENTENCE_END.split(buffer)
    done, i = [], 0
    while i + 1 < len(parts):
        s = (parts[i] + parts[i + 1])
        if s.strip():
            done.append(s)
        i += 2
    return done, parts[i] if i < len(parts) else ""
