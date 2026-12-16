from datetime import datetime

from app.models import Mission
from app.services.clock import set_local_now
from app.services.heat import level_for_temp, rules_for

API = "/api/v1"


def test_levels_from_thresholds(cfg):
    assert level_for_temp(25, cfg) == "normal"
    assert level_for_temp(31.9, cfg) == "normal"
    assert level_for_temp(32, cfg) == "warm"
    assert level_for_temp(37, cfg) == "dangerous"
    assert level_for_temp(40.9, cfg) == "dangerous"
    assert level_for_temp(41, cfg) == "extreme"


def test_rules(cfg):
    assert rules_for("extreme", cfg)["new_missions"] is False
    assert rules_for("dangerous", cfg)["paused_hours"] == ["12:00", "16:00"]
    assert all(rules_for(level, cfg)["decline_no_penalty"] for level in ("normal", "warm", "dangerous", "extreme"))


def test_offline_fallback_without_flag(client):
    r = client.get(f"{API}/heat", params={"area": "bab-souika"}).json()
    assert r["source"] == "offline" and r["level"] == "normal"


def _morning_mission(client):
    return client.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]


def test_admin_override_extreme_pauses_missions_and_resumes(client, db):
    mid = _morning_mission(client)
    r = client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "extreme"}).json()
    assert r["changed"] and r["level"] == "extreme"
    assert mid in r["affected_missions"] and "w-am-salah" in r["affected_workers"]
    assert db.get(Mission, mid).status == "paused"
    avail = client.get(f"{API}/workers/w-am-salah/missions/available").json()
    assert avail["missions"] == [] and avail["heat_level"] == "extreme"
    # accept is refused during extreme heat
    assert client.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"}).status_code == 409
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "normal"})
    db.expire_all()
    assert db.get(Mission, mid).status == "offered"


def test_dangerous_moves_midday_missions(client, db):
    set_local_now(datetime(2026, 12, 15, 11, 0))
    mid = _morning_mission(client)
    m = db.get(Mission, mid)
    # force a window overlapping 12:00-16:00
    m.scheduled_start, m.scheduled_end = datetime(2026, 12, 15, 11, 30), datetime(2026, 12, 15, 13, 30)
    db.commit()
    r = client.post(f"{API}/heat/evaluate", json={"area": "bab-souika", "apparent_temp": 38.5}).json()
    assert r["level"] == "dangerous" and r["changed"] and mid in r["affected_missions"]
    db.expire_all()
    m = db.get(Mission, mid)
    assert m.scheduled_start == datetime(2026, 12, 15, 16, 0)
    assert m.scheduled_end == datetime(2026, 12, 15, 18, 0)


def test_override_wins_over_readings(client):
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "extreme"})
    r = client.post(f"{API}/heat/evaluate", json={"area": "bab-souika", "apparent_temp": 20}).json()
    assert r["level"] == "extreme" and r["changed"] is False


def test_evaluate_requires_temperature(client):
    assert client.post(f"{API}/heat/evaluate", json={"area": "bab-souika"}).status_code == 400


def test_heat_alert_ws_event(client):
    with client.websocket_connect("/api/v1/ws/neighbourhood/bab-souika") as ws:
        assert ws.receive_json()["type"] == "hello"
        client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "extreme"})
        ev = ws.receive_json()
        assert ev["type"] == "heat_alert" and ev["level"] == "extreme"
