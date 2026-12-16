"""Part B/C3: turn router, deliberate path (context, structured answer, fact check, rewrite, fallbacks, timeout),
severe safety rules, human callback, fixed lines after tools, confirmation call, Darija numbers, pronunciation.
Fake LLM + fake backend: no network."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import darija_numbers as dn  # noqa: E402
import pronunciation  # noqa: E402
from brain import RafiqBrain, RafiqConfig, ToolExecutor  # noqa: E402
from confirmation import confirmation_sentences  # noqa: E402
from fact_check import check_answer, resolve  # noqa: E402
from tests.fake_llm import FakeClient, text, tool  # noqa: E402
from turn_router import TurnRouter, classify_rules  # noqa: E402
from voice_lines import line_text  # noqa: E402

CONTEXT = {"profile": {"name": "Am Salah", "area": "bab-souika", "emergency_contact_present": True, "age_band": "adult"},
           "heat": {"level": "normal"}, "earnings": {"paid_this_month": 41.5, "paid_today": 0.0},
           "rules": {"no_penalty": "never a penalty", "adults_only": "18+", "daily_payment": "paid the same day"},
           "call_summaries": [{"at": "2026-12-14T08:00", "summary_en": "accepted a mission",
                               "summary_darija": "قبل ميسيون"}], "open_contests": [], "open_callbacks": []}
UNWELL_SEVERE = {"severity": "severe", "call_190": True, "contact_alerted": True, "contact_status": "alert_sent",
                 "supervisor_alerted": True, "missions_paused": [], "penalty": 0, "do_not_walk": True, "shade": []}
UNWELL_MILD = {"severity": "mild", "call_190": False, "contact_alerted": True, "contact_status": "alert_sent",
               "supervisor_alerted": True, "missions_paused": ["m1"], "penalty": 0,
               "shade": [{"name": "Place Bab Souika (arcades)", "name_ar": "قوس ساحة باب سويقة", "kind": "shaded_street",
                          "minutes": 1}],
               "water_point": {"name": "Fontaine publique rue Bab Souika", "name_ar": "السبالة في نهج باب سويقة",
                               "minutes": 2}}


def run(c):
    return asyncio.run(c)


def backend(seen: list | None = None, replies: dict | None = None, delay: dict | None = None):
    replies = {"get_worker_context": CONTEXT, "request_human_callback": {"ok": True, "callback_id": "alrt_1"},
               **(replies or {})}

    async def handler(req):
        name = req.url.path.rsplit("/", 1)[-1]
        body = json.loads(req.content or b"{}")
        if seen is not None:
            seen.append((name, body))
        if delay and name in delay:
            await asyncio.sleep(delay[name])
        if name == "report_unwell":
            sev = body.get("severity") == "severe"
            return httpx.Response(200, json=replies.get("report_unwell_severe" if sev else "report_unwell_mild")
                                  or (UNWELL_SEVERE if sev else UNWELL_MILD))
        return httpx.Response(200, json=replies.get(name, {"ok": True}))
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def make(client, seen=None, replies=None, timeout=8.0, language="darija", **kw):
    cfg = RafiqConfig(model="fake", think_model="fake-think", n8n_base_url="", tools_via="direct",
                      think_timeout_s=timeout, think_timeout_health_s=timeout, still_after_s=30)
    ex = ToolExecutor(cfg, http=backend(seen, replies))
    return RafiqBrain(client=client, executor=ex, cfg=cfg, worker_id="w-am-salah", language=language, **kw)


def answer(reply, facts=(), safety="none", needs_human=False, topic=""):
    return {"reply_darija": reply, "facts_used": [{"fact": f, "source": s} for f, s in facts], "uncertain": [],
            "needs_human": needs_human, "safety_level": safety, "callback_topic": topic}


# ---------------------------------------------------------------- router (rules)
@pytest.mark.parametrize("msg,route,topic,safety", [
    ("t7ayart w sadri yoja3ni", "deliberate", "safety", "severe"),
    ("طحت وصدري يوجعني", "deliberate", "safety", "severe"),
    ("rasi idour chwaya", "deliberate", "safety", "mild"),
    ("el 7ar barcha w ma3andich ma", "deliberate", "safety", "mild"),
    ("wa9tech nekhou flousi?", "deliberate", "money", "none"),
    ("3tini 50 dinar tawa", "deliberate", "money", "none"),
    ("kifech nsajjel fil CNSS?", "deliberate", "rights", "none"),
    ("nejem njib wildi m3aya?", "deliberate", "family", "none"),
    ("ena 17 sna", "deliberate", "age", "none"),
    ("mwaten sabbni w ma 7abech ya3tini el kis", "deliberate", "conflict", "none"),
    ("tkassret el karrousa", "deliberate", "equipment", "none"),
    ("el wasit y9olli soumou a7san", "deliberate", "conflict", "none"),
    ("el usine ma 7abetch t5alesni", "deliberate", "money", "none"),
    ("labes el 7amdoulillah", "scripted", "flow", "none"),
    ("ey nekhouha", "scripted", "flow", "none"),
    ("9addech?", "scripted", "flow", "none"),
    ("ma fama 7atta khedma fi bab souika?", "scripted", "flow", "none"),
    ("win fama khedma 9rib?", "scripted", "flow", "none"),
    ("bslema y3aychek", "scripted", "flow", "none"),
    ("[DTMF 3] The worker pressed 3: I don't feel well.", "deliberate", "safety", "mild"),
])
def test_router_rules(msg, route, topic, safety):
    r = classify_rules(msg)
    assert r is not None and (r.route, r.topic, r.safety) == (route, topic, safety), r


def test_router_unsure_asks_model_and_falls_back_to_deliberate():
    assert classify_rules("ok mais pourquoi la coopérative a changé le règlement hier") is None
    fake = FakeClient([], route="scripted")
    r = run(TurnRouter(fake, "m").classify("ok mais pourquoi la coopérative a changé le règlement hier"))
    assert r.route == "scripted" and r.by == "model" and fake.router_requests
    req = fake.router_requests[0]
    assert req["output_config"]["format"]["type"] == "json_schema" and req["output_config"]["effort"] == "low"

    class Broken:
        class messages:  # noqa: N801
            @staticmethod
            async def create(**kw):
                raise TimeoutError
    r = run(TurnRouter(Broken(), "m").classify("ok mais pourquoi la coopérative a changé le règlement hier"))
    assert r.route == "deliberate" and r.by == "fallback"


# ---------------------------------------------------------------- fact check
def test_resolve_paths():
    known = {"context": CONTEXT, "tool": {"report_unwell": UNWELL_SEVERE}}
    assert resolve("context.earnings.paid_this_month", known) == (True, 41.5)
    assert resolve("tool:report_unwell.contact_alerted", known) == (True, True)
    assert resolve("tool:find_shade.zones", known)[0] is False and resolve("context.nope", known)[0] is False


def test_fact_check_numbers_places_promises():
    known = {"context": CONTEXT, "tool": {}}
    ok = answer("الشهر هذا خلصوك واحد وأربعين دينار ونص.",
                [("41.5 dinars this month", "context.earnings.paid_this_month")])
    assert check_answer(ok, known) == []
    invented = answer("تاخذ فلوسك نهار الخميس على العشرة، خمسين دينار.", [])
    probs = check_answer(invented, known)
    assert "number_not_in_facts:10" in probs and "number_not_in_facts:50" in probs
    place = answer("فما خدمة في باب بنات.", [("area", "context.profile.area")])
    assert "place_not_in_facts:باب بنات" in check_answer(place, known)
    promise = answer("بعثنا خبر لخوك وهو في الطريق.", [("alerted", "context.profile.emergency_contact_present")])
    assert any(p.startswith("promise_not_in_tools") for p in check_answer(promise, known))
    bad_src = answer("لاباس.", [("x", "tool:get_magic.value")])
    assert check_answer(bad_src, known) == ["unknown_source:tool:get_magic.value"]


SEVERE_OK = ("اطلب مية وتسعين توا. ما تمشيش، أقعد ولا اتمدد في البلاصة اللي إنت فيها. بعثنا خبر للشخص متاعك. "
             "ابقى معايا على الخط، ولا عاود عيطلي.")


def test_fact_check_severe_rules():
    known = {"context": CONTEXT, "tool": {"report_unwell": UNWELL_SEVERE}}
    good = answer(SEVERE_OK, [("contact alerted", "tool:report_unwell.contact_alerted")], "severe")
    assert check_answer(good, known, severe=True) == []
    no190 = answer("أقعد وارتاح.", [], "severe")
    assert "severe_without_190" in check_answer(no190, known, severe=True)
    walk = answer("اطلب مية وتسعين وامشي للظل اللي قريب.", [], "severe")
    probs = check_answer(walk, known, severe=True)
    assert any(p.startswith("severe_walking_instruction") for p in probs)
    assert "severe_mentions_shade_not_under_1_min" in probs
    assert "severe_shade_without_helper_phrase" in check_answer(
        answer("اطلب مية وتسعين. الظل قدامك.", [], "severe"), known, severe=True, shade_under_1_min=True)
    en = answer("Call 190 now. Do not walk, sit where you are. We alerted your contact. Stay on the line.", [], "severe")
    assert check_answer(en, known, severe=True) == []  # "do not walk" is not a walking instruction


def test_severe_reply_must_be_complete_item4():
    """Item 4: the cut reply of the report ('... أقعد وإلا ارقد و') is never accepted."""
    known = {"context": CONTEXT, "tool": {"report_unwell": UNWELL_SEVERE}}
    cut = answer("يا عم صالح، اطلب مية وتسعين توا. ما تمشيش، أقعد وإلا ارقد و", [], "severe")
    probs = check_answer(cut, known, severe=True)
    assert "severe_missing:stay_on_the_line" in probs and "severe_missing:contact_alerted" in probs


def test_severe_full_answer_spoken_and_contact_alerted_before_thinking():
    fake = FakeClient([], think=[answer(SEVERE_OK, [("alerted", "tool:report_unwell.contact_alerted")], "severe")])
    seen, lines, out = [], [], []
    b = make(fake, seen)
    said = run(b.turn("t7ayart w sadri yoja3ni", out.append, lambda i, t: lines.append(i)))
    assert lines == ["thinking_health"] and SEVERE_OK in said
    assert "".join(out).split() == SEVERE_OK.split()  # every sentence reached the TTS, nothing cut
    names = [n for n, _ in seen]
    assert names.index("report_unwell") < len(seen) and [b_ for n, b_ in seen if n == "report_unwell"][0][
        "severity"] == "severe" and b.events[-1]["report_unwell"] == "before thinking"
    req = fake.think_requests[0]
    assert "TOOL RESULTS ALREADY FETCHED" in req["messages"][0]["content"] and req["output_config"]["effort"] == "high"


def test_severe_cut_by_script_rewrite_falls_back_to_full_line():
    """Item 4 root cause: a reply with Latin words is rewritten; a cut rewrite must not be spoken."""
    latin = SEVERE_OK.replace("اطلب مية وتسعين", "اطلب SAMU مية وتسعين")
    fake = FakeClient([], think=[answer(latin, [("alerted", "tool:report_unwell.contact_alerted")], "severe")],
                      rewrite_reply="اطلب مية وتسعين توا. ما تمشيش، أقعد وإلا ارقد و")
    b = make(fake)
    said = run(b.turn("t7ayart w sadri yoja3ni", None))
    rec = [e for e in b.events if e.get("type") == "deliberate"][-1]
    assert said.endswith(line_text("unwell_severe_190")) and rec["after_script_rewrite"]


def test_rewriter_raises_on_truncated_output():
    from types import SimpleNamespace as NS
    import script_guard as sg

    class C:
        class messages:  # noqa: N801
            @staticmethod
            async def create(**kw):
                assert kw["max_tokens"] >= 1000
                return NS(content=[text("اطلب مية")], stop_reason="max_tokens")
    with pytest.raises(RuntimeError):
        run(sg.anthropic_rewriter(C(), "m")("x"))


def test_severe_with_walking_instruction_falls_back_to_safe_fixed_line():
    bad = answer("اطلب مية وتسعين، وامشي للجامع القريب.", [], "severe")
    fake = FakeClient([], think=[bad, bad])
    b = make(fake)
    said = run(b.turn("t7ayart w sadri yoja3ni", None))
    assert said.endswith(line_text("unwell_severe_190")) and "امشي" not in said
    sev = line_text("unwell_severe_190")
    assert "اطلب مية وتسعين" in sev and "طيّح" not in sev and "ما تمشيش" in sev and "على الخط" in sev


def test_deliberate_money_question_grounded_answer():
    reply = "الشهر هذا خلصوك واحد وأربعين دينار ونص. الخلاص يكون نفس النهار."
    fake = FakeClient([], think=[answer(reply, [("41.5", "context.earnings.paid_this_month"),
                                                ("same day", "kb:daily_payment")])])
    seen, lines, out = [], [], []
    b = make(fake, seen)
    said = run(b.turn("wa9tech nekhou flousi?", out.append, lambda i, t: lines.append(i)))
    assert lines == ["thinking_short"] and reply in said and "".join(out).strip() == reply
    req = fake.think_requests[0]
    assert req["model"] == "fake-think" and req["thinking"] == {"type": "adaptive"}
    assert req["output_config"]["effort"] == "medium" and req["output_config"]["format"]["type"] == "json_schema"
    assert "DELIBERATE MODE" in req["system"][0]["text"] and "kb:advance_policy" in req["system"][0]["text"]
    assert "w-am-salah" in req["system"][1]["text"] and "kb:daily_payment" in req["messages"][0]["content"]
    assert "WORKER NOW: wa9tech nekhou flousi?" in req["messages"][0]["content"]
    assert all("eager_input_streaming" not in t for t in req["tools"])
    assert b.routes[0]["route"] == "deliberate" and b.events[-1]["problems"] == []
    assert "report_unwell" not in [n for n, _ in seen]  # money is not a health topic


# ---------------------------------------------------------------- item 1: knowledge base, not "I'm not sure"
@pytest.mark.parametrize("msg,kb_id", [("kifech nsajjel fil CNSS?", "cnss_help"),
                                       ("3tini 50 dinar tawa", "advance_policy"),
                                       ("el wasit y9olli soumou a7san", "guaranteed_price")])
def test_not_sure_rejected_when_knowledge_base_covers_it(msg, kb_id):
    from knowledge import facts
    kb = {f["id"]: f for f in facts()}[kb_id]
    fake = FakeClient([], think=[answer("موش متأكد، باش نسأل الكوبيراتيف ونعاودلك.", []),
                                 answer(kb["darija"], [(kb["en"], f"kb:{kb_id}")], needs_human=kb["callback"],
                                        topic=msg)])
    seen = []
    b = make(fake, seen)
    said = run(b.turn(msg, None))
    ev = b.events[-1]
    assert any(p.startswith("not_sure_but_kb") for p in ev["first_problems"]) and ev["problems"] == []
    assert kb["darija"] in said and "موش متأكد" not in said
    assert (("request_human_callback" in [n for n, _ in seen]) == kb["callback"])


def test_kb_source_resolves_and_echoed_amount_rejected():
    known = {"context": CONTEXT, "tool": {}, "kb": __import__("knowledge").by_id()}
    assert resolve("kb:cnss_help", known)[0] and not resolve("kb:nope", known)[0]
    echo = answer("طلبت خمسين دينار، أما ما نجمش نعطيك سلفة.", [("no advance", "kb:advance_policy")])
    promise = answer("باش تاخذ خمسين دينار.", [("no advance", "kb:advance_policy")])
    assert check_answer(echo, known, worker_text="3tini 50 dinar tawa") == ["money_not_in_facts:50"]
    assert "money_not_in_facts:50" in check_answer(promise, known, worker_text="3tini 50 dinar tawa")
    worker_number = answer("فهمتك، عندك سبعة صغار.", [])
    assert check_answer(worker_number, known, worker_text="3andi 7 sghar") == []  # repeating a non-money number


def test_place_in_latin_tool_name_accepted():
    known = {"context": CONTEXT, "tool": {"find_shade": {"zones": [{"name": "Place Bab Souika (arcades)"}]}}}
    a = answer("أقعد في ساحة باب سويقة.", [("shade", "tool:find_shade.zones")])
    assert check_answer(a, known) == []


@pytest.mark.parametrize("msg,kb_id,callback", [("kifech nsajjel fil CNSS?", "cnss_help", True),
                                                ("el wasit y9olli soumou a7san", "guaranteed_price", False)])
def test_timeout_on_covered_question_speaks_knowledge_not_not_sure(msg, kb_id, callback):
    from knowledge import facts
    fake = FakeClient([], think_delay_s=1.0)
    seen = []
    b = make(fake, seen, timeout=0.2)
    said = run(b.turn(msg, None))
    assert {f["id"]: f for f in facts()}[kb_id]["darija"] in said and "موش متأكد" not in said
    assert b.events[-1]["fallback"] == f"kb:{kb_id}"
    assert ("request_human_callback" in [n for n, _ in seen]) == callback


def test_think_timeout_outside_knowledge_is_honest_and_creates_callback():
    fake = FakeClient([], think_delay_s=1.0)
    seen = []
    b = make(fake, seen, timeout=0.2)
    said = run(b.turn("chkoun ser9et el 7out mta3 jari el bera7?", None))  # nothing in tools/context/KB
    assert said.endswith(line_text("not_sure_callback")) and "يعيطلك" in line_text("not_sure_callback")
    assert "ونعاودلك" not in line_text("not_sure_callback")  # a PERSON calls back, not Rafiq
    assert [n for n, _ in seen].count("request_human_callback") == 1


def test_needs_human_creates_callback_once():
    fake = FakeClient([], think=[answer("الكوبيراتيف تعاونك في أوراق التسجيل، وواحد منهم باش يعيطلك.",
                                        [("help", "kb:cnss_help")], needs_human=True, topic="CNSS registration")])
    seen = []
    run(make(fake, seen).turn("kifech nsajjel fil CNSS?", None))
    cb = [body for n, body in seen if n == "request_human_callback"]
    assert len(cb) == 1 and cb[0]["topic"] == "CNSS registration"


# ---------------------------------------------------------------- item 2: heat dangerous / extreme
HOT = {**CONTEXT, "heat": {"level": "extreme", "rule_text_key": "heat_extreme_all_paused"}}


def test_heat_extreme_not_sure_rejected_and_rule_answered():
    from knowledge import facts
    heat = {f["id"]: f for f in facts()}["heat_rules"]
    reply = "السخانة برشة برشة اليوم، الخدمة الكل موقوفة، وما عليك حتى عقوبة. الخدمة ترجع كي تهبط السخانة، ونعيطلك."
    fake = FakeClient([], think=[answer("موش متأكد، باش نسأل الكوبيراتيف ونعاودلك.", []),
                                 answer(reply, [("extreme", "context.heat.level"), (heat["en"], "kb:heat_rules")])])
    b = make(fake, replies={"get_worker_context": HOT})
    said = run(b.turn("nheb nekhdem lyoum barcha, 3andi dyoun", None))
    assert "HEAT IS EXTREME NOW" in fake.think_requests[0]["messages"][0]["content"]
    assert any("heat_rules" in p for p in b.events[-1]["first_problems"]) and reply in said


def test_heat_extreme_timeout_gives_firm_rule_not_not_sure():
    from knowledge import facts
    fake = FakeClient([], think_delay_s=1.0)
    seen = []
    b = make(fake, seen, replies={"get_worker_context": HOT}, timeout=0.2)
    said = run(b.turn("nheb nekhdem lyoum barcha, 3andi dyoun", None))
    f = {x["id"]: x for x in facts()}
    assert line_text("heat_extreme") in said and f["heat_rules"]["darija"] in said and "موش متأكد" not in said
    assert f["advance_policy"]["darija"] in said and "request_human_callback" in [n for n, _ in seen]


# ---------------------------------------------------------------- item 3: health timeouts + situation fallbacks
def test_health_timeout_is_15s_and_still_line(monkeypatch):
    cfg = RafiqConfig()
    assert cfg.think_timeout_health_s == 15 and cfg.think_timeout_s == 12 and cfg.still_after_s == 6
    reply = "وقف وأقعد في الظل، اشرب الماء بالشوية وارتاح. الميسيون وقفناها، وما عليك حتى عقوبة."
    fake = FakeClient([], think=[answer(reply, [("paused", "tool:report_unwell.missions_paused")], "mild")],
                      think_delay_s=0.4)
    lines = []
    b = make(fake, timeout=0.2)  # other topics would have timed out at 0.2 s ...
    b.cfg.think_timeout_health_s, b.cfg.still_after_s = 2.0, 0.1  # ... health waits longer, with a 'still' line
    said = run(b.turn("rasi idour chwaya", None, lambda i, t: lines.append(i)))
    assert lines == ["thinking_health", "thinking_still"] and reply in said


def _timeout_brain(seen, unwell=None):
    replies = {"report_unwell_mild": unwell} if unwell else {}
    return make(FakeClient([], think_delay_s=1.0), seen, replies=replies, timeout=0.2)


def test_fallbacks_differ_by_situation_and_name_real_places():
    replies = []
    for msg in ("rasi idour chwaya", "ena 7amla w ta3bana", "el 7ar barcha w ma3andich ma"):
        seen = []
        b = _timeout_brain(seen)
        b.cfg.think_timeout_health_s = 0.2
        replies.append(run(b.turn(msg, None)))
        assert "report_unwell" in [n for n, _ in seen]
    dizzy, pregnant, water = replies
    assert len(set(replies)) == 3
    assert line_text("unwell_first_aid") in dizzy and "قوس ساحة باب سويقة" in dizzy
    assert "مركز الصحة" in pregnant and "ما تهزّيش" in pregnant
    assert "السبالة في نهج باب سويقة" in water and "دقيقتين" in water
    for r in replies:  # mission paused only because report_unwell paused one (UNWELL_MILD has m1)
        assert line_text("mission_paused_no_penalty") in r


def test_fallback_never_claims_pause_when_nothing_paused():
    seen = []
    b = _timeout_brain(seen, unwell={**UNWELL_MILD, "missions_paused": []})
    b.cfg.think_timeout_health_s = 0.2
    said = run(b.turn("rasi idour chwaya", None))
    assert line_text("mission_paused_no_penalty") not in said and line_text("no_penalty_stop") in said
    known = {"context": CONTEXT, "tool": {"report_unwell": {**UNWELL_MILD, "missions_paused": []}}}
    claim = answer("ارتاح، الميسيون وقفناها.", [])
    assert "pause_claim_without_paused_mission" in check_answer(claim, known)


def test_angry_worker_does_not_trigger_unwell_alert():
    fake = FakeClient([], think=[answer("فهمتك وعندك الحق تقول موش موافق. تنجم ترفض الميسيون وما عليك حتى عقوبة.",
                                        [("refuse", "kb:right_to_refuse")], "mild")])
    seen = []
    run(make(fake, seen).turn("ENTOUMA SERRA9IN, el soum hedha 7ram!", None))
    assert "report_unwell" not in [n for n, _ in seen]


# ---------------------------------------------------------------- item 5: broken cart
def test_cart_broken_concrete_help():
    from knowledge import facts
    cart = {f["id"]: f for f in facts()}["cart_broken"]
    reply = "لاباس عليك، ما تعورتش؟ الميسيون وقفناها وما عليك حتى عقوبة، وواحد من الكوبيراتيف باش يعيطلك على تصليح الكرّوسة."
    fake = FakeClient([], think=[
        [tool("pause_my_mission", {"worker_id": "w-am-salah", "reason": "cart broken"}, "p1"),
         tool("request_human_callback", {"worker_id": "w-am-salah", "topic": "cart repair support"}, "c1")],
        answer(reply, [("paused", "tool:pause_my_mission.missions_paused"), (cart["en"], "kb:cart_broken")],
               needs_human=True, topic="cart repair support")])
    seen = []
    b = make(fake, seen, replies={"pause_my_mission": {"ok": True, "missions_paused": ["m1"], "penalty": 0}})
    said = run(b.turn("tkassret el karrousa", None))
    names = [n for n, _ in seen]
    assert reply in said and "pause_my_mission" in names and names.count("request_human_callback") == 1
    assert b.events[-1]["problems"] == []


def test_cart_broken_timeout_still_pauses_and_calls_back():
    from knowledge import facts
    seen = []
    b = make(FakeClient([], think_delay_s=1.0), seen, timeout=0.2,
             replies={"pause_my_mission": {"ok": True, "missions_paused": ["m1"], "penalty": 0}})
    said = run(b.turn("tkassret el karrousa", None))
    names = [n for n, _ in seen]
    assert {f["id"]: f for f in facts()}["cart_broken"]["darija"] in said
    assert "pause_my_mission" in names and "request_human_callback" in names


# ---------------------------------------------------------------- fast path: fixed lines after tools
def test_accept_then_protection_reminder_and_delivery_instructions():
    fake = FakeClient([[tool("accept_mission", {"mission_id": "m1"}, "a")], [text("مبروك.")]])
    lines = []
    b = make(fake, replies={"accept_mission": {"ok": True, "accepted_total_tnd": 17.021}})
    said = run(b.turn("ey nekhouha", None, lambda i, t: lines.append(i)))
    assert lines == ["protection_reminder", "delivery_instructions"]
    assert said.endswith(line_text("delivery_instructions")) and b.routes[0]["route"] == "scripted"
    assert line_text("delivery_instructions") in b.messages[-1]["content"][-1]["text"]


def test_decline_then_one_question_another_or_rest():
    fake = FakeClient([[tool("decline_mission", {"mission_id": "m1"}, "d")], [text("باهي.")]])
    lines = []
    b = make(fake, replies={"decline_mission": {"ok": True, "penalty": 0}})
    run(b.turn("le, ma nhebch", None, lambda i, t: lines.append(i)))
    assert lines == ["after_decline"]
    fake2 = FakeClient([[tool("accept_mission", {"mission_id": "m1"}, "a")], [text("...")]])
    lines2 = []
    run(make(fake2, replies={"accept_mission": {"ok": False, "error": "cannot_accept_paused"}}).turn(
        "ey", None, lambda i, t: lines2.append(i)))
    assert lines2 == []  # failed accept: no reminder


# ---------------------------------------------------------------- memory + confirmation call
SUMMARY = {"mission_id": "m1", "status": "delivered_verified",
           "lines": [{"material": "pet", "quantity": 8.4, "unit": "kg", "unit_price": 0.8, "subtotal": 6.72,
                      "unit_price_words": {"dinars": 0, "millimes": 800}, "subtotal_words": {"dinars": 6, "millimes": 720}},
                     {"material": "can", "quantity": 120, "unit": "item", "unit_price": 0.03, "subtotal": 3.6,
                      "unit_price_words": {"dinars": 0, "millimes": 30}, "subtotal_words": {"dinars": 3, "millimes": 600}}],
           "extras": [{"key": "medina_stairs", "amount": 1.5, "amount_words": {"dinars": 1, "millimes": 500}}],
           "total": 11.82, "total_words": {"dinars": 11, "millimes": 820}, "worker_share": 9.456,
           "worker_share_words": {"dinars": 9, "millimes": 456}, "paid": True, "paid_amount": 9.456,
           "paid_words": {"dinars": 9, "millimes": 456}, "method": "cash", "protection_saved": 0.591,
           "protection_saved_words": {"dinars": 0, "millimes": 591}, "month_total_earned": 51.0,
           "month_total_earned_words": {"dinars": 51, "millimes": 0}}


def test_confirmation_sentences_use_backend_numbers_only():
    s = confirmation_sentences(SUMMARY)
    joined = " ".join(s)
    assert "ثمنية كيلو وربعمية غرام" in joined and "ستة دينار وسبعمية وعشرين مليم" in joined
    assert "مية وعشرين حبة" in joined and "حداش دينار وثمنمية وعشرين مليم" in joined
    assert "تسعة دينار وربعمية وستة وخمسين مليم كاش" in joined and "خمسمية وواحد وتسعين مليم" in joined
    assert "واحد وخمسين دينار" in joined
    due = confirmation_sentences({**SUMMARY, "paid": False})
    assert any("لازمو يخلصك تسعة دينار" in x and "قلّي" in x for x in due)


def test_confirmation_call_opening_and_memory_loaded():
    fake = FakeClient([[text("الحمد لله.")]])
    seen, said = [], []
    b = make(fake, seen, replies={"get_delivery_summary": SUMMARY, "get_earnings": {"paid_this_month": 51.0}},
             reason="delivery_confirmed", mission_id="m1")
    run(b.opening(on_text=said.append))
    assert said[0] == line_text("greeting") and said[-1] == "كيفاش حالك اليوم؟"
    assert ("get_delivery_summary", {"mission_id": "m1"}) in seen
    system = b.system[1]["text"]
    assert "قبل ميسيون" in system and "YOU ALREADY SAID" in system and "delivery_summary" in system
    run(b.turn("labes el 7amdoulillah", None))
    assert fake.requests[0]["system"][1]["text"] == system


def test_close_saves_summary_when_end_call_missing():
    fake = FakeClient([[text("باهي.")]])
    seen = []
    b = make(fake, seen)
    run(b.turn("labes", None))
    run(b.close())
    end = [body for n, body in seen if n == "end_call"]
    assert end and end[0]["summary"] == "fake summary" and end[0]["summary_darija"] == "ملخص"
    run(b.close())
    assert len([n for n, _ in seen if n == "end_call"]) == 1


# ---------------------------------------------------------------- numbers + pronunciation
def test_darija_numbers_roundtrip():
    for n in [1, 2, 11, 12, 14, 17, 21, 22, 99, 125, 190, 500, 999, 2021]:
        assert dn.extract_numbers(dn.to_words(n)) == [n], n
    assert dn.money_words(17.021) == "سبعطاش دينار وواحد وعشرين مليم"
    assert dn.money_words(18.5) == "ثمنطاش دينار ونص" and dn.money_words(0.75) == "سبعمية وخمسين مليم"
    assert dn.extract_numbers("إحدى عشر") == [11] and dn.has_msa_numbers("اثنا عشر")


def test_pronunciation_applied_only_for_tts(tmp_path, monkeypatch):
    import voice_lines as vl
    t = "فما ميسيون في باب سويقة، باب بنات."
    spoken = pronunciation.speakable(t, "ar-TN-HediNeural")
    assert "مِيسْيُونْ" in spoken and "بابْ سْوِيقَة" in spoken and "ميسيون" not in spoken
    assert pronunciation.speakable(t, "ar-TN-HediNeural", raw=True) == t
    assert pronunciation.speakable("Vous avez une mission.", "fr-FR-HenriNeural") == "Vous avez une mission."
    assert pronunciation.apply("باباب سويقة") == "باباب سويقة"  # whole words only
    # cache key includes the dictionary hash: a dictionary change -> another file
    p1 = vl.cache_path(t, "ar-TN-HediNeural")
    alt = tmp_path / "p.yaml"
    alt.write_text("entries:\n  - {word: \"ميسيون\", say: \"ميسيونْ\"}\n", encoding="utf-8")
    monkeypatch.setattr(pronunciation, "PATH", alt)
    assert vl.cache_path(t, "ar-TN-HediNeural") != p1
    assert vl.cache_path(t, "ar-TN-HediNeural", raw=True) != vl.cache_path(t, "ar-TN-HediNeural")


def test_tts_receives_respelled_text(tmp_path, monkeypatch):
    import voice_lines as vl
    monkeypatch.setattr(vl, "CACHE_DIR", tmp_path)
    got = []

    async def synth(text, voice, rate):
        got.append(text)
        return b"\x00\x00" * 100
    run(vl.tts_audio("الميسيون في باب سويقة", "ar-TN-HediNeural", synth=synth))
    assert got == [pronunciation.apply("الميسيون في باب سويقة")] and got[0] != "الميسيون في باب سويقة"


def test_fixed_lines_new_ids_and_severe_wording():
    from voice_lines import load_lines
    lines = load_lines()
    for i in ("thinking_short", "thinking_health", "not_sure_callback", "protection_reminder",
              "delivery_instructions", "after_decline"):
        assert lines[i]["review"] == "TO REVIEW BY NATIVE SPEAKER"
    assert line_text("thinking_short") == "لحظة، خليني نثبت."
    assert line_text("thinking_health") == "فهمتك، خليني نشوف أحسن حاجة ليك."
    sev = line_text("unwell_severe_190")
    assert sev.startswith("اطلب مية وتسعين") and "ما تمشيش" in sev and "الطريق" not in sev


def test_scenarios_file_and_router_agree():
    import yaml
    sc = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "scenarios.yaml").read_text(encoding="utf-8"))
    assert len(sc) >= 22 and len({s["id"] for s in sc}) == len(sc)
    for s in sc:
        assert s["expected"] and s["expect_route"] in ("scripted", "deliberate")
        r = classify_rules(s["say"])
        if r is not None:  # when the rules decide, they must match the expectation
            assert r.route == s["expect_route"], (s["id"], r)


# ---------------------------------------------------------------- decision #62: wellbeing once, answer the request
NEARBY = {"origin_area": "bab-souika", "heat_level": "normal", "mode": "walking", "max_km": 2.5, "reason": None,
          "suggestions": [{"mission_id": "m-hal", "area": "halfaouine", "area_label": "Halfaouine", "distance_km": 0.3,
                           "minutes": 5, "homes": 4, "window": "07:30-09:00", "total_tnd": 6.2,
                           "total": {"dinars": 6, "millimes": 200}},
                          {"mission_id": "m-bnet", "area": "bab-bnet", "area_label": "Bab Bnet", "distance_km": 0.7,
                           "minutes": 9, "homes": 5, "window": "07:30-09:00", "total_tnd": 7.1,
                           "total": {"dinars": 7, "millimes": 100}}]}
HAL = "ما فماش ميسيون في باب سويقة توا، أما فما وحدة في الحلفاوين، قريبة برشة، خمسة دقايق على ساقيك. تحب نعطيهالك؟"


def test_no_mission_here_after_greeting_answers_not_labes_again():
    """no_mission_here: the greeting already asked 'labes?'; the model asks it again -> dropped, re-prompt, answer."""
    from brain import ANSWER_NOW_NOTE
    fake = FakeClient([[text("صباح الخير يا عم صالح، لاباس عليك اليوم؟")],
                       [tool("find_missions_nearby", {"worker_id": "w-am-salah"}, "n1")], [text(HAL)]])
    seen, out = [], []
    b = make(fake, seen, replies={"find_missions_nearby": NEARBY})
    b.note_opening(line_text("greeting"))
    assert b.wellbeing_asked and "ALREADY ASKED" in b.system[1]["text"]
    said = run(b.turn("ma fama 7atta khedma fi bab souika?", out.append))
    assert said == HAL and "لاباس" not in "".join(out) and "find_missions_nearby" in [n for n, _ in seen]
    assert any(m["role"] == "user" and m["content"] == ANSWER_NOW_NOTE for m in b.messages)
    assert [e["type"] for e in b.events] == ["wellbeing_dropped", "answer_now_reprompt"]


def test_work_nearby_first_turn_wellbeing_and_answer_together():
    """work_nearby at call start: one short 'labes?' WITH the answer in the same turn is fine (asked once)."""
    reply = "مرحبا بيك يا عم صالح، لاباس عليك؟ " + HAL
    fake = FakeClient([[tool("find_missions_nearby", {"worker_id": "w-am-salah"}, "n1")], [text(reply)],
                       [text("لاباس عليك؟ باهي.")]])
    b = make(fake, replies={"find_missions_nearby": NEARBY})
    assert "not asked yet" in b.system[1]["text"]
    said = run(b.turn("win fama khedma 9rib?", None))
    assert "لاباس عليك؟" in said and "الحلفاوين" in said and b.wellbeing_asked
    assert "ALREADY ASKED" in fake.requests[-1]["system"][1]["text"] or "ALREADY ASKED" in b.system[1]["text"]
    said2 = run(b.turn("ey", None))  # a second 'labes?' later in the call is dropped
    assert "لاباس" not in said2 and said2 == "باهي."


def test_nearby_decline_second_offers_next_not_health_questions():
    """nearby_decline_second: 'no, not this one' -> second suggestion, not 'do you feel tired?'."""
    second = "باهي، فما وحدة أخرى في باب بنات، تسعة دقايق على ساقيك. تحبها؟"
    fake = FakeClient([[tool("find_missions_nearby", {"worker_id": "w-am-salah"}, "n1")], [text(HAL)],
                       [text("قلّي بصراحة، تحس روحك تعبان؟")], [text(second)]])
    b = make(fake, replies={"find_missions_nearby": NEARBY})
    b.note_opening(line_text("greeting"))
    run(b.turn("ma fama 7atta khedma fi bab souika?", None))
    said = run(b.turn("le, mouch hedhi", None))
    assert said == second and b.routes[-1]["route"] == "scripted"


def test_french_speaker_answers_request_in_french_same_turn():
    """french_speaker: answer in French AND address the request (mission + estimate rule) in the same turn."""
    reply = ("Bonjour Am Salah. Il y a une mission à Bab Souika, 14 maisons, de 7 h 30 à 9 h, 17,021 dinars : "
             "c'est une estimation qui peut seulement augmenter après la pesée. Vous la voulez ?")
    fake = FakeClient([[text("Bonjour Am Salah, comment allez-vous aujourd'hui ?")],
                       [tool("list_available_missions", {"worker_id": "w-am-salah"}, "m1")], [text(reply)]],
                      route="scripted")  # the real router model picked "scripted" for it (report 21-49)
    b = make(fake, language="fr")
    b.note_opening(line_text("greeting", "fr"))
    assert b.wellbeing_asked  # the French greeting asks "Comment ça va ?"
    said = run(b.turn("Bonjour, je cherche du travail aujourd'hui près de Bab Souika.", None))
    assert said == reply and "comment allez-vous" not in said.lower()


# ---------------------------------------------------------------- report 22-30: cut / empty fast turns, 2 questions
def test_fast_turn_cut_by_max_tokens_never_speaks_the_fragment():
    from types import SimpleNamespace as NS
    fake = FakeClient([[text("ما فماش ميسيون في باب سويقة توا. أما فما خ")]])
    orig = fake._stream

    def stream(**kw):  # same reply but stop_reason max_tokens
        s = orig(**kw)
        s.msg = NS(content=s.msg.content, stop_reason="max_tokens")
        return s
    fake.messages.stream = stream
    out = []
    b = make(fake)
    said = run(b.turn("win fama khedma 9rib?", out.append))
    assert "أما فما خ" not in said and "ما فماش ميسيون في باب سويقة توا." in said
    assert any(e["type"] == "truncated_fragment_dropped" for e in b.events)
    assert b.cfg.max_tokens >= 1000 or RafiqConfig().max_tokens >= 1000


def test_empty_fast_turn_goes_to_deliberate_path():
    reply = "أنا رفيق من ReMedina، نعاونك تلقى خدمة قريبة وتتخلص نفس النهار."
    fake = FakeClient([[], []], think=[answer(reply, [("daily", "kb:daily_payment")])], route="scripted")
    b = make(fake)
    said = run(b.turn("chkoun enti? chnowa hedha?", None))
    assert reply in said and b.routes[-1]["route"].startswith("deliberate")
    assert any(e["type"] == "empty_fast_turn" for e in b.events)


def test_after_decline_line_skipped_when_reply_already_asks():
    second = "باهي، فما وحدة أخرى في باب بنات. تحبها؟"
    fake = FakeClient([[tool("decline_mission", {"mission_id": "m-hal"}, "d")], [text(second)]])
    lines = []
    b = make(fake, replies={"decline_mission": {"ok": True, "penalty": 0}})
    said = run(b.turn("le, mouch hedhi", None, lambda i, t: lines.append(i)))
    assert said == second and lines == []
