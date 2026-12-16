"""The jury demo must work at ANY hour (decision #43): the 'morning' step sets the demo clock to 07:30.

The real local time is frozen with set_local_now() (19:12 = after the last window, 13:00 = midday), then the whole
demo runs: morning -> Rafiq tools offer / price / accept -> collect -> heat_extreme -> unwell -> boss_win -> reset.
"""
from datetime import datetime, time

import pytest

from app.config import get_settings
from app.services import clock

API = "/api/v1"


def tool(client, name, **kw):
    return client.post(f"{API}/rafiq/tools/{name}", json=kw).json()


@pytest.mark.parametrize("real", ["19:12", "13:00"])
def test_full_demo_at_any_real_hour(client, real):
    h, m = map(int, real.split(":"))
    clock.set_local_now(datetime(2026, 12, 15, h, m))
    assert client.get("/health").json()["demo_clock"] is None

    mo = client.post(f"{API}/admin/demo/step/morning").json()
    assert mo["demo_clock"] == "07:30" and mo["heat_level"] == "normal"
    mission = mo["mission"]
    assert mission["worker_id"] == "w-am-salah" and mission["homes"] == 14
    assert mission["scheduled_start"].startswith("2026-12-15T07:30")  # today, at the demo clock, not tomorrow
    assert client.get("/health").json()["demo_clock"] == "07:30"

    ms = tool(client, "list_available_missions", worker_id="w-am-salah")["missions"]
    assert [x["mission_id"] for x in ms] == [mission["mission_id"]] and ms[0]["homes"] == 14
    assert ms[0]["window"].startswith("07:30")
    assert tool(client, "get_price_breakdown", mission_id=ms[0]["mission_id"])["total"] == ms[0]["total_tnd"]
    assert tool(client, "accept_mission", mission_id=ms[0]["mission_id"], worker_id="w-am-salah")["ok"]

    c = client.post(f"{API}/admin/demo/step/collect").json()
    assert c["qr_validated"] and c["progress_pct"] == 37
    he = client.post(f"{API}/admin/demo/step/heat_extreme").json()
    assert he["level"] == "extreme" and mission["mission_id"] in he["affected_missions"]
    assert tool(client, "list_available_missions", worker_id="w-am-salah")["missions"] == []
    assert client.post(f"{API}/admin/demo/step/unwell").json()["contact_alerted"]
    assert client.post(f"{API}/admin/demo/step/boss_win").json()["defeated"]

    client.post(f"{API}/admin/demo/step/reset")
    assert client.get("/health").json()["demo_clock"] is None  # reset clears the runtime demo clock

    clock.set_local_now(datetime(2026, 12, 15, h, m))  # reset went back to the real clock (the test pins it again)
    again = client.post(f"{API}/admin/demo/step/morning").json()  # morning can be re-run after a reset
    assert again["mission"]["homes"] == 14 and again["mission"]["scheduled_start"].startswith("2026-12-15T07:30")


def test_morning_twice_keeps_the_same_offer(client):
    clock.set_local_now(datetime(2026, 12, 15, 19, 12))
    a = client.post(f"{API}/admin/demo/step/morning").json()["mission"]
    b = client.post(f"{API}/admin/demo/step/morning").json()["mission"]
    assert a["mission_id"] == b["mission_id"] and b["homes"] == 14


def test_without_demo_clock_late_dispatch_goes_to_tomorrow(client, cfg):
    """Real time 19:12 and no demo clock: the next window is tomorrow 06:00 (why the morning step sets 07:30)."""
    clock.set_local_now(datetime(2026, 12, 15, 19, 12))
    r = client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()
    assert r["missions_created"][0]["window"] == "06:00-09:00"
    assert clock.local_now(cfg) == datetime(2026, 12, 15, 19, 12)


def test_demo_clock_from_env(client, cfg, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_clock", "13:00")
    clock.set_local_now(datetime(2026, 12, 15, 19, 12))
    assert clock.local_now(cfg) == datetime(2026, 12, 15, 13, 0)
    r = client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()
    assert r["missions_created"][0]["window"] == "16:30-19:00"  # 13:00 -> next window today
    mo = client.post(f"{API}/admin/demo/step/morning").json()
    assert mo["demo_clock"] == "13:00"  # an explicit DEMO_CLOCK in .env wins over the 07:30 default


def test_demo_clock_parsing():
    assert clock.parse_demo_clock("07:30") == time(7, 30)
    assert clock.parse_demo_clock(" 7:05 ") == time(7, 5)
    assert clock.parse_demo_clock("") is None and clock.parse_demo_clock(None) is None
    assert clock.parse_demo_clock("25:00") is None and clock.parse_demo_clock("morning") is None


def test_dangerous_heat_at_demo_clock_13h(client, cfg):
    """Heat rules use the demo clock too: at 13:00 with 'dangerous', no window overlapping 12-16 is offered."""
    clock.set_local_now(datetime(2026, 12, 15, 9, 0))
    clock.set_demo_clock("13:00")
    client.post(f"{API}/admin/heat", json={"area": "bab-souika", "level": "dangerous"})
    r = client.post(f"{API}/dispatch/run", json={"neighbourhood_id": "bab-souika"}).json()
    assert r["missions_created"][0]["window"] == "16:30-19:00"


def test_open_meteo_uses_hour_of_demo_clock(monkeypatch):
    from app.services import heat

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"current": {"apparent_temperature": 20.0},
                    "hourly": {"time": [f"2026-12-15T{h:02d}:00" for h in range(24)],
                               "apparent_temperature": [float(h) for h in range(24)]}}

    monkeypatch.setattr(heat.httpx, "get", lambda *a, **k: R())
    clock.set_demo_clock(None)
    assert heat.fetch_open_meteo(36.8, 10.17) == 20.0          # real time: current value
    clock.set_demo_clock("13:00")
    assert heat.fetch_open_meteo(36.8, 10.17) == 13.0          # demo clock: forecast for 13:00
    clock.set_demo_clock(None)
