"""Collaborator platform (decision #67): AI parser (15 texts FR/EN/AR/Darija), worker-type rule, recommendation
ranking, 80/20 deposit + hold / release / dispute, end of mission with photos, Rafiq payment check yes / no."""
import json
from datetime import date
from pathlib import Path

import pytest

from app.config import get_settings
from app.services.collab_ai import parse_mission_text, worker_type_for
from app.services.collab_reco import recommend

API = "/api/v1"
PLAST = "collab-plastique-ben-arous"
WOOD = "collab-bois-manouba"
PHOTO = Path(__file__).resolve().parents[1] / "app" / "seed" / "sample_delivery.jpg"
TODAY = date(2026, 12, 16)  # a Wednesday


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setattr(s, "deliveries_dir", str(tmp_path / "deliveries"))
    monkeypatch.setattr(s, "n8n_base_url", "")
    monkeypatch.setattr(s, "pipecat_calls_url", "")


# ---------------------------------------------------------------- parser: 15 texts
CASES = [
    # text, material, quantity, unit, kg, deadline, kind
    ("J'ai besoin de 500 kg de bouteilles PET avant vendredi", "pet", 500, "kg", 500, "2026-12-18", "need"),
    ("300 kg de déchets de bois à enlever demain", "wood", 300, "kg", 300, "2026-12-17", "waste"),
    ("I need 2 tonnes of aluminium cans by next week", "can", 2000, "kg", 2000, "2026-12-23", "need"),
    ("We have 40 kg of cardboard boxes to sell", "cardboard", 40, "kg", 40, None, "waste"),
    ("Je cherche 1 200 bouteilles en plastique dans 3 jours", "pet", 1200, "item", 36, "2026-12-19", "need"),
    ("نحتاج 500 كغ قوارير بلاستيك قبل الجمعة", "pet", 500, "kg", 500, "2026-12-18", "need"),
    ("عندي ٣٠٠ كيلو خشب غدوة", "wood", 300, "kg", 300, "2026-12-17", "waste"),
    ("عندنا خمسين كيلو كرتون", "cardboard", 50, "kg", 50, None, "waste"),
    ("n7eb nechri 200 kilo plastik ghodwa", "pet", 200, "kg", 200, "2026-12-17", "need"),
    ("3andi 4 kilo kanet", "can", 4, "kg", 4, None, "waste"),
    ("Déclarer 2,5 kg de chutes de bois", "wood", 2.5, "kg", 2.5, None, "waste"),
    ("looking for three hundred kg of glass bottles before 20/12", "glass", 300, "kg", 300, "2026-12-20", "need"),
    ("Nous avons une tonne de palettes à donner", "wood", 1000, "kg", 1000, None, "waste"),
    ("نحب نشري 1000 قرعة بلاستيك", "pet", 1000, "item", 30, None, "need"),
    ("need 60 kg organic food waste for compost on friday", "organic", 60, "kg", 60, "2026-12-18", "need"),
]


@pytest.mark.parametrize("text,material,qty,unit,kg,deadline,kind", CASES)
def test_parser_reads_material_quantity_unit_deadline(cfg, text, material, qty, unit, kg, deadline, kind):
    r = parse_mission_text(text, TODAY, cfg)
    assert r["ok"] and r["missing"] == []
    assert (r["material"], r["quantity"], r["unit"], r["kg"]) == (material, qty, unit, kg)
    assert r["deadline"] == deadline and r["kind_guess"] == kind
    assert r["matched"]["material"]  # the card can show WHAT it understood


def test_parser_says_what_is_missing(cfg):
    r = parse_mission_text("bonjour, je voudrais de l'aide", TODAY, cfg)
    assert not r["ok"] and set(r["missing"]) == {"material", "quantity"} and r["confidence"] < 0.5
    r = parse_mission_text("500 kg s'il vous plaît", TODAY, cfg)
    assert r["missing"] == ["material"] and r["kg"] == 500


