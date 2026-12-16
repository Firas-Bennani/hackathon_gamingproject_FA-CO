from decimal import Decimal

import pytest

from app.services.pricing import compute_quote
from app.services.split import apply_split, money


def test_material_value_and_fees(cfg):
    q = compute_quote({"pet": 10, "can": 2}, route_km=3, stops=4, medina_flag=True, quality_ok=False,
                      heat_level="normal", cfg=cfg)
    # material 10*0.80 + 2*2.00 = 12.000 ; fees 0.40*2 + 1.50 + 0.30*3 = 3.200
    assert q["material_value"] == Decimal("12.000")
    assert q["subtotal"] == Decimal("15.200")
    assert q["bonus"] == 0
    assert q["total"] == Decimal("15.200")
    keys = [ln["explanation_key"] for ln in q["lines"]]
    assert keys == ["base_material", "base_material", "distance", "medina_stairs", "extra_stops"]
    assert q["floor_applied"] is False


def test_no_fees_for_first_km_and_single_stop(cfg):
    q = compute_quote({"pet": 1}, route_km=0.8, stops=1, medina_flag=False, quality_ok=False,
                      heat_level="normal", cfg=cfg)
    assert q["total"] == Decimal("0.800")
    assert [ln["explanation_key"] for ln in q["lines"]] == ["base_material"]


def test_quality_and_warm_bonus(cfg):
    q = compute_quote({"can": 5}, route_km=1, stops=1, medina_flag=False, quality_ok=True,
                      heat_level="warm", cfg=cfg)
    # subtotal 10.000 ; quality 10% = 1.000 ; warm 15% = 1.500
    assert q["bonus"] == Decimal("2.500")
    assert q["total"] == Decimal("12.500")
    assert {"quality_bonus", "heat_bonus"} <= {ln["explanation_key"] for ln in q["lines"]}


def test_no_heat_bonus_when_dangerous(cfg):
    q = compute_quote({"can": 5}, 1, 1, False, False, "dangerous", cfg)
    assert q["bonus"] == 0


def test_split_80_5_3_12(cfg):
    q = compute_quote({"can": 5}, 1, 1, False, False, "normal", cfg)  # total 10.000
    assert (q["worker_share"], q["social"], q["equipment"], q["platform"]) == (
        Decimal("8.000"), Decimal("0.500"), Decimal("0.300"), Decimal("1.200"))


def test_split_always_sums_to_total(cfg):
    for total in ["0.001", "1.234", "7.777", "18.5", "99.999"]:
        parts = apply_split(Decimal(total), cfg["split"])
        assert sum(parts.values()) == money(total)


def test_split_must_sum_to_one():
    with pytest.raises(ValueError):
        apply_split(10, {"worker": 0.8, "social_fund": 0.05, "equipment_fund": 0.03, "platform": 0.2})


def test_floor_applied_when_worker_share_below_middleman(cfg):
    # glass: base 0.10, middleman 0.05 -> 100 kg: total 10.000, worker 8.000 >= floor 5.000 (no floor)
    q = compute_quote({"glass": 100}, 1, 1, False, False, "normal", cfg)
    assert q["floor_applied"] is False
    # Make base price below middleman to force the floor
    cfg2 = {**cfg, "materials": {**cfg["materials"], "pet": {"base_price": 0.50, "middleman_price": 0.55,
                                                             "kg_per_item": 0.03}}}
    q = compute_quote({"pet": 10}, 1, 1, False, False, "normal", cfg2)
    # worker share 10*0.50*0.8 = 4.000 < floor 5.500 -> worker 5.500, total 6.875
    assert q["floor_applied"] is True
    assert q["worker_share"] == Decimal("5.500")
    assert q["total"] == Decimal("6.875")
    assert q["lines"][-1]["explanation_key"] == "minimum_guarantee"
    assert q["worker_share"] + q["social"] + q["equipment"] + q["platform"] == q["total"]


def test_millime_rounding(cfg):
    q = compute_quote({"pet": 0.3337}, 1, 1, False, False, "normal", cfg)
    assert q["total"] == Decimal("0.267")  # 0.26696 -> 0.267
    assert q["total"].as_tuple().exponent == -3


def test_unknown_material_rejected(cfg):
    with pytest.raises(ValueError):
        compute_quote({"plutonium": 1}, 1, 1, False, False, "normal", cfg)
