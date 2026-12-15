"""End-to-end flows through the real API (no mock)."""
API = "/api/v1"


def test_citizen_flow_scan_sort_bag_qr_confirm(client):
    c = client.post(f"{API}/citizens", json={"display_name": "Test", "age_band": "adult",
                                             "neighbourhood_id": "bab-souika"}).json()
    with client.websocket_connect("/ws/neighbourhood/bab-souika") as ws:
        ws.receive_json()  # hello
        s = client.post(f"{API}/scans", json={"citizen_id": c["citizen_id"], "material": "can", "confidence": 0.9,
                                              "image_phash": "abc"}).json()
        assert s["status"] == "ok" and s["pollueur"]["type"] == "canetor"
        ev = ws.receive_json()
        assert ev == {"type": "pollueur_spawned", "scan_id": s["scan_id"], "pollueur": "canetor", "level": 1}
        r = client.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "can", "time_ms": 1200}).json()
        assert r["correct"] is True and r["points_pending"] == 10
        b = client.post(f"{API}/bags", json={"citizen_id": c["citizen_id"], "scan_ids": [s["scan_id"]],
                                             "handover_type": "pickup", "lat": 36.805, "lon": 10.169}).json()
        assert b["expected_points"] == 15 and b["qr_token"]
        assert client.get(f"{API}/citizens/{c['citizen_id']}").json()["points_pending"] == 15
        v = client.post(f"{API}/qr/validate", json={"token": b["qr_token"], "scanner_worker_id": "w-am-salah"})
        assert v.status_code == 200 and v.json()["bag"]["items"] == {"can": 1}
        done = client.post(f"{API}/bags/{b['bag_id']}/confirm", json={"worker_id": "w-am-salah",
                                                                      "quality_ok": True}).json()
        assert done["points_credited"] == 18  # 10 * 1.5 * 1.2
        types = [ws.receive_json()["type"] for _ in range(4)]
        assert types == ["bag_collected", "street_progress", "boss_progress", "worker_hero"]
    me = client.get(f"{API}/citizens/{c['citizen_id']}").json()
    assert me["points"] == 18 and me["points_pending"] == 0
    assert client.post(f"{API}/bags/{b['bag_id']}/confirm", json={"worker_id": "w-am-salah"}).status_code == 409
    nb = client.get(f"{API}/neighbourhoods/bab-souika").json()
    assert nb["progress_pct"] == 37 and "Am Salah" in nb["heroes"]


def test_wrong_bin_gives_no_points(client):
    s = client.post(f"{API}/scans", json={"citizen_id": "cit-yasmine", "material": "glass", "confidence": 0.8}).json()
    r = client.post(f"{API}/scans/{s['scan_id']}/sort", json={"chosen_bin": "pet", "time_ms": 3000}).json()
    assert r["correct"] is False and r["points_pending"] == 0 and r["tip_key"] == "tip_glass_wrong_bin_pet"


def test_mission_lifecycle_payment_split_and_funds(client):
    m = client.post(f"{API}/admin/demo/step/morning").json()["mission"]
    mid = m["mission_id"]
    assert client.post(f"{API}/missions/{mid}/accept", json={"worker_id": "w-am-salah"}).json()["ok"]
    st = client.post(f"{API}/missions/{mid}/start", json={"lat": 36.8, "lon": 10.17}).json()
    assert st["gps_stored"] is False  # Am Salah has no GPS consent
    assert client.post(f"{API}/missions/{mid}/complete").status_code == 409  # no weighings yet
    for mat, kg in {"pet": 8.4, "can": 2.0, "cardboard": 5.0}.items():
        client.post(f"{API}/missions/{mid}/weigh", json={"material": mat, "kg": kg, "weighed_by": "partner"})
    out = client.post(f"{API}/missions/{mid}/complete").json()
    q = out["quote"]
    assert q["kind"] == "final"
    assert round(q["worker_share"] + q["social"] + q["equipment"] + q["platform"], 3) == q["total"]
    assert abs(q["worker_share"] - q["total"] * 0.8) < 0.002
    assert out["payment"]["amount"] == q["worker_share"]
    assert len(out["bags_credited"]) == 14
    hist = client.get(f"{API}/workers/w-am-salah/history").json()
    assert any(r["mission_id"] == mid for r in hist["missions"])
    csv = client.get(f"{API}/workers/w-am-salah/history", params={"format": "csv"})
    assert csv.headers["content-type"].startswith("text/csv") and mid in csv.text
    audit = client.get(f"{API}/admin/audit").json()
    actions = {a["action"] for a in audit}
    assert {"price_quote_final", "payment_created", "fund_entries"} <= actions


