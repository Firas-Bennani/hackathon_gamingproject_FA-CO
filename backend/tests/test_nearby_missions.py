"""Part F: no mission in the worker's area -> Rafiq suggests the nearest areas with work (all computed by the backend).

Seed (DEMO): Bab Souika (14 homes, Am Salah's area) + Halfaouine (~0.3 km), Bab Bnet (~0.7 km), Bab Jedid (~1.3 km).
The 'morning' step sets the demo clock to 07:30 (window 07:30-09:00) and dispatches every area.
"""
from datetime import datetime

from app.config import get_config
from app.db import SessionLocal
from app.models import Bag, Citizen, Mission, Neighbourhood
from app.services import clock
from app.services.geo import area_coords, normalise_area

API = "/api/v1"
W = "w-am-salah"


def tool(client, name, **kw):
    return client.post(f"{API}/rafiq/tools/{name}", json=kw).json()


def nearby(client, worker=W, **params):
    r = client.get(f"{API}/workers/{worker}/missions/nearby", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def morning(client):
    r = client.post(f"{API}/admin/demo/step/morning")
    assert r.status_code == 200, r.text
    return r.json()


def area_mission(area):
    with SessionLocal() as s:
        return s.query(Mission).filter(Mission.area == area, Mission.status == "offered").one().id


def test_area_names_are_normalised(cfg):
    assert normalise_area("Bab Bnet", cfg) == "bab-bnet" and normalise_area("bab bnet", cfg) == "bab-bnet"
    assert normalise_area("Halfaouine", cfg) == "halfaouine" and normalise_area("Bab Jedid", cfg) == "bab-jedid"
    assert normalise_area("الحلفاوين", cfg) == "halfaouine" and normalise_area("bab-souika", cfg) == "bab-souika"
    assert area_coords("Bab Jedid", cfg) == (36.7930, 10.1720)


def test_morning_invariant_am_salah_still_gets_only_the_14_home_mission(client):
    mo = morning(client)
    assert mo["mission"]["homes"] == 14 and mo["mission"]["worker_id"] == W
    avail = client.get(f"{API}/workers/{W}/missions/available").json()["missions"]
    assert [m["mission_id"] for m in avail] == [mo["mission"]["mission_id"]]
    ms = tool(client, "list_available_missions", worker_id=W)["missions"]
    assert len(ms) == 1 and ms[0]["homes"] == 14
    with SessionLocal() as s:  # the nearby areas' missions exist, open to anyone (no collector lives there)
        other = s.query(Mission).filter(Mission.status == "offered", Mission.area != "bab-souika",
                                        Mission.type == "collection").all()
        assert sorted(m.area for m in other) == ["bab-bnet", "bab-jedid", "halfaouine"]
        assert all(m.worker_id is None for m in other)


def test_no_open_missions_before_dispatch(client):
    r = nearby(client)
    assert r["suggestions"] == [] and r["reason"] == "no_open_missions"


def test_sorted_by_distance_max_two_within_collector_radius(client, cfg):
    morning(client)
    r = nearby(client)
    s = r["suggestions"]
    assert r["origin"]["area"] == "bab-souika" and r["mode"] == "walking" and r["max_km"] == 2.5
    assert r["heat_level"] == "normal" and r["reason"] is None
    assert [x["area"] for x in s] == ["halfaouine", "bab-bnet"]  # 3 in range, max 2, nearest first
    assert len(s) == cfg["nearby"]["max_suggestions"]
    assert s[0]["distance_km"] <= s[1]["distance_km"] <= 2.5 and s[0]["minutes"] <= s[1]["minutes"]
    first = s[0]
    assert first["area_label"] == "Halfaouine" and first["homes"] == 5 and first["window"] == "07:30-09:00"
    assert isinstance(first["minutes"], int) and first["est_kg_total"] > 0
    assert first["price_kind"] == "estimate" and first["guaranteed_min_tnd"] == first["total_tnd"]
    assert first["total"]["dinars"] == int(first["total_tnd"])
    # the price suggested == the price explained == the price accepted
    assert tool(client, "get_price_breakdown", mission_id=first["mission_id"])["total"] == first["total_tnd"]
    a = client.post(f"{API}/missions/{first['mission_id']}/accept", json={"worker_id": W})
    assert a.status_code == 200, a.text
    m = client.get(f"{API}/workers/{W}/missions").json()["missions"]
    assert first["mission_id"] in [x["mission_id"] for x in m if x["status"] == "accepted"]
    assert client.get(f"{API}/missions/{first['mission_id']}/price").json()["total"] == first["total_tnd"]


def test_rafiq_tool_find_missions_nearby(client):
    morning(client)
    r = tool(client, "find_missions_nearby", worker_id=W, area_or_coords="Bab Souika")
    assert r["origin_area"] == "bab-souika" and r["mode"] == "walking" and r["reason"] is None
    assert [x["area"] for x in r["suggestions"]] == ["halfaouine", "bab-bnet"]
    lat, lon = get_config()["areas"]["bab-jedid"]["lat"], get_config()["areas"]["bab-jedid"]["lon"]
    r2 = tool(client, "find_missions_nearby", worker_id=W, area_or_coords=f"{lat},{lon}")
    assert r2["origin_area"] == "bab-jedid" and "bab-jedid" not in [x["area"] for x in r2["suggestions"]]


def test_declined_mission_is_not_suggested_again(client):
    morning(client)
    s = nearby(client)["suggestions"]
    r = client.post(f"{API}/missions/{s[0]['mission_id']}/decline", json={"worker_id": W})
    assert r.status_code == 200, r.text
    s2 = nearby(client)["suggestions"]
    assert s[0]["mission_id"] not in [x["mission_id"] for x in s2]
    assert [x["area"] for x in s2] == ["bab-bnet", "bab-jedid"]


def test_radius_by_worker_type(client):
    morning(client)
    # Ben Arous is ~5-6 km away from everything: too far for a collector (2.5 km) ...
    far = nearby(client, area="ben-arous")
    assert far["suggestions"] == [] and far["reason"] == "none_in_range" and far["max_km"] == 2.5
    # ... but within a rider's 8 km (delivery from the DEMO factory partner, ~4.9 km)
    client.post(f"{API}/dispatch/run", json={"deliveries": [
        {"from_partner_id": "partner-factory-todo", "material": "cardboard", "kg": 120}]})
    rider = nearby(client, worker="w-karim", area="ben-arous")
    assert rider["mode"] == "riding" and rider["max_km"] == 8
    assert len(rider["suggestions"]) == 1
    d = rider["suggestions"][0]
    assert 2.5 < d["distance_km"] <= 8 and d["type"] == "delivery" and d["mode"] == "riding"
    assert d["minutes"] == round(d["minutes"]) and d["minutes"] < 30  # 15 km/h
    # a collector never gets delivery missions (and vice versa)
    assert all(x["type"] == "collection" for x in nearby(client)["suggestions"])


def test_heat_dangerous_or_extreme_at_origin_means_no_distant_missions(client):
    morning(client)
    for level in ("dangerous", "extreme"):
        client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": level})
        r = nearby(client)
        assert r["heat_level"] == level and r["suggestions"] == [] and r["reason"] == "heat_no_distant_missions"


def test_extreme_mission_area_and_paused_hours_windows_are_excluded(client):
    morning(client)
    client.post(f"{API}/admin/heat", json={"area": "halfaouine", "level": "extreme"})
    assert [x["area"] for x in nearby(client)["suggestions"]] == ["bab-bnet", "bab-jedid"]
    client.post(f"{API}/admin/heat", json={"area": "halfaouine", "level": "normal"})
    mid = area_mission("halfaouine")
    with SessionLocal() as s:  # a window overlapping the paused hours (12:00-16:00)
        m = s.get(Mission, mid)
        day = m.scheduled_start.date()
        m.scheduled_start, m.scheduled_end = datetime.combine(day, datetime.min.time()).replace(hour=11), \
            datetime.combine(day, datetime.min.time()).replace(hour=13)
        s.commit()
    assert mid in [x["mission_id"] for x in nearby(client)["suggestions"]]          # fine in normal heat
    client.post(f"{API}/admin/heat", json={"area": "halfaouine", "level": "dangerous"})
    with SessionLocal() as s:  # heat rules may have moved it: put it back inside the paused hours
        m = s.get(Mission, mid)
        m.scheduled_start, m.scheduled_end = m.scheduled_start.replace(hour=11, minute=0), \
            m.scheduled_start.replace(hour=13, minute=0)
        s.commit()
    assert mid not in [x["mission_id"] for x in nearby(client)["suggestions"]]


def test_window_no_longer_reachable_is_excluded(client, cfg):
    morning(client)
    s = nearby(client)["suggestions"]
    first, second = s[0], s[1]
    assert first["minutes"] < second["minutes"]
    # latest time at which the nearest one still fits: 09:00 - 60 min of work - travel minutes
    t = 9 * 60 - cfg["nearby"]["mission_min_minutes"] - first["minutes"]
    clock.set_demo_clock(f"{t // 60:02d}:{t % 60:02d}")
    assert [x["mission_id"] for x in nearby(client)["suggestions"]] == [first["mission_id"]]
    t += 1
    clock.set_demo_clock(f"{t // 60:02d}:{t % 60:02d}")
    r = nearby(client)
    assert r["suggestions"] == [] and r["reason"] == "none_in_range"


def test_nothing_in_range_then_notify_then_dispatch_marks_notified(client):
    morning(client)
    client.post(f"{API}/workers/{W}/availability", json={"available_today": True, "area": "Ariana"})
    r = tool(client, "find_missions_nearby", worker_id=W)
    assert r["origin_area"] == "ariana" and r["suggestions"] == [] and r["reason"] == "none_in_range"
    n = tool(client, "notify_when_available", worker_id=W)
    assert n["ok"] and n["area"] == "ariana" and n["until_local"] == "23:59"
    again = client.post(f"{API}/workers/{W}/notify-when-available", json={"area": "ariana", "until": "20:00"}).json()
    assert again["request_id"] == n["request_id"] and again["until_local"] == "20:00"  # one open request per area
    reqs = client.get(f"{API}/admin/notify-requests").json()
    assert [(x["request_id"], x["status"]) for x in reqs] == [(n["request_id"], "open")]
    # a waiting bag appears in Ariana -> dispatch creates a mission there -> request notified + n8n event
    with SessionLocal() as s:
        lat, lon = get_config()["areas"]["ariana"]["lat"], get_config()["areas"]["ariana"]["lon"]
        s.add(Neighbourhood(id="ariana-test", name="Ariana", area="ariana"))
        s.add(Citizen(id="cit-ariana-test", display_name="A", age_band="adult", neighbourhood_id="ariana-test"))
        s.add(Bag(id="bag-ariana-test", citizen_id="cit-ariana-test", neighbourhood_id="ariana-test",
                  items={"pet": 20}, correct_count=20, handover_type="pickup", pickup_lat=lat, pickup_lon=lon,
                  status="waiting", est_kg=0.6))
        s.commit()
    d = client.post(f"{API}/dispatch/run", json={}).json()
    assert [x["worker_id"] for x in d["notify_requests_notified"]] == [W]
    reqs = client.get(f"{API}/admin/notify-requests").json()
    assert reqs[0]["status"] == "notified" and reqs[0]["mission_id"] == d["notify_requests_notified"][0]["mission_id"]
    events = [e["event"] for e in client.get(f"{API}/admin/n8n-events").json()]
    assert "notify_requested" in events and "mission_available_for_worker" in events


def test_expired_request_is_not_notified(client):
    morning(client)
    past = clock.local_now(get_config()).replace(hour=7, minute=0).isoformat()
    r = client.post(f"{API}/workers/{W}/notify-when-available", json={"area": "halfaouine", "until": past}).json()
    assert r["ok"]
    assert client.post(f"{API}/workers/{W}/notify-when-available", json={"until": "nope"}).status_code == 400
    reqs = client.get(f"{API}/admin/notify-requests").json()
    assert reqs[0]["status"] == "expired"


def test_demo_step_no_mission_here(client):
    mo = morning(client)
    client.post(f"{API}/missions/{mo['mission']['mission_id']}/accept", json={"worker_id": W})
    client.post(f"{API}/admin/demo/step/heat_extreme")
    r = client.post(f"{API}/admin/demo/step/no_mission_here")
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["demo_clock"] == "07:30" and r["heat_level"] == "normal" and r["bab_souika_missions"] == 0
    s = r["nearby"]["suggestions"]
    assert 1 <= len(s) <= 2 and all(x["distance_km"] <= 2.5 for x in s)
    assert [x["distance_km"] for x in s] == sorted(x["distance_km"] for x in s)
    assert tool(client, "list_available_missions", worker_id=W)["missions"] == []
    # resettable: reset + morning gives the 14-home mission again
    client.post(f"{API}/admin/demo/step/reset")
    assert morning(client)["mission"]["homes"] == 14


def test_demo_step_no_mission_here_from_a_fresh_reset(client):
    r = client.post(f"{API}/admin/demo/step/no_mission_here").json()
    assert r["bab_souika_missions"] == 0 and [x["area"] for x in r["nearby"]["suggestions"]] == ["halfaouine",
                                                                                                "bab-bnet"]
    assert client.get(f"{API}/workers/{W}/missions/available").json()["missions"] == []
