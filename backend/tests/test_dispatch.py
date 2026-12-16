from datetime import datetime

from app.services.dispatch import allowed_windows, cluster_points, order_workers, pick_window, route_km

API = "/api/v1"


def test_cluster_radius_and_max_stops():
    pts = [{"id": f"p{i}", "lat": 36.8, "lon": 10.17 + i * 0.001} for i in range(20)]  # ~90 m apart
    clusters = cluster_points(pts, 600, 15)
    assert all(len(c) <= 15 for c in clusters)
    assert sum(len(c) for c in clusters) == 20
    far = [{"id": "a", "lat": 36.8, "lon": 10.17}, {"id": "b", "lat": 36.9, "lon": 10.17}]
    assert len(cluster_points(far, 600, 15)) == 2


def test_route_km():
    assert route_km([{"lat": 36.8, "lon": 10.17}]) == 0
    km = route_km([{"lat": 36.8, "lon": 10.17}, {"lat": 36.809, "lon": 10.17}])
    assert 0.95 < km < 1.05


def test_windows_follow_heat(cfg):
    assert allowed_windows("normal", cfg) == [("06:00", "09:00"), ("16:30", "19:00")]
    assert allowed_windows("dangerous", cfg) == [("06:00", "09:00"), ("16:30", "19:00")]
    cfg2 = {**cfg, "dispatch": {**cfg["dispatch"], "windows": [["06:00", "09:00"], ["11:00", "14:00"]]}}
    assert allowed_windows("dangerous", cfg2) == [("06:00", "09:00")]
    assert allowed_windows("extreme", cfg) == []
    assert pick_window("extreme", datetime(2026, 12, 15, 5, 0), cfg) is None
    s, e = pick_window("normal", datetime(2026, 12, 15, 10, 0), cfg)
    assert (s.hour, s.minute, e.hour) == (16, 30, 19)
    s, e = pick_window("normal", datetime(2026, 12, 15, 20, 0), cfg)
    assert s.day == 16 and s.hour == 6


def test_fair_order_never_by_speed():
    ws = [
        {"id": "fast", "available_today": False, "level": 5, "missions_today": 0, "speed": 99},
        {"id": "a", "available_today": True, "level": 1, "missions_today": 0},
        {"id": "b", "available_today": True, "level": 2, "missions_today": 3},
        {"id": "c", "available_today": True, "level": 2, "missions_today": 1},
    ]
    assert [w["id"] for w in order_workers(ws)] == ["c", "b", "a", "fast"]


def test_dispatch_run_groups_14_bags_into_one_mission(client):
    r = client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()
    assert len(r["missions_created"]) == 1
    m = r["missions_created"][0]
    assert m["stops"] == 14 and m["worker_id"] == "w-am-salah"
    assert r["workers_to_contact"][0]["worker_id"] == "w-am-salah"
    assert "***" in r["workers_to_contact"][0]["phone"]  # redacted
    price = client.get(f"{API}/missions/{m['mission_id']}/price").json()
    assert price["kind"] == "estimate" and price["total"] > 0
    # second run: nothing left to group in Bab Souika (Part F: the seed also has waiting bags in nearby areas)
    assert client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()["missions_created"] == []


def test_dispatch_extreme_creates_nothing(client):
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "extreme"})
    # Part F: only Bab Souika is extreme; the nearby areas (normal heat) are dispatched separately
    r = client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()
    assert r["missions_created"] == [] and r["skipped"][0]["reason"] == "heat_extreme_no_new_missions"


def test_delivery_mission_nearest_partner_fallback(client):
    r = client.post(f"{API}/dispatch/run", json={"deliveries": [
        {"from_partner_id": "partner-factory-todo", "material": "cardboard", "kg": 120}]}).json()
    d = r["delivery_missions"][0]
    assert d["to_partner_id"] == "partner-recycler-todo" and d["worker_id"] == "w-karim"
