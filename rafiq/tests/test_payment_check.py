"""Payment check call (decision #67): after a collaborator clicked 'I paid the worker in cash', Rafiq says the amounts
(from the backend), asks 'did you receive X dinars in cash?' and records yes / no (voice or keypad 1 / 2)
deterministically with confirm_cash_received."""
from __future__ import annotations

import pytest

from confirmation import dispute_sentence, payment_check_question, payment_check_sentences, yes_no
from tests.fake_llm import FakeClient, text
from tests.test_deliberate import SUMMARY, make, run
from voice_lines import line_text

PC_SUMMARY = {**SUMMARY, "paid": True}
NO_RESULT = {"ok": True, "answer": "no", "mission_id": "m1", "cooperative_pays": 9.456,
             "cooperative_pays_words": {"dinars": 9, "millimes": 456}, "micropoint_name": "Micro-point Bab Souika",
             "supervisor_alerted": True, "penalty": 0}


@pytest.mark.parametrize("said,expected", [
    ("إيه وصلني", "yes"), ("ey wselni", "yes"), ("oui", "yes"), ("yes I got it", "yes"), ("نعم", "yes"),
    ("[DTMF 1] The worker pressed 1: yes / I want to work / I accept.", "yes"), ("1", "yes"),
    ("لا ما وصلني شي", "no"), ("ما خلصنيش", "no"), ("ma wselnich", "no"), ("non", "no"), ("no he didn't", "no"),
    ("[DTMF 2] The worker pressed 2: no / I decline. No penalty.", "no"), ("2", "no"),
    ("شنوة؟", None), ("el 7ar barcha", None),
])
def test_yes_no_classifier(said, expected):
    assert yes_no(said) == expected


def test_payment_check_sentences_say_backend_amounts_and_ask_the_cash_question():
    s = payment_check_sentences(PC_SUMMARY, {})
    joined = " ".join(s)
    assert "ثمنية كيلو وربعمية غرام" in joined and "ستة دينار وسبعمية وعشرين مليم" in joined   # qty x price = subtotal
    assert "حداش دينار وثمنمية وعشرين مليم" in joined                                         # total
    assert "حقك إنت: تسعة دينار وربعمية وستة وخمسين مليم" in joined                            # share
    assert "خمسمية وواحد وتسعين مليم" in joined and "واحد وخمسين دينار" in joined             # protection, month
    assert s[-1] == payment_check_question(PC_SUMMARY) and "كاش" in s[-1] and s[-1].endswith("؟")
    assert "تسعة دينار وربعمية وستة وخمسين مليم" in dispute_sentence(NO_RESULT)


def _brain(seen, reply=None):
    replies = {"get_delivery_summary": PC_SUMMARY, "get_earnings": {"earned_this_month": 51.0},
               "confirm_cash_received": reply or {"ok": True, "answer": "yes", "mission_id": "m1"}}
    return make(FakeClient([[text("باهي.")]]), seen, replies=replies, reason="payment_check", mission_id="m1")


def test_opening_then_yes_releases_without_the_llm():
    seen, said = [], []
    b = _brain(seen)
    run(b.opening(on_text=said.append))
    assert said[0] == line_text("greeting") and said[-1] == line_text("payment_check_keypad")
    assert said[-2] == payment_check_question(PC_SUMMARY) and b.payment_check_pending
    out = run(b.turn("إيه وصلني", None))
    assert out == line_text("payment_check_thanks")
    assert ("confirm_cash_received", {"mission_id": "m1", "received": True, "via": "voice",
                                      "worker_id": "w-am-salah"}) in seen
    assert b.client.requests == [] and not b.payment_check_pending  # deterministic: no LLM call
    assert b.routes[-1]["reason"] == "payment_check yes"


def test_keypad_2_opens_the_dispute_and_says_the_cooperative_amount():
    seen = []
    b = _brain(seen, NO_RESULT)
    run(b.opening())
    out = run(b.turn("[DTMF 2] The worker pressed 2: no / I decline. No penalty.", None))
    assert out.startswith(line_text("payment_check_dispute"))
    assert "تسعة دينار وربعمية وستة وخمسين مليم" in out and "الميكرو بوان" in out
    body = next(bd for n, bd in seen if n == "confirm_cash_received")
    assert body["received"] is False and body["via"] == "keypad"


def test_unclear_answer_is_asked_again_then_the_model_takes_over():
    seen = []
    b = _brain(seen)
    run(b.opening())
    assert run(b.turn("شنوة؟", None)) == line_text("payment_check_repeat")
    assert b.payment_check_pending and not [n for n, _ in seen if n == "confirm_cash_received"]
    run(b.turn("bslema y3aychek", None))  # unclear twice: the normal brain answers (it has the same tool)
    assert not b.payment_check_pending and not b.routes[-1]["reason"].startswith("payment_check")


def test_backend_error_falls_back_to_the_honest_line():
    seen = []
    b = _brain(seen, {"ok": False, "error": "hold_released"})
    run(b.opening())
    assert run(b.turn("ey", None)) == line_text("not_sure_callback")
    assert any(e["type"] == "payment_check_failed" for e in b.events)


def test_new_fixed_lines_are_arabic_script_and_have_fr():
    import script_guard
    for lid in ("payment_check_keypad", "payment_check_thanks", "payment_check_dispute", "payment_check_repeat"):
        assert script_guard.latin_words(line_text(lid)) == []
        assert line_text(lid, "fr") != line_text(lid)
