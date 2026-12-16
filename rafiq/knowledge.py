"""Verified knowledge base for Rafiq (decision #58): rafiq/prompts/knowledge_base.yaml (TO REVIEW BY TEAM).

- prompt_block(): the facts as given to the deliberate model (cite them as "kb:<id>").
- by_id(): {id: fact} for the fact check (a "kb:<id>" source resolves to the fact's en + darija text).
- match(text, topic): facts relevant to the worker's message (keywords first, then topic), best first; used to
  (1) reject an "I'm not sure" reply when the base covers the question, and (2) speak the fact's Darija text when
  the thinking model is too slow, instead of a bare "I'm not sure".
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PATH = Path(__file__).resolve().parent / "prompts" / "knowledge_base.yaml"


@lru_cache(maxsize=2)
def _load(path: str, mtime: float) -> tuple[dict[str, Any], ...]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    facts = []
    for f in data.get("facts") or []:
        if f.get("id") and f.get("en") and f.get("darija"):
            facts.append({"id": f["id"], "topics": list(f.get("topics") or []),
                          "keywords": [str(k) for k in f.get("keywords") or []], "en": str(f["en"]).strip(),
                          "darija": str(f["darija"]).strip(), "callback": bool(f.get("callback"))})
    return tuple(facts)


def facts(path: Path | None = None) -> list[dict[str, Any]]:
    p = Path(path or PATH)
    return list(_load(str(p), p.stat().st_mtime)) if p.exists() else []


def by_id() -> dict[str, dict[str, Any]]:
    return {f["id"]: {"en": f["en"], "darija": f["darija"]} for f in facts()}


def prompt_block() -> str:
    lines = ["KNOWLEDGE BASE (verified ReMedina rules; cite as \"kb:<id>\"; say them simply, never add to them):"]
    lines += [f"- kb:{f['id']}: {f['en']}" for f in facts()]
    return "\n".join(lines)


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFC", (t or "").lower())
    t = re.sub(r"[ً-ْـ]", "", t)
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


def match(text: str, topic: str | None = None, limit: int = 3) -> list[dict[str, Any]]:
    """Facts for this message: keyword hits score 2 each, a topic match 1; only facts with a keyword hit, or (when
    nothing hits) facts of the topic, are returned. Best first; stable order from the file on ties."""
    t = _norm(text)
    scored = []
    for i, f in enumerate(facts()):
        hits = sum(1 for k in f["keywords"] if _norm(k) in t)
        score = 2 * hits + (1 if topic and topic in f["topics"] else 0)
        if hits:
            scored.append((score, -i, f))
    if not scored and topic and topic not in ("other", "flow", "confusion"):  # only specific topics
        scored = [(1, -i, f) for i, f in enumerate(facts()) if topic in f["topics"]][:1]
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [f for _, _, f in scored[:limit]]