def test_ai_parse_endpoint_estimates_with_the_pricing_engine(client):
    r = client.post(f"{API}/collab/ai/parse", json={"text": CASES[0][0], "kind": "need", "collab_id": PLAST}).json()
    est = r["estimate"]
    assert r["material"] == "pet" and est["missions_count"] == 10 and est["worker_type"] == "collector"
    t = est["totals"]
    assert round((t["protection"] + t["equipment"] + t["platform"]) * 1000) == round(t["remedina_20"] * 1000)
    assert round((t["worker_share"] + t["remedina_20"]) * 1000) == round(t["total"] * 1000)  # 80% + 20% = 100%
    w = client.post(f"{API}/collab/ai/parse", json={"text": CASES[1][0], "kind": "waste", "collab_id": WOOD}).json()
    assert w["worker_type"] == "rider" and w["suggested_destination"]["role"] == "buyer"
    assert w["estimate"]["to_partner_id"] == w["suggested_destination"]["company_id"]


# ---------------------------------------------------------------- worker type rule
def test_worker_type_rule(cfg):
    assert worker_type_for("waste", 300, cfg) == "rider"
    assert worker_type_for("waste", 5.01, cfg) == "rider"
    assert worker_type_for("waste", 5, cfg) == "collector"       # 5 kg or less -> barbecha
    assert worker_type_for("waste", 2.5, cfg) == "collector"
    assert worker_type_for("need", 500, cfg) == "collector"      # collected from citizens' bags by barbechas
    assert worker_type_for("need", 500, cfg, has_source=True) == "rider"  # pickup at a seller company


def test_small_waste_goes_to_a_barbecha_big_waste_to_a_rider(client):
    dest = client.post(f"{API}/collab/{WOOD}/recommendations/demo-biochar-manouba/use").json()["partner_id"]
    small = client.post(f"{API}/collab/{WOOD}/orders", json={"kind": "waste", "material": "wood", "quantity": 4,
                                                             "unit": "kg", "to_partner_id": dest}).json()
    big = client.post(f"{API}/collab/{WOOD}/orders", json={"kind": "waste", "material": "wood", "quantity": 300,
                                                           "unit": "kg", "to_partner_id": dest}).json()
    assert small["worker_type"] == "collector" and small["plan"]["missions"][0]["mission_type"] == "collection"
    assert big["worker_type"] == "rider" and {m["mission_type"] for m in big["plan"]["missions"]} == {"delivery"}
    assert big["plan"]["missions_count"] == 6  # 300 kg split in missions of at most 50 kg
    paid = client.post(f"{API}/collab/orders/{big['order_id']}/pay").json()
    assert all(m["type"] == "delivery" and m["from_partner_id"] == WOOD and m["to_partner_id"] == dest
               for m in paid["missions"])
    assert paid["missions"][0]["worker_id"] == "w-karim"  # the only rider, fair order, one offer per worker
    assert all(m["worker_id"] is None for m in paid["missions"][1:])


def test_declared_waste_needs_a_destination(client):
    r = client.post(f"{API}/collab/{WOOD}/orders", json={"kind": "waste", "material": "wood", "quantity": 30})
    assert r.status_code == 422 and r.json()["detail"]["error"] == "destination_required"


# ---------------------------------------------------------------- recommendations
def test_recommendation_ranking_and_truthful_reasons(cfg):
    lat, lon = 36.8081, 10.0972  # Manouba
    res = recommend("wood", "waste", 300, lat, lon, cfg)
    # Oued Ellil pays the most (0.22 TND/kg) with enough capacity; BioChar is the closest (0.9 km)
    assert [r["company_id"] for r in res] == ["demo-palettes-oued-ellil", "demo-biochar-manouba", "demo-compost-soukra"]
    assert [r["rank"] for r in res] == [1, 2, 3] and res[0]["score"] >= res[1]["score"] >= res[2]["score"]
    reasons = {r["company_id"]: r["reason_key"] for r in res}
    assert reasons["demo-biochar-manouba"] == "reco_reason_distance"      # really the closest
    assert reasons["demo-palettes-oued-ellil"] == "reco_reason_price_buy"  # really the best price paid
    assert all(r["demo"] and r["role"] == "buyer" for r in res)
    sellers = recommend("pet", "need", 500, 36.7531, 10.2189, cfg)
    assert sellers and all(r["role"] == "seller" for r in sellers)
    assert recommend("unobtainium", "waste", 10, lat, lon, cfg) == []


