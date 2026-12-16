"""Part D: accept / decline (fair re-offer), delivery verification at the partner, daily payment, micro-point
end-of-day payouts, weekly partner invoice, worker earnings, Rafiq delivery summary, outbound call fallback."""
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Mission, Payment, utcnow

API = "/api/v1"
W = "w-am-salah"
PHOTO = Path(__file__).resolve().parents[1] / "app" / "seed" / "sample_delivery.jpg"


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setattr(s, "deliveries_dir", str(tmp_path / "deliveries"))
    monkeypatch.setattr(s, "n8n_base_url", "")
    monkeypatch.setattr(s, "pipecat_calls_url", "")


def tool(client, name, **kw):
    return client.post(f"{API}/rafiq/tools/{name}", json=kw).json()


def morning(client):
    return client.post(f"{API}/admin/demo/step/morning").json()["mission"]


def accepted(client):
    m = morning(client)
    assert client.post(f"{API}/missions/{m['mission_id']}/accept", json={"worker_id": W}).status_code == 200
    return m


def deliver(client, mid, weights, photo=True, worker_qr="CARD-0001", partner="partner-recycler-todo"):
    files = {"photo": ("d.jpg", PHOTO.read_bytes(), "image/jpeg")} if photo else None
    data = {"partner_id": partner, "weights": json.dumps(weights)}
    if worker_qr:
        data["worker_qr"] = worker_qr
    return client.post(f"{API}/missions/{mid}/delivery", data=data, files=files)


# ---------- accept / decline ----------

def test_accept_emits_mission_assigned_and_shows_in_admin_list(client):
    m = morning(client)
    with client.websocket_connect("/ws/neighbourhood/bab-souika") as ws:
        ws.receive_json()  # hello
        client.post(f"{API}/missions/{m['mission_id']}/accept", json={"worker_id": W})
        ev = ws.receive_json()
    assert ev == {"type": "mission_assigned", "mission_id": m["mission_id"], "worker_display": "Am Salah",
                  "area": "bab-souika"}
    rows = client.get(f"{API}/admin/missions", params={"status": "accepted"}).json()
    row = next(r for r in rows if r["mission_id"] == m["mission_id"])
    assert row["worker_display"] == "Am Salah" and row["window"] and row["total_tnd"] == m["total_tnd"]
    assert all(r["status"] == "accepted" for r in rows)


def test_rafiq_accept_also_emits_mission_assigned(client):
    m = morning(client)
    assert tool(client, "accept_mission", mission_id=m["mission_id"], worker_id=W)["ok"]
    evs = client.get(f"{API}/admin/ws-events").json()
    assert any(e["type"] == "mission_assigned" and e["mission_id"] == m["mission_id"] for e in evs)


def test_decline_reoffers_to_next_available_worker_never_the_decliner(client):
    client.post(f"{API}/workers/w-moussa/availability", json={"available_today": True, "area": "bab-souika"})
    m = morning(client)
    mid = m["mission_id"]
    r = tool(client, "decline_mission", mission_id=mid, worker_id=W)
    assert r == {"ok": True, "penalty": 0, "reoffered_to_other_worker": True}   # never the other worker's name
    got = client.get(f"{API}/missions/{mid}").json()
    assert got["status"] == "offered" and got["worker_id"] == "w-moussa"
    with SessionLocal() as s:
        a = s.query(AuditLog).filter(AuditLog.action == "mission_declined", AuditLog.entity_id == mid).one()
        assert a.actor == W and a.payload["penalty"] == 0
    # Moussa declines too: Am Salah declined it today -> nobody else -> back to the open pool
    r2 = client.post(f"{API}/missions/{mid}/decline", json={"worker_id": "w-moussa"}).json()
    assert r2 == {"ok": True, "penalty": 0, "mission_id": mid}
    got = client.get(f"{API}/missions/{mid}").json()
    assert got["status"] == "offered" and got["worker_id"] is None
    assert client.get(f"{API}/workers/{W}").json()["level"] == 1   # no penalty


def test_decline_without_other_available_worker_goes_to_pool(client):
    m = morning(client)   # Moussa is not available today in the seed
    assert tool(client, "decline_mission", mission_id=m["mission_id"], worker_id=W)["reoffered_to_other_worker"] is False
    assert client.get(f"{API}/missions/{m['mission_id']}").json()["worker_id"] is None


# ---------- delivery verification ----------

