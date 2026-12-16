"""Pronunciation dictionary (Part E3): respell words the ar-TN voice mispronounces, ONLY for text-to-speech.

    speakable("فما ميسيون في باب سويقة", "darija") -> "فما مِيسْيُونْ في بابْ سْوِيقَة"

Logs, captions and the conversation history keep the normal spelling. French/English text is never changed.
The dictionary hash is part of the audio cache key (voice_lines.cache_path), so editing an entry re-synthesises.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parent / "prompts" / "pronunciation.yaml"
_AR = "\\u0621-\\u064A\\u064B-\\u0652\\u066E-\\u06D3"  # Arabic LETTERS + marks (not the comma ، or ؟)


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> tuple[tuple[tuple[str, str], ...], str]:
    raw = Path(path).read_bytes()
    data = yaml.safe_load(raw.decode("utf-8")) or {}
    pairs = [(str(e["word"]).strip(), str(e["say"]).strip()) for e in data.get("entries") or []
             if e.get("word") and e.get("say")]
    pairs.sort(key=lambda p: len(p[0]), reverse=True)  # longest first: "باب سويقة" before "باب"
    digest = hashlib.sha256(repr(pairs).encode("utf-8")).hexdigest()[:8]
    return tuple(pairs), digest


def entries(path: Path | None = None) -> list[tuple[str, str]]:
    p = Path(path or PATH)
    if not p.exists():
        return []
    return list(_load(str(p), p.stat().st_mtime)[0])


def dict_hash(path: Path | None = None) -> str:
    p = Path(path or PATH)
    return _load(str(p), p.stat().st_mtime)[1] if p.exists() else "none"


def is_arabic_voice(voice: str | None) -> bool:
    return (voice or "").lower().startswith("ar-")


def apply(text: str, path: Path | None = None) -> str:
    """Whole-word replacement (a word is not part of a longer Arabic word); longest entries first, one pass, so a
    respelling is never respelled again."""
    pairs = entries(path)
    if not pairs or not text:
        return text
    rx = re.compile("|".join(rf"(?<![{_AR}]){re.escape(w)}(?![{_AR}])" for w, _ in pairs))
    table = dict(pairs)
    return rx.sub(lambda m: table[m.group(0)], text)


def speakable(text: str, voice_or_language: str | None, raw: bool = False) -> str:
    """Text actually sent to the TTS. Arabic voices / Darija only; raw=True skips the dictionary (scripts/say.py)."""
    v = (voice_or_language or "").lower()
    if raw or not (is_arabic_voice(v) or v in ("darija", "ar", "")):
        return text
    return apply(text)