def test_use_as_destination_creates_a_partner_never_auto_dispatched(client):
    r = client.post(f"{API}/collab/{WOOD}/recommendations/demo-biochar-manouba/use").json()
    assert r["type"] == "demo_company"
    assert client.post(f"{API}/collab/{WOOD}/recommendations/nope/use").status_code == 404


# ---------------------------------------------------------------- 80/20, hold, release, dispute
def _publish_need(client, kg=100):
    o = client.post(f"{API}/collab/{PLAST}/orders", json={"kind": "need", "material": "pet", "quantity": kg,
                                                          "unit": "kg", "text": f"{kg} kg PET"}).json()
    assert o["status"] == "awaiting_payment"
    return client.post(f"{API}/collab/orders/{o['order_id']}/pay", json={"card_last4": "4242"}).json()


def test_deposit_is_the_full_estimate_20_kept_80_held(client, cfg):
    paid = _publish_need(client, 100)
    assert paid["order"]["status"] == "published" and len(paid["missions"]) == 2
    pay = client.get(f"{API}/collab/{PLAST}/payments").json()
    assert pay["payment_note"] == "demo payment, no real money"
    t = pay["totals"]
    assert t["deposits_paid"] == paid["order"]["deposit_total"]
    assert round(t["held_now"] + t["remedina_20"], 3) == t["deposits_paid"]
    for row in pay["rows"]:
        assert round(row["held"] / row["deposit"], 2) == cfg["split"]["worker"]
        assert round(row["protection"] / row["deposit"], 2) == cfg["split"]["social_fund"]
        assert round(row["equipment"] / row["deposit"], 2) == cfg["split"]["equipment_fund"]
        assert round(row["platform"] / row["deposit"], 2) == cfg["split"]["platform"]
        assert row["status"] == "held"
    # the missions are normal missions: the worker side / Rafiq sees the one offered to Am Salah
    mine = client.post(f"{API}/rafiq/tools/list_available_missions", json={"worker_id": "w-am-salah"}).json()
    assert any(m["mission_id"] == paid["missions"][0]["mission_id"] for m in mine["missions"])
    assert client.post(f"{API}/collab/orders/{paid['order']['order_id']}/pay").status_code == 409  # paid once


def _deliver(client, mid, weights, photos=1, worker="w-am-salah"):
    assert client.post(f"{API}/missions/{mid}/accept", json={"worker_id": worker}).status_code == 200
    files = [("photos", (f"p{i}.jpg", PHOTO.read_bytes(), "image/jpeg")) for i in range(photos)]
    return client.post(f"{API}/collab/{PLAST}/missions/{mid}/end", data={"weights": json.dumps(weights)},
                       files=files or None)


def test_end_of_mission_ok_then_cash_then_yes_releases_the_hold(client):
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    assert client.get(f"{API}/collab/{PLAST}/arriving", params={"worker_qr": "CARD-0001"}).json() == []  # not accepted
    end = _deliver(client, mid, {"pet": 50}).json()
    assert end["verification"]["status"] == "delivered_verified" and end["cash_only"] is True
    assert end["vision"]["status"] == "model_missing"  # tests run without the model: decided by weight
    amount = end["amount_to_pay"]
    assert amount == end["quote"]["worker_share"] and end["escrow"]["status"] == "awaiting_cash"
    # the worker must not be asked before the collaborator declares the cash
    early = client.post(f"{API}/collab/missions/{mid}/payment-check", json={"received": True})
    assert early.status_code == 409
    cash = client.post(f"{API}/collab/{PLAST}/missions/{mid}/cash-paid").json()
    assert cash["payout"]["amount"] == amount and cash["escrow"]["status"] == "cash_declared"
    assert cash["call"]["reason"] == "payment_check"
    yes = client.post(f"{API}/collab/missions/{mid}/payment-check", json={"received": True, "via": "voice"}).json()
    assert yes["answer"] == "yes" and yes["escrow"]["status"] == "released"
    assert yes["released"] == yes["escrow"]["held"]
    again = client.post(f"{API}/collab/missions/{mid}/payment-check", json={"received": False})
    assert again.status_code == 409  # one answer only
    earn = client.get(f"{API}/workers/w-am-salah/earnings").json()
    assert earn["paid_today"] >= amount
    calls = client.get(f"{API}/admin/outbound-calls").json()
    assert any(c["reason"] == "payment_check" and c["mission_id"] == mid for c in calls)