def test_delivery_verified_then_cash_payout(client):
    m = accepted(client)
    mid = m["mission_id"]
    r = deliver(client, mid, m["est_kg"])
    assert r.status_code == 200, r.text
    out = r.json()
    v = out["verification"]
    assert v["status"] == "delivered_verified" and v["coherent"] and v["reasons"] == []
    assert v["vision_status"] == "unavailable" and v["photo_counts"] is None and v["photo_stored"]
    assert v["worker_qr"] == "card"
    assert out["mission"]["status"] == "delivered_verified"
    assert out["mission"]["verification"]["status"] == "delivered_verified"
    q = out["quote"]
    assert q["kind"] == "final" and q["total"] >= m["total_tnd"]                  # price promise
    assert out["payment"]["status"] == "due" and out["payment"]["paid_by"] is None
    assert out["amount_to_pay"] == q["worker_share"] == out["payment"]["amount"]
    assert list(Path(get_settings().deliveries_dir).glob(f"{mid}_*.jpg"))
    # funds credited at verification, worker share only due
    e = client.get(f"{API}/workers/{W}/earnings").json()
    assert e["due_unpaid"] == q["worker_share"] and e["paid_today"] == 0
    # payout: wrong amount -> 409 with the expected amount
    bad = client.post(f"{API}/missions/{mid}/payout", json={"method": "cash", "paid_by": "partner", "amount": 1.0})
    assert bad.status_code == 409 and bad.json()["detail"]["error"] == "amount_mismatch"
    assert bad.json()["detail"]["expected"] == q["worker_share"]
    ok = client.post(f"{API}/missions/{mid}/payout", json={"method": "cash", "paid_by": "partner",
                                                          "amount": out["amount_to_pay"],
                                                          "payer_id": "partner-recycler-todo"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["amount"] == q["worker_share"] and ok.json()["paid_by"] == "partner"
    again = client.post(f"{API}/missions/{mid}/payout", json={"method": "cash", "paid_by": "partner",
                                                             "amount": out["amount_to_pay"]})
    assert again.status_code == 409 and again.json()["detail"]["error"] == "already_paid"
    e = client.get(f"{API}/workers/{W}/earnings").json()
    assert e["paid_today"] == q["worker_share"] and e["due_unpaid"] == 0 and e["missions_today"] == 1
    assert e["paid_today_words"]["dinars"] == int(q["worker_share"])
    events = [x["event"] for x in client.get(f"{API}/admin/n8n-events").json()]
    assert "payout_recorded" in events and "delivery_verified" in events
    actions = {a["action"] for a in client.get(f"{API}/admin/audit").json()}
    assert {"delivery_verified", "payout_recorded", "payment_created", "fund_entries"} <= actions
    # done everywhere: history, collab supply / traceability
    assert any(h["mission_id"] == mid for h in client.get(f"{API}/workers/{W}/history").json()["missions"])
    assert any(t["mission_id"] == mid
               for t in client.get(f"{API}/collab/partner-recycler-todo/traceability").json()["rows"])


def test_needs_review_never_punishes_the_worker(client):
    m = accepted(client)
    mid = m["mission_id"]
    out = deliver(client, mid, {k: round(v * 0.3, 3) for k, v in m["est_kg"].items()}).json()
    assert out["verification"]["status"] == "needs_review" and "kg_below_estimate" in out["verification"]["reasons"]
    assert out["quote"]["total"] == m["total_tnd"]                     # accepted estimate still guaranteed
    assert out["payment"]["status"] == "due" and out["amount_to_pay"] == out["quote"]["worker_share"]
    rows = client.get(f"{API}/admin/deliveries", params={"status": "needs_review"}).json()
    assert [r["mission_id"] for r in rows] == [mid] and rows[0]["payment"]["due"] == out["amount_to_pay"]
    c = client.post(f"{API}/missions/{mid}/contest", json={"reason_text": "scale wrong"})
    assert c.status_code == 200                                        # can contest as before
    ok = client.post(f"{API}/missions/{mid}/payout", json={"method": "wallet", "paid_by": "partner",
                                                          "amount": out["amount_to_pay"]})
    assert ok.status_code == 200                                       # still paid in full


def test_worker_qr_must_match(client):
    from app.security import issue_token

    m = accepted(client)
    mid = m["mission_id"]
    r = deliver(client, mid, m["est_kg"], worker_qr="CARD-0004")      # Moussa's card
    assert r.status_code == 409 and r.json()["detail"]["error"] == "worker_qr_mismatch"
    other = issue_token("worker", "w-moussa", 60, get_settings().qr_secret)["token"]
    assert deliver(client, mid, m["est_kg"], worker_qr=other).status_code == 409
    assert client.get(f"{API}/missions/{mid}").json()["status"] == "accepted"   # nothing recorded
    tok = issue_token("mission", mid, 60, get_settings().qr_secret)["token"]
    r = deliver(client, mid, m["est_kg"], worker_qr=tok, photo=False)
    assert r.status_code == 200 and r.json()["verification"]["worker_qr"] == "mission_token"
    assert r.json()["verification"]["photo_stored"] is False


def test_delivery_rejects_bad_input_and_wrong_status(client):
    m = morning(client)   # still offered
    assert deliver(client, m["mission_id"], m["est_kg"]).json()["detail"]["error"] == "cannot_deliver_offered"
    client.post(f"{API}/missions/{m['mission_id']}/accept", json={"worker_id": W})
    assert deliver(client, m["mission_id"], {"pet": 80}).status_code == 422
    assert deliver(client, m["mission_id"], {"gold": 1}).status_code == 422
    assert deliver(client, m["mission_id"], m["est_kg"], partner="nope").status_code == 404
    r = client.post(f"{API}/missions/{m['mission_id']}/delivery", data={"partner_id": "partner-recycler-todo",
                                                                         "weights": "not json"})
    assert r.status_code == 422


# ---------- vision ----------

def test_count_items_vision_unavailable_returns_none():
    from PIL import Image

    from app.routers import vision

    vision._cache.clear()
    assert vision.count_items(Image.open(PHOTO)) is None


def test_count_items_with_model_and_photo_mismatch(client, monkeypatch):
    """Decision #67: a photo showing FEWER items than the scale is normal (not everything is visible); a photo showing
    MORE than the scale says (here 400 bottles = 12 kg vs ~7 kg weighed) flags review - never a penalty."""
    from PIL import Image

    from app.routers import vision

    preds = [{"label": "pet", "confidence": 0.9}] * 3 + [{"label": "can", "confidence": 0.8}] * 2 +         [{"label": "banana", "confidence": 0.7}]
    monkeypatch.setattr(vision, "_load_model", lambda: {"kind": "predict_py", "predict": lambda img: preds})
    assert vision.count_items(Image.open(PHOTO)) == {"pet": 3, "can": 2}
    m = accepted(client)
    out = deliver(client, m["mission_id"], m["est_kg"]).json()
    v = out["verification"]
    assert v["vision_status"] == "ok" and v["photo_counts"] == {"pet": 3, "can": 2}
    assert v["status"] == "delivered_verified" and v["reasons"] == []   # 3 bottles on the photo, 7 kg weighed: fine

    many = [{"label": "pet", "confidence": 0.9}] * 400
    monkeypatch.setattr(vision, "_load_model", lambda: {"kind": "predict_py", "predict": lambda img: many})
    client.post(f"{API}/admin/demo/reset")
    m = accepted(client)
    v = deliver(client, m["mission_id"], m["est_kg"]).json()["verification"]
    assert v["status"] == "needs_review" and "photo_mismatch_pet" in v["reasons"]   # photo shows MORE than the scale


def test_coherence_rule_with_photo_counts(cfg):
    from app.services.delivery import coherence

    ok, reasons, _ = coherence({"pet": 3.0}, {"pet": 3.0}, {"pet": 100}, cfg)       # 100 x 0.03 = 3 kg
    assert ok and reasons == []
    ok, reasons, _ = coherence({"pet": 3.0}, {"pet": 3.0}, {"pet": 10}, cfg)        # fewer on the photo: fine
    assert ok
    ok, reasons, _ = coherence({"pet": 3.0}, {"pet": 3.0}, {"pet": 300}, cfg)       # 9 kg on the photo > 3 + 1.5
    assert not ok and reasons == ["photo_mismatch_pet"]
    ok, reasons, _ = coherence({"cardboard": 3.0}, {"cardboard": 3.0}, {"cardboard": 300}, cfg)  # low-confidence class
    assert ok
    ok, reasons, _ = coherence({"pet": 3.0}, {"pet": 7.0}, None, cfg)             # ratio 2.33 > 2.0
    assert not ok and reasons == ["kg_above_estimate"]


# ---------- legacy /complete ----------

def test_legacy_complete_makes_the_share_due(client):
    m = accepted(client)
    mid = m["mission_id"]
    for mat, kg in m["est_kg"].items():
        client.post(f"{API}/missions/{mid}/weigh", json={"material": mat, "kg": kg, "weighed_by": "partner"})
    out = client.post(f"{API}/missions/{mid}/complete").json()
    assert out["payment"]["status"] == "due" and out["mission"]["status"] == "completed"
    ok = client.post(f"{API}/missions/{mid}/payout", json={"method": "cash", "paid_by": "partner",
                                                          "amount": out["payment"]["amount"]})
    assert ok.status_code == 200


# ---------- micro-point, invoice, overdue ----------

def test_micropoint_daily_payouts(client):
    d = client.get(f"{API}/micropoints/mp-bab-souika/daily-payouts").json()
    assert d["operator_worker_id"] == "w-hanen"
    row = next(r for r in d["workers"] if r["worker_id"] == "w-moussa")
    with SessionLocal() as s:
        due = s.query(Payment).filter(Payment.mission_id == "mis-mp-today-01").one().amount
    assert row["due"] == due and row["paid"] == 0 and d["totals"]["due"] == due
    r = client.post(f"{API}/micropoints/mp-bab-souika/payout", json={"worker_id": "w-moussa"}).json()
    assert r["total_paid"] == due and r["paid_missions"] == [{"mission_id": "mis-mp-today-01", "amount": due}]
    with SessionLocal() as s:
        p = s.query(Payment).filter(Payment.mission_id == "mis-mp-today-01").one()
        assert p.status == "paid" and p.paid_by == "micropoint" and p.payer_id == "w-hanen"
    again = client.post(f"{API}/micropoints/mp-bab-souika/payout", json={"worker_id": "w-moussa"})
    assert again.status_code == 409 and again.json()["detail"]["error"] == "nothing_due"
    d = client.get(f"{API}/micropoints/mp-bab-souika/daily-payouts").json()
    assert d["totals"]["due"] == 0 and d["totals"]["paid"] == due
    assert client.get(f"{API}/micropoints/partner-recycler-todo/daily-payouts").status_code == 404
    e = client.get(f"{API}/workers/w-moussa/earnings").json()
    assert e["paid_today"] == due


def test_weekly_invoice_sums_the_stored_quotes(client):
    m = accepted(client)
    out = deliver(client, m["mission_id"], m["est_kg"]).json()
    inv = client.get(f"{API}/collab/partner-recycler-todo/invoice").json()
    line = next(ln for ln in inv["lines"] if ln["mission_id"] == m["mission_id"])
    q = out["quote"]
    assert (line["protection"], line["equipment"], line["platform"]) == (q["social"], q["equipment"], q["platform"])
    D = lambda x: Decimal(str(x))  # noqa: E731
    for k in ("protection", "equipment", "platform", "worker_share", "total"):
        assert D(inv["totals"][k]) == sum((D(ln[k]) for ln in inv["lines"]), Decimal("0"))
    t = inv["totals"]
    assert D(t["invoiced"]) == D(t["protection"]) + D(t["equipment"]) + D(t["platform"])
    assert client.get(f"{API}/collab/partner-recycler-todo/invoice", params={"week": "bad"}).status_code == 422
    old = client.get(f"{API}/collab/partner-recycler-todo/invoice", params={"week": "2020-W01"}).json()
    assert old["lines"] == [] and old["totals"]["invoiced"] == 0


def test_overdue_payouts(client):
    assert client.get(f"{API}/admin/payouts/overdue").json() == []
    with SessionLocal() as s:
        s.get(Mission, "mis-mp-today-01").completed_at = utcnow() - timedelta(hours=30)
        s.commit()
    rows = client.get(f"{API}/admin/payouts/overdue").json()
    assert [r["mission_id"] for r in rows] == ["mis-mp-today-01"] and rows[0]["due"] > 0


# ---------- Rafiq: summary + earnings ----------

def test_delivery_summary_lines_sum_to_total(client, cfg):
    morning(client)
    d = client.post(f"{API}/admin/demo/step/deliver").json()
    assert d["status"] == "delivered_verified" and d["payout"]["ok"]
    s = tool(client, "get_delivery_summary", mission_id=d["mission_id"])
    D = lambda x: Decimal(str(x))  # noqa: E731
    total = sum((D(ln["subtotal"]) for ln in s["lines"]), Decimal("0")) + \
        sum((D(x["amount"]) for x in s["extras"]), Decimal("0"))
    assert total == D(s["total"])
    units = {ln["material"]: ln for ln in s["lines"]}
    pet, card = units["pet"], units["cardboard"]
    assert pet["unit"] == "item" and pet["quantity"] == round(pet["kg"] / 0.03)
    assert pet["unit_price"] == 0.024 and pet["unit_price_words"] == {"dinars": 0, "millimes": 24}
    assert card["unit"] == "kg" and card["quantity"] == card["kg"] and card["unit_price"] == 0.25
    q = d["quote"]
    base = {ln["detail"]["material"]: ln["amount"] for ln in q["lines"] if ln["explanation_key"] == "base_material"}
    assert {k: v["subtotal"] for k, v in units.items()} == base
    assert s["paid"] is True and s["paid_amount"] == s["worker_share"] and s["method"] == "cash"
    assert s["paid_by"] == "partner" and s["verification_status"] == "delivered_verified"
    assert s["protection_saved"] == q["social"] and s["total_words"]["dinars"] == int(s["total"])
    assert s["month_total_earned"] >= s["worker_share"]
    e = tool(client, "get_earnings", worker_id=W)
    assert e["paid_today"] == s["worker_share"] and e["earned_this_month"] == s["month_total_earned"]
    assert "get_delivery_summary" in client.get(f"{API}/rafiq/tools").json()["tools"]


def test_worker_earnings_service(client, cfg):
    from app.services.earnings import worker_earnings

    with SessionLocal() as s:
        e = worker_earnings(s, W, cfg)
    assert e["due_unpaid"] == 0 and e["paid_today"] == 0 and e["missions_today"] == 0
    assert e["protection_saved_total"] > 0 and e["payout_mode"] == "daily"
    assert set(e) >= {"paid_today", "paid_this_month", "due_unpaid", "protection_saved_this_month",
                      "equipment_saved_this_month", "missions_today", "paid_today_words", "due_unpaid_words"}


# ---------- outbound confirmation call ----------

def test_confirmation_call_falls_back_to_pipecat_when_n8n_is_down(client, monkeypatch):
    from app.services import calls, n8n_client

    s = get_settings()
    monkeypatch.setattr(s, "n8n_base_url", "http://n8n.invalid")
    monkeypatch.setattr(s, "pipecat_calls_url", "http://pipecat.invalid/calls")
    monkeypatch.setattr(s, "n8n_shared_secret", "k3y")

    def n8n_down(*a, **k):
        raise ConnectionError("n8n down")
    sent = []
    monkeypatch.setattr(n8n_client.httpx, "post", n8n_down)
    monkeypatch.setattr(calls, "_http_post", lambda url, json, headers, timeout: sent.append(
        (url, json, headers, timeout)) or 200)
    morning(client)
    client.post(f"{API}/admin/demo/step/deliver")
    r = client.post(f"{API}/admin/demo/step/confirmation_call").json()
    call = r["call"]
    assert call["via"] == "pipecat_direct" and call["status"] == "http 200" and call["ok"]
    assert call["n8n_status"].startswith("error")
    url, body, headers, timeout = sent[-1]
    assert url == "http://pipecat.invalid/calls" and headers == {"X-ReLoop-Key": "k3y"} and timeout <= 2.0
    assert body == {"worker_id": W, "reason": "delivery_confirmed", "mission_id": r["mission_id"]}
    assert client.get(f"{API}/admin/outbound-calls").json()[0]["mission_id"] == r["mission_id"]
    assert r["summary"]["mission_id"] == r["mission_id"]


def test_confirmation_call_never_raises_and_prefers_n8n(monkeypatch):
    from app.services import calls, n8n_client

    s = get_settings()
    monkeypatch.setattr(s, "pipecat_calls_url", "http://pipecat.invalid/calls")

    def boom(*a, **k):
        raise TimeoutError("pipecat down")
    monkeypatch.setattr(calls, "_http_post", boom)
    a = calls.delivery_confirmation("mis-x", W, 10.0, "delivered_verified")       # n8n empty + pipecat down
    assert a["via"] == "pipecat_direct" and a["status"].startswith("error") and a["ok"] is False

    class R:
        status_code = 200
    monkeypatch.setattr(s, "n8n_base_url", "http://n8n.invalid")
    monkeypatch.setattr(n8n_client.httpx, "post", lambda *a, **k: R())
    monkeypatch.setattr(calls, "_http_post", lambda *a, **k: pytest.fail("no direct call when n8n answered 2xx"))
    a = calls.delivery_confirmation("mis-x", W, 10.0, "delivered_verified")
    assert a["via"] == "n8n" and a["ok"]


def test_delivery_endpoint_queues_the_call_after_commit(client):
    m = accepted(client)
    deliver(client, m["mission_id"], m["est_kg"])
    rows = client.get(f"{API}/admin/outbound-calls").json()
    assert rows and rows[0]["mission_id"] == m["mission_id"] and rows[0]["reason"] == "delivery_confirmed"
    assert rows[0]["status"].startswith("noop")   # n8n + Pipecat not configured in tests: degraded, never failing
