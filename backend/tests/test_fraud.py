API = "/api/v1"


def _scan(client, phash, material="pet", citizen="cit-yasmine"):
    return client.post(f"{API}/scans", json={"citizen_id": citizen, "material": material, "confidence": 0.9,
                                             "image_phash": phash}).json()


def test_duplicate_phash_same_day(client):
    assert _scan(client, "aaaa")["status"] == "ok"
    second = _scan(client, "aaaa")
    assert second["status"] == "duplicate" and second["pollueur"] is None
    assert _scan(client, "bbbb")["status"] == "ok"


def test_daily_object_cap(client, cfg, monkeypatch):
    monkeypatch.setitem(cfg["fraud"], "max_objects_per_user_per_day", 3)
    statuses = [_scan(client, f"h{i}")["status"] for i in range(5)]
    assert statuses == ["ok", "ok", "ok", "capped", "capped"]


def test_capped_scan_cannot_be_sorted(client, cfg, monkeypatch):
    monkeypatch.setitem(cfg["fraud"], "max_objects_per_user_per_day", 0)
    s = _scan(client, "zz")
    assert s["status"] == "capped"
    assert client.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "pet", "time_ms": 900}).status_code == 409


def test_max_kg_per_deposit(client):
    mid = client.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]
    client.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"})
    r = client.post(f"{API}/missions/{mid}/weigh", json={"material": "pet", "kg": 51})
    assert r.status_code == 422
    assert client.post(f"{API}/missions/{mid}/weigh", json={"material": "pet", "kg": 50}).status_code == 200


def test_weight_far_above_estimate_is_flagged_not_blocked(client):
    mid = client.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]
    client.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"})
    client.post(f"{API}/missions/{mid}/weigh", json={"material": "glass", "kg": 49})
    r = client.post(f"{API}/missions/{mid}/complete")
    assert r.status_code == 200  # never auto-punished
    flags = client.get(f"{API}/admin/fraud-flags").json()
    assert any(f["kind"] == "weight_above_estimate" for f in flags)


def test_collector_validating_many_bags_from_same_citizen_is_flagged(client, cfg, monkeypatch):
    monkeypatch.setitem(cfg["fraud"], "flag_bags_same_citizen_per_collector_per_day", 1)
    ids = []
    for i in range(2):
        s = _scan(client, f"p{i}")
        client.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "pet", "time_ms": 900})
        b = client.post(f"{API}/bags", json={"citizen_id": "cit-yasmine", "scan_ids": [s["scan_id"]],
                                             "handover_type": "micropoint"}).json()
        ids.append(b["bag_id"])
    for bid in ids:
        assert client.post(f"{API}/bags/{bid}/confirm", json={"worker_id": "w-hanen"}).status_code == 200
    flags = client.get(f"{API}/admin/fraud-flags").json()
    assert any(f["kind"] == "collector_same_citizen" for f in flags)