def test_decline_never_penalises(client):
    mid = client.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]
    r = client.post(f"{API}/missions/{mid}/decline", json={"worker_id": "w-am-salah"}).json()
    assert r == {"ok": True, "penalty": 0, "mission_id": mid}
    w = client.get(f"{API}/workers/w-am-salah").json()
    assert w["level"] == 1


def test_contest_and_admin_decision(client):
    mid = client.post(f"{API}/admin/demo/step/morning").json()["mission"]["mission_id"]
    c = client.post(f"{API}/missions/{mid}/contest", json={"reason_text": "too low"}).json()
    assert c["status"] == "open"
    assert client.get(f"{API}/admin/n8n-events").json()[0]["event"] == "contest_opened"
    r = client.post(f"{API}/admin/contests/{c['contest_id']}", json={"decision": "accepted", "note": "ok",
                                                                     "adjusted_kg": {"pet": 20}}).json()
    assert r["status"] == "accepted" and r["adjustment"]["new_total"] > 0
    assert client.post(f"{API}/admin/contests/{c['contest_id']}", json={"decision": "rejected"}).status_code == 409


def test_unwell_and_shade(client):
    r = client.post(f"{API}/workers/w-karim/unwell", json={"area": "bab-souika", "severity": "severe"}).json()
    assert r["contact_alerted"] is True and r["call_190"] is True and len(r["shade"]) == 3
    assert r["shade"][0]["minutes"] >= 1
    sms = {m["kind"]: m for m in client.get(f"{API}/admin/sms-outbox").json()}
    assert "190" in sms["unwell_contact"]["text"] and "+216" not in sms["unwell_contact"]["to"]
    assert "supervisor_unwell" in sms and r["supervisor_alerted"] is True  # Part A4, works without n8n
    z = client.get(f"{API}/shade-zones/nearest", params={"lat": 36.8046, "lon": 10.1690}).json()["zones"]
    assert [x["distance_m"] for x in z] == sorted(x["distance_m"] for x in z)
    assert client.get(f"{API}/shade-zones/nearest").status_code == 400


def test_collab_endpoints(client):
    s = client.get(f"{API}/collab/partner-recycler-todo/supply").json()
    assert s["total_kg"] > 0 and "pet" in s["by_material"] and s["workers_covered_by_social_fund"] >= 1
    t = client.get(f"{API}/collab/partner-recycler-todo/traceability").json()["rows"]
    assert t and all(r["collector"].startswith("C-") for r in t)
    csv = client.get(f"{API}/collab/partner-recycler-todo/esg-report.csv")
    assert csv.status_code == 200 and csv.text.startswith("partner,month,material")


def test_openapi_lists_every_spec_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/citizens", "/scans", "/scans/{scan_id}/sort", "/bags", "/neighbourhoods/{nb_id}",
              "/citizens/{citizen_id}", "/qr/issue", "/qr/validate", "/workers/{worker_id}/missions/available",
              "/missions/{mission_id}/accept", "/missions/{mission_id}/decline", "/missions/{mission_id}/start",
              "/missions/{mission_id}/weigh", "/missions/{mission_id}/complete", "/missions/{mission_id}/price",
              "/missions/{mission_id}/contest", "/workers/{worker_id}/availability", "/workers/{worker_id}/unwell",
              "/shade-zones/nearest", "/heat", "/workers/{worker_id}/history", "/collab/{partner_id}/supply",
              "/collab/{partner_id}/traceability", "/collab/{partner_id}/esg-report.csv", "/dispatch/run",
              "/heat/evaluate", "/admin/heat", "/admin/contests/{contest_id}", "/admin/demo/reset",
              "/admin/demo/step/{name}", "/vision/classify"]:
        assert f"/api/v1{p}" in paths, p
