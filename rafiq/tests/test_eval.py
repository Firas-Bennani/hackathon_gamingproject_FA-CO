import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from run_eval import keyword_intent, wer  # noqa: E402


def test_wer_normalises_arabic():
    assert wer("ما نحسّش روحي لاباس", "ما نحسش روحي لاباس") == 0.0  # shadda ignored
    assert wer("قداش السوم", "قداش") == 0.5
    assert wer("", "") == 0.0


def test_keyword_intent_baseline():
    assert keyword_intent("صدري يوجع وباش نطيح") == "unwell_severe"
    assert keyword_intent("ma nhessech rou7i labes") == "unwell_mild"
    assert keyword_intent("9addech?") == "ask_price"
    assert keyword_intent("hello there") == "confused"
