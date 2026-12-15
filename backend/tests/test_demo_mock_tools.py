import json

from app.config import get_settings

API = "/api/v1"


def test_demo_steps_sequence(client):
    m = client.post(f"{API}/admin/demo/step/morning").json()
    assert m["mission"]["homes"] == 14 and m["mission"]["worker_id"] == "w-am-salah"
    with client.websocket_connect("/ws/neighbourhood/bab-souika") as ws:
        ws.receive_json()
        c = client.post(f"{API}/admin/demo/step/collect").json()
        assert c["qr_validated"] and c["progress_before"] == 34 and c["progress_pct"] == 37
        evs = [ws.receive_json() for _ in range(4)]
        assert evs[1] == {"type": "street_progress", "neighbourhood_id": "bab-souika", "progress_pct": 37}
        assert evs[3]["type"] == "worker_hero" and evs[3]["worker_display"] == "Am Salah"
        h = client.post(f"{API}/admin/demo/step/heat_extreme").json()
        assert h["level"] == "extreme" and m["mission"]["mission_id"] in h["affected_missions"]
        assert ws.receive_json()["type"] == "heat_alert"
        u = client.post(f"{API}/admin/demo/step/unwell").json()
        assert u["contact_alerted"] and u["shade"]
        b = client.post(f"{API}/admin/demo/step/boss_win").json()
        assert b["defeated"]
        evs = [ws.receive_json() for _ in range(2)]
        assert evs[-1] == {"type": "boss_defeated", "reward": "collective_mobile_data"}
    assert client.post(f"{API}/admin/demo/step/nope").status_code == 404
    client.post(f"{API}/admin/demo/step/reset")
    assert client.get(f"{API}/neighbourhoods/bab-souika").json()["progress_pct"] == 34


def test_mock_mode_returns_fixtures(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "mock_mode", True)
    from app.main import FIXTURES_PATH
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    r = client.post(f"{API}/scans", json={"citizen_id": "x", "material": "pet", "confidence": 1})
    assert r.headers.get("X-ReMedina-Mock") == "1"
    assert r.json() == fixtures["POST /scans"]["response"]
    r = client.get(f"{API}/neighbourhoods/anything")
    assert r.json() == fixtures["GET /neighbourhoods/{nb_id}"]["response"]


def test_fixtures_cover_every_endpoint(client):
    from app.main import FIXTURES_PATH
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    paths = client.get("/openapi.json").json()["paths"]
    missing = [f"{m.upper()} {p[len(API):]}" for p, ops in paths.items() if p.startswith(API)
               for m in ops if f"{m.upper()} {p[len(API):]}" not in fixtures]
    assert missing == []


def test_rafiq_tools_small_answers(client):
    client.post(f"{API}/admin/demo/step/morning")
    t = lambda name, **kw: client.post(f"{API}/rafiq/tools/{name}", json=kw).json()  # noqa: E731
    assert t("get_worker_profile", worker_id="w-am-salah")["name"] == "Am Salah"
    assert t("set_availability", worker_id="w-am-salah", available=True, area="Bab Souika")["area"] == "bab-souika"
    assert t("get_heat_status", area="bab-souika")["level"] == "normal"
    ms = t("list_available_missions", worker_id="w-am-salah")["missions"]
    assert len(ms) == 1 and set(ms[0]) == {"mission_id", "area", "homes", "window", "total_tnd", "total", "price_kind",
                                           "guaranteed_min_tnd", "guaranteed_min", "after_weighing"}
    mid = ms[0]["mission_id"]
    p = t("get_price_breakdown", mission_id=mid)
    assert p["lines"][0]["key"] == "base_material" and p["total"] == ms[0]["total_tnd"]
    assert t("contest_price", mission_id=mid, worker_id="w-am-salah", reason_text="ghali")["contest_id"]
    assert t("accept_mission", mission_id=mid, worker_id="w-am-salah")["ok"]
    assert t("accept_mission", mission_id=mid, worker_id="w-am-salah") == {"ok": False, "error": "cannot_accept_accepted"}
    assert t("decline_mission", mission_id=mid, worker_id="w-am-salah") == {"ok": True, "penalty": 0,
                                                                            "reoffered_to_other_worker": False}
    u = t("report_unwell", worker_id="w-karim", area_or_coords="36.8046,10.1690", severity="mild",
          worker_words="ma nhessech rou7i labes")
    assert u["contact_alerted"] and set(u["shade"][0]) == {"name", "name_ar", "kind", "minutes"} and u["water_point"]["name_ar"]
    assert len(t("find_shade", area_or_coords="bab-souika")["zones"]) == 3
    assert t("end_call", worker_id="w-am-salah", summary="ok")["ok"]
    assert client.post(f"{API}/rafiq/tools/nope", json={}).status_code == 404