def test_worker_says_not_paid_dispute_paid_from_the_hold(client):
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    amount = _deliver(client, mid, {"pet": 50}).json()["amount_to_pay"]
    client.post(f"{API}/collab/{PLAST}/missions/{mid}/cash-paid")
    no = client.post(f"{API}/rafiq/tools/confirm_cash_received",
                     json={"mission_id": mid, "worker_id": "w-am-salah", "received": False, "via": "keypad"}).json()
    assert no["ok"] and no["answer"] == "no" and no["penalty"] == 0
    assert no["cooperative_pays"] == amount and no["micropoint_name"]
    m = client.get(f"{API}/missions/{mid}").json()
    assert m["status"] == "payment_dispute"
    earn = client.get(f"{API}/workers/w-am-salah/earnings").json()
    assert earn["due_unpaid"] == amount  # owed again (claimed cash not counted), paid by the micro-point
    pay = client.get(f"{API}/collab/{PLAST}/payments").json()
    row = next(r for r in pay["rows"] if r["mission_id"] == mid)
    assert row["status"] == "disputed" and row["worker_answer"] == "no" and row["answer_via"] == "keypad"
    assert row["used_for_worker"] == min(row["held"], amount) and pay["totals"]["disputes"] == 1
    alerts = client.get(f"{API}/admin/alerts", params={"kind": "payment_dispute"}).json()
    assert alerts and alerts[0]["urgency"] == "urgent"
    # the micro-point then pays it through the existing payout endpoint (old endpoints still work)
    r = client.post(f"{API}/missions/{mid}/payout", json={"method": "cash", "paid_by": "micropoint",
                                                          "amount": amount, "payer_id": no["micropoint_name"]})
    assert r.status_code == 200 and client.get(f"{API}/workers/w-am-salah/earnings").json()["due_unpaid"] == 0


def test_end_of_mission_too_different_is_needs_review_never_a_penalty(client):
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    end = _deliver(client, mid, {"pet": 10}, photos=0).json()  # 10 kg instead of 50 kg
    assert end["verification"]["status"] == "needs_review" and "kg_below_estimate" in end["verification"]["reasons"]
    assert end["vision"]["status"] == "no_photo"
    assert end["amount_to_pay"] >= paid["missions"][0]["worker_share_tnd"]  # price promise: never below the estimate


def test_photo_counts_boxes_and_low_confidence_cardboard(client, monkeypatch):
    from app.routers import vision

    preds = [{"label": "pet", "confidence": 0.9, "box": [1, 2, 30, 40]}] * 4 + \
        [{"label": "cardboard", "confidence": 0.4, "box": [5, 5, 50, 50]}]
    monkeypatch.setattr(vision, "_load_model", lambda: {"kind": "predict_py", "predict": lambda img: preds})
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    end = _deliver(client, mid, {"pet": 50}, photos=2).json()
    v = end["vision"]
    assert v["status"] == "ok" and v["counts"] == {"pet": 8} and v["low_confidence_counts"] == {"cardboard": 2}
    assert len(v["photos"]) == 2 and v["photos"][0]["detections"][0]["box"] == [1, 2, 30, 40]
    assert v["photos"][0]["detections"][-1]["low_confidence_class"] is True
    assert end["verification"]["status"] == "delivered_verified" and end["photos_stored"] == 2


