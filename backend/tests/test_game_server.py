"""Workstream A: dashboard served at /dashboard/, server-info for the phone, CORS, game progress/rewards/new week."""
API = "/api/v1"


def test_dashboard_served_with_relative_assets(client):
    r = client.get("/dashboard/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert 'href="app.css"' in r.text and 'src="app.js"' in r.text  # relative: works from http://<LAN-IP>:8000
    assert client.get("/dashboard/index.html").text == r.text
    for name, ctype in (("app.js", "javascript"), ("app.css", "text/css"), ("i18n.json", "json")):
        a = client.get(f"/dashboard/{name}")
        assert a.status_code == 200 and ctype in a.headers["content-type"], name
    red = client.get("/dashboard", follow_redirects=False)
    assert red.status_code in (302, 307) and red.headers["location"] == "/dashboard/"
    col = client.get("/collector")
    assert col.status_code == 200 and "collector" in col.url.path
    assert client.get("/dashboard/..%2Fbackend%2Fapp%2Fconfig.py").status_code == 404
    assert client.get("/dashboard/nope.html").status_code == 404


def test_dashboard_independent_of_cwd(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert client.get("/dashboard/").status_code == 200


def test_server_info_public_no_secrets(client):
    r = client.get(f"{API}/server-info")
    assert r.status_code == 200
    j = r.json()
    assert set(j) >= {"lan_ips", "port", "dashboard_url", "api_base"}
    assert j["dashboard_url"].endswith("/dashboard/") and j["api_base"].endswith("/api/v1")
    assert all(not ip.startswith("127.") for ip in j["lan_ips"])
    assert "secret" not in r.text.lower() and "key" not in r.text.lower()


def test_cors_any_origin(client):
    r = client.options(f"{API}/citizens", headers={"Origin": "http://192.168.100.7:5173",
                                                   "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] in ("*", "http://192.168.100.7:5173")
    g = client.get(f"{API}/neighbourhoods/bab-souika", headers={"Origin": "http://phone"})
    assert g.headers["access-control-allow-origin"] == "*"


def _citizen_with_points(client, name="Rewardee"):
    c = client.post(f"{API}/citizens", json={"display_name": name, "age_band": "minor",
                                             "neighbourhood_id": "bab-souika"}).json()
    s = client.post(f"{API}/scans", json={"citizen_id": c["citizen_id"], "material": "can", "confidence": 0.9,
                                          "image_phash": f"ph-{name}"}).json()
    client.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "can", "time_ms": 900})
    b = client.post(f"{API}/bags", json={"citizen_id": c["citizen_id"], "scan_ids": [s["scan_id"]],
                                         "handover_type": "pickup", "lat": 36.805, "lon": 10.169}).json()
    return c["citizen_id"], b


def test_progress_individual_and_collective(client):
    cid, b = _citizen_with_points(client)
    p = client.get(f"{API}/citizens/{cid}/progress").json()
    assert p["individual"]["points"] == 0 and p["individual"]["points_pending"] == 15
    before = p["collective"]["collective_points"]
    assert p["collective"]["week_no"] == 1 and "progress_pct" in p["collective"]["boss"]
    client.post(f"{API}/bags/{b['bag_id']}/confirm", json={"worker_id": "w-am-salah", "quality_ok": True})
    p2 = client.get(f"{API}/citizens/{cid}/progress").json()
    assert p2["individual"]["points"] == 18 and p2["individual"]["points_week"] == 18
    assert p2["collective"]["collective_points"] == before + 18
    nb = client.get(f"{API}/neighbourhoods/bab-souika/progress").json()
    assert nb["collective_points"] == before + 18 and nb["collective_level"] >= 1
    assert "progress_pct" in client.get(f"{API}/neighbourhoods/bab-souika").json()["boss"]
    # spending points on a reward never lowers the neighbourhood score
    client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "data-1gb"})
    assert client.get(f"{API}/neighbourhoods/bab-souika/progress").json()["collective_points"] == before + 18


def test_rewards_catalogue_and_redeem(client):
    cat = client.get(f"{API}/rewards").json()["rewards"]
    ids = {r["id"] for r in cat}
    assert {"data-1gb", "data-5gb", "collective-data-5gb"} <= ids
    # cit-yasmine has 120 credited points (seed)
    mine = {r["id"]: r for r in client.get(f"{API}/rewards", params={"citizen_id": "cit-yasmine"}).json()["rewards"]}
    assert mine["data-1gb"]["can_redeem"] is True
    assert mine["data-5gb"]["can_redeem"] is False and mine["data-5gb"]["reason"] == "not_enough_points"
    r = client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "data-1gb"})
    assert r.status_code == 200, r.text
    assert r.json()["citizen_points"] == 20 and r.json()["voucher_code"].startswith("DEMO-")
    assert client.get(f"{API}/citizens/cit-yasmine").json()["points"] == 20
    no = client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "data-1gb"})
    assert no.status_code == 409 and no.json()["detail"]["error"] == "not_enough_points"
    assert client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "x"}).status_code == 404
    audit = client.get(f"{API}/admin/audit").json()
    rows = audit if isinstance(audit, list) else audit.get("entries", audit.get("rows", []))
    assert any(a.get("action") == "reward_redeemed" for a in rows)


def test_collective_reward_needs_boss_then_once_per_week(client):
    locked = client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "collective-data-5gb"})
    assert locked.status_code == 409 and locked.json()["detail"]["error"] == "boss_not_defeated"
    assert client.post(f"{API}/admin/demo/step/boss_win").status_code == 200
    ok = client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "collective-data-5gb"})
    assert ok.status_code == 200 and ok.json()["points_spent"] == 0
    again = client.post(f"{API}/citizens/cit-yasmine/redeem", json={"reward_id": "collective-data-5gb"})
    assert again.json()["detail"]["error"] == "already_claimed_this_week"


def test_new_week_resets_boss(client):
    client.post(f"{API}/admin/demo/step/boss_win")
    assert client.get(f"{API}/neighbourhoods/bab-souika").json()["boss"]["defeated"] is True
    with client.websocket_connect("/ws/neighbourhood/bab-souika") as ws:
        ws.receive_json()  # hello
        r = client.post(f"{API}/neighbourhoods/bab-souika/new-week")
        assert r.status_code == 200, r.text
        ev = ws.receive_json()
    assert ev["type"] == "new_week" and ev["week_no"] == 2
    assert r.json()["boss"] == {"target_kg": 1000.0, "current_kg": 0.0, "defeated": False, "progress_pct": 0.0}
    nb = client.get(f"{API}/neighbourhoods/bab-souika").json()
    assert nb["boss"]["current_kg"] == 0 and nb["progress_pct"] > 0  # street stays revived by default
    p = client.get(f"{API}/neighbourhoods/bab-souika/progress").json()
    assert p["week_no"] == 2 and p["collective_points"] == 0
    r2 = client.post(f"{API}/neighbourhoods/bab-souika/new-week", json={"reset_street": True}).json()
    assert r2["week_no"] == 3 and r2["progress_pct"] == 0
