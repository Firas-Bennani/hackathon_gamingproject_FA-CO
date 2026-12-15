"""Rafiq evaluation (spec §11.2 #6): STT word error rate, intent accuracy, latency.

  .venv/Scripts/python rafiq/eval/run_eval.py --dry-run          # check manifest + files, no API call
  .venv/Scripts/python rafiq/eval/run_eval.py                    # Groq Whisper STT + keyword intent (cheap)
  .venv/Scripts/python rafiq/eval/run_eval.py --llm-intent       # also Claude intent classification (costs tokens)

Input: rafiq/eval/utterances/manifest.yaml (see manifest.example.yaml) + the WAV files (TEAM records them).
Output: rafiq/eval/reports/<timestamp>.csv and .md. Change ONE thing at a time (hint, model, VAD...) and re-run.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import statistics
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx
import yaml

HERE = Path(__file__).resolve().parent
RAFIQ = HERE.parent
sys.path.insert(0, str(RAFIQ))
from envload import load_env, require_keys  # noqa: E402  (python-dotenv, repo-root .env)

load_env()
UTT = HERE / "utterances"
REPORTS = HERE / "reports"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
INTENTS = ["greeting_ok", "unwell_mild", "unwell_severe", "available_yes", "available_no", "ask_price", "accept",
           "decline", "contest", "location", "french_switch", "confused"]

# Keyword baseline (Arabic script + Latin). TO REVIEW BY NATIVE SPEAKER.
KEYWORDS = [
    ("unwell_severe", ["نطيح", "صدري", "نقيء", "ما نجمش نوقف", "nti7", "sadri", "190"]),
    ("unwell_mild", ["ما نحسش روحي", "راسي يدور", "تاعب", "nhessech", "ta3eb", "ydour"]),
    ("contest", ["موش موافق", "mouch mwafe9", "ظلم", "الميزان"]),
    ("ask_price", ["قداش", "السوم", "9addech", "soum", "prix", "combien"]),
    ("decline", ["لا ما نحبش", "ما نحبش", "ma n7ebch", "non merci"]),
    ("accept", ["نقبل", "باهي", "behi", "n9bel", "d'accord", "ok"]),
    ("available_no", ["اليوم لا", "ما نخدمش", "ma nekhdemch"]),
    ("available_yes", ["نحب نخدم", "نخدم", "nekhdem"]),
    ("location", ["باب سويقة", "المدينة", "bab souika", "medina", "كيف البارح"]),
    ("french_switch", ["français", "francais", "فرنساوي"]),
    ("greeting_ok", ["لاباس", "الحمد لله", "labes", "hamdoullah", "7amdoulillah"]),
]


def norm(text: str) -> list[str]:
    """Normalise Arabic for WER: drop diacritics/tatweel/punctuation, unify alef/ya/ta marbuta forms."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = re.sub(r"[ً-ْـ]", "", t)  # harakat + tatweel
    t = re.sub(r"[إأآا]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"[^\w\s']", " ", t)
    return t.split()


def wer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0 if not h else 1.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r)


def keyword_intent(text: str) -> str:
    low = " ".join(norm(text))
    for intent, words in KEYWORDS:
        if any(" ".join(norm(w)) in low for w in words):
            return intent
    return "confused"


def groq_stt(path: Path, hint: str) -> tuple[str, float]:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY missing in .env")
    t0 = time.perf_counter()
    with open(path, "rb") as f:
        r = httpx.post(GROQ_URL, headers={"Authorization": f"Bearer {key}"}, timeout=30,
                       files={"file": (path.name, f, "audio/wav")},
                       data={"model": os.environ.get("GROQ_STT_MODEL", "whisper-large-v3"), "language": "ar",
                             "prompt": hint, "response_format": "json", "temperature": "0"})
    r.raise_for_status()
    return r.json().get("text", ""), (time.perf_counter() - t0) * 1000


def llm_intent(client, text: str) -> tuple[str, float]:
    t0 = time.perf_counter()
    msg = client.messages.create(
        model=os.environ.get("RAFIQ_LLM_MODEL", "claude-haiku-5-5"), max_tokens=256,
        output_config={"effort": "low"},
        system="Classify a Tunisian waste collector's phone utterance (Darija) into exactly one intent from: "
               + ", ".join(INTENTS) + ". Reply with the intent name only.",
        messages=[{"role": "user", "content": text}])
    out = "".join(b.text for b in msg.content if b.type == "text").strip().lower()
    return (out if out in INTENTS else "confused"), (time.perf_counter() - t0) * 1000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(UTT / "manifest.yaml"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--llm-intent", action="store_true")
    ap.add_argument("--no-hint", action="store_true", help="A/B test: run Whisper without stt_hint.txt")
    a = ap.parse_args()
    mpath = Path(a.manifest)
    if not mpath.exists():
        print(f"No manifest at {mpath}. Copy utterances/manifest.example.yaml to manifest.yaml and record the WAVs (TEAM).")
        return 2
    items = yaml.safe_load(mpath.read_text(encoding="utf-8")) or []
    missing = [it["file"] for it in items if not (UTT / it["file"]).exists()]
    bad_intent = [it["file"] for it in items if it.get("intent") not in INTENTS]
    print(f"{len(items)} utterances, {len(missing)} missing WAV, {len(bad_intent)} unknown intents")
    for f in missing:
        print("  missing:", f)
    for f in bad_intent:
        print("  unknown intent:", f)
    if a.dry_run:
        # sanity-check the scorers on the expected transcripts themselves (should be WER 0, keyword intent ~ok)
        ok = sum(keyword_intent(it["expected_transcript"]) == it.get("intent") for it in items)
        print(f"dry run: keyword intent on reference transcripts = {ok}/{len(items)}")
        return 0 if not missing and not bad_intent else 1
    require_keys(["GROQ_API_KEY"] + (["ANTHROPIC_API_KEY"] if a.llm_intent else []), "the STT eval",
                 hint="  (no key needed for: run_eval.py --dry-run)")
    hint = "" if a.no_hint else (RAFIQ / "prompts" / "stt_hint.txt").read_text(encoding="utf-8").strip()
    client = None
    if a.llm_intent:
        import anthropic
        client = anthropic.Anthropic()
    rows = []
    for it in items:
        if it["file"] in missing:
            continue
        row = {"file": it["file"], "speaker": it.get("speaker", ""), "expected": it["expected_transcript"],
               "intent": it.get("intent")}
        try:
            hyp, stt_ms = groq_stt(UTT / it["file"], hint)
            row.update(transcript=hyp, wer=round(wer(it["expected_transcript"], hyp), 3), stt_ms=round(stt_ms))
            row["kw_intent"] = keyword_intent(hyp)
            if client:
                row["llm_intent"], row["llm_ms"] = llm_intent(client, hyp)
                row["llm_ms"] = round(row["llm_ms"])
        except Exception as e:  # noqa: BLE001
            row["error"] = f"{type(e).__name__}: {e}"[:200]
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
    good = [r for r in rows if "error" not in r]
    REPORTS.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    keys = sorted({k for r in rows for k in r})
    with open(REPORTS / f"{stamp}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    def pct(xs):
        return f"{100 * sum(xs) / len(xs):.0f}%" if xs else "n/a"

    def p(xs, q):
        return f"{statistics.quantiles(xs, n=20)[q] if len(xs) >= 2 else (xs[0] if xs else 0):.0f} ms"

    stt = [r["stt_ms"] for r in good]
    lines = [f"# Rafiq eval {stamp}", "", f"- utterances: {len(rows)} ({len(rows) - len(good)} errors)",
             f"- hint: {'off' if a.no_hint else 'stt_hint.txt'}; model: {os.environ.get('GROQ_STT_MODEL', 'whisper-large-v3')}",
             f"- mean WER: {statistics.mean([r['wer'] for r in good]):.3f}" if good else "- mean WER: n/a",
             f"- keyword intent accuracy: {pct([r['kw_intent'] == r['intent'] for r in good])}",
             f"- LLM intent accuracy: {pct([r.get('llm_intent') == r['intent'] for r in good if 'llm_intent' in r])}",
             f"- STT latency: median {p(stt, 9)}, p90 {p(stt, 17)}" if stt else "- STT latency: n/a",
             "", "Budget (spec §11.1): STT 300-600 ms; end of speech -> first audio < 2 s."]
    (REPORTS / f"{stamp}.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