def test_only_the_collaborator_of_the_mission_can_close_it(client):
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    client.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"})
    r = client.post(f"{API}/collab/{WOOD}/missions/{mid}/end", data={"weights": json.dumps({"pet": 50})})
    assert r.status_code == 403


def test_vision_detect_endpoint_without_model(client):
    r = client.post(f"{API}/vision/detect", files={"image": ("p.jpg", PHOTO.read_bytes(), "image/jpeg")}).json()
    assert r["status"] == "model_missing" and r["width"] == 320 and r["detections"] == []


def test_chaima_model_counts_bottles_on_the_sample_photo(monkeypatch):
    """Real model if installed (scripts/install_vision_model.py); skipped otherwise."""
    pytest.importorskip("onnxruntime")
    model_dir = Path(__file__).resolve().parents[1] / "vision_model"
    if not (model_dir / "model.onnx").exists():
        pytest.skip("model.onnx not installed")
    from app.routers import vision

    monkeypatch.setattr(get_settings(), "vision_model_dir", str(model_dir))
    vision._cache.clear()
    try:
        r = vision.detect_image(PHOTO.read_bytes())
    finally:
        vision._cache.clear()
    assert r["status"] == "ok" and r["detections"] and all(d["label"] == "pet" for d in r["detections"])
    assert all(len(d["box"]) == 4 for d in r["detections"])


# ---------------------------------------------------------------- views, reports, demo steps
def test_supply_history_reports(client):
    sup = client.get(f"{API}/collab/{PLAST}/available-supply").json()
    assert sup["total_kg_by_material"]["pet"] > 0 and sup["by_neighbourhood"][0]["distance_km"] is not None
    paid = _publish_need(client, 100)
    mid = paid["missions"][0]["mission_id"]
    _deliver(client, mid, {"pet": 50})
    h = client.get(f"{API}/collab/{PLAST}/missions", params={"status": "delivered_verified"}).json()
    assert [r["mission_id"] for r in h] == [mid] and h[0]["real_kg"] == {"pet": 50.0}
    assert client.get(f"{API}/collab/{PLAST}/missions", params={"material": "wood"}).json() == []
    esg = client.get(f"{API}/collab/{PLAST}/reports/esg").json()
    assert esg["by_material"] == [{"material": "pet", "kg": 50.0, "co2_factor": 1.5, "co2e_avoided_kg": 75.0}]
    assert "x factor" in esg["co2_formula"] and esg["protection_contributions"] > 0
    csv_text = client.get(f"{API}/collab/{PLAST}/reports/esg.csv").text
    assert csv_text.startswith("collab_id,material,kg") and "DEMO" in csv_text
    assert mid in client.get(f"{API}/collab/{PLAST}/reports/missions.csv").text
    # older collaborator endpoints keep working (no breaking change)
    assert client.get(f"{API}/collab/partner-recycler-todo/supply").status_code == 200
    assert client.get(f"{API}/collab/partner-recycler-todo/invoice").status_code == 200


def test_demo_steps_tell_the_whole_story(client):
    assert client.post(f"{API}/admin/demo/step/morning").status_code == 200
    pub = client.post(f"{API}/admin/demo/step/collab_publish_need").json()
    assert pub["missions"] == 10 and pub["parsed"]["material"] == "pet" and pub["am_salah_mission"]
    end = client.post(f"{API}/admin/demo/step/collab_end_of_mission").json()
    assert end["status"] == "delivered_verified" and end["cash_only"] and end["escrow"]["status"] == "cash_declared"
    yes = client.post(f"{API}/admin/demo/step/payment_check_yes").json()
    assert yes["answer"] == "yes" and yes["escrow"]["status"] == "released"
    no = client.post(f"{API}/admin/demo/step/payment_check_no").json()
    assert no["answer"] == "no" and no["mission_status"] == "payment_dispute" and no["payments"]["disputes"] == 1
