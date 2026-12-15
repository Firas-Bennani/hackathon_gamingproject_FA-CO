"""The worker hears the FINAL rule before accepting (decision #47):
- the price offered (list_available_missions) == the price explained (get_price_breakdown) == the price accepted;
- accepting never recomputes the price (no "small correction" afterwards, even if the heat turned warm);
- it is an estimate that can only go UP after weighing (more kg, quality bonus): never below the accepted total;
- breakdown lines are already summed per key so Rafiq never adds numbers itself.
"""
from app.db import SessionLocal
from app.models import PriceQuote

API = "/api/v1"
W = "w-am-salah"


def tool(client, name, **kw):
    return client.post(f"{API}/rafiq/tools/{name}", json=kw).json()


def offer(client):
    client.post(f"{API}/admin/demo/step/morning")
    ms = tool(client, "list_available_missions", worker_id=W)["missions"]
    assert len(ms) == 1
    return ms[0]


def quotes(mid):
    with SessionLocal() as s:
        return s.query(PriceQuote).filter(PriceQuote.mission_id == mid).count()


def test_offer_breakdown_and_accept_are_the_same_price(client):
    m = offer(client)
    assert m["price_kind"] == "estimate" and m["after_weighing"] == "can_only_go_up"
    assert m["guaranteed_min_tnd"] == m["total_tnd"]
    assert m["total"] == {"dinars": int(m["total_tnd"]), "millimes": round(m["total_tnd"] * 1000) % 1000}
    p = tool(client, "get_price_breakdown", mission_id=m["mission_id"])
    assert p["total"] == m["total_tnd"] and p["guaranteed_min_tnd"] == m["total_tnd"]
    keys = [ln["key"] for ln in p["lines"]]
    assert len(keys) == len(set(keys)) and keys[0] == "base_material"       # one line per key, pre-summed
    assert round(sum(ln["amount"] for ln in p["lines"]), 3) == p["total"]
    n = quotes(m["mission_id"])
    a = tool(client, "accept_mission", mission_id=m["mission_id"], worker_id=W)
    assert a["ok"] and a["accepted_total_tnd"] == m["total_tnd"] and a["price_kind"] == "estimate"
    assert quotes(m["mission_id"]) == n                                       # accepting never re-prices
    assert client.get(f"{API}/missions/{m['mission_id']}/price").json()["total"] == m["total_tnd"]


def test_warm_bonus_is_in_the_offer_not_added_after_accepting(client):
    normal = offer(client)
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "warm"})
    warm = tool(client, "list_available_missions", worker_id=W)["missions"][0]
    assert warm["total_tnd"] > normal["total_tnd"]                            # bonus shown BEFORE acceptance
    p = tool(client, "get_price_breakdown", mission_id=warm["mission_id"])
    assert "heat_bonus" in [ln["key"] for ln in p["lines"]] and p["total"] == warm["total_tnd"]
    a = tool(client, "accept_mission", mission_id=warm["mission_id"], worker_id=W)
    assert a["accepted_total_tnd"] == warm["total_tnd"]


def test_heat_turning_warm_after_the_offer_does_not_change_the_accepted_price(client):
    heard = offer(client)
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "warm"})
    a = tool(client, "accept_mission", mission_id=heard["mission_id"], worker_id=W)  # accepted without re-listing
    assert a["accepted_total_tnd"] == heard["total_tnd"]


def _complete(client, mid, kg_factor):
    with SessionLocal() as s:
        from app.models import Mission
        est = s.get(Mission, mid).est_kg
    for mat, kg in est.items():
        client.post(f"{API}/missions/{mid}/weigh", json={"material": mat, "kg": round(kg * kg_factor, 3),
                                                         "weighed_by": "partner"})
    r = client.post(f"{API}/missions/{mid}/complete")
    assert r.status_code == 200, r.text
    return r.json()["quote"]


def test_final_price_never_below_accepted_estimate(client):
    m = offer(client)
    tool(client, "accept_mission", mission_id=m["mission_id"], worker_id=W)
    final = _complete(client, m["mission_id"], kg_factor=0.5)                 # half the estimated kg
    assert final["kind"] == "final" and final["total"] == m["total_tnd"]
    assert "estimate_guarantee" in [ln["explanation_key"] for ln in final["lines"]]
    assert round(final["worker_share"] + final["social"] + final["equipment"] + final["platform"], 3) == final["total"]


def test_final_price_goes_up_with_more_kg_and_quality(client):
    m = offer(client)
    tool(client, "accept_mission", mission_id=m["mission_id"], worker_id=W)
    final = _complete(client, m["mission_id"], kg_factor=1.2)
    assert final["total"] > m["total_tnd"]
    keys = [ln["explanation_key"] for ln in final["lines"]]
    assert "estimate_guarantee" not in keys and "quality_bonus" in keys


def test_won_contest_never_lowers_an_accepted_price(client):
    m = offer(client)
    tool(client, "accept_mission", mission_id=m["mission_id"], worker_id=W)
    cid = tool(client, "contest_price", mission_id=m["mission_id"], worker_id=W, reason_text="ghali")["contest_id"]
    r = client.post(f"{API}/admin/contests/{cid}",
                    json={"decision": "accepted", "adjusted_kg": {"pet": 0.1}, "note": "test"})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/missions/{m['mission_id']}/price").json()["total"] >= m["total_tnd"]
