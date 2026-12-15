import time

import pytest

from app.security import QRError, issue_token, verify_token

API = "/api/v1"


def test_issue_and_verify():
    t = issue_token("bag", "bag-1", 60, "s", now=1000)
    assert t["exp"] == 1060
    assert verify_token(t["token"], "s", now=1059)["id"] == "bag-1"


def test_expired_after_60s():
    t = issue_token("bag", "bag-1", 60, "s", now=1000)
    with pytest.raises(QRError) as e:
        verify_token(t["token"], "s", now=1061)
    assert e.value.code == "expired"


def test_bad_signature_and_format():
    t = issue_token("bag", "bag-1", 60, "s")
    with pytest.raises(QRError) as e:
        verify_token(t["token"], "other-secret")
    assert e.value.code == "bad_signature"
    body, sig = t["token"].split(".")
    with pytest.raises(QRError):
        verify_token(body[:-2] + "AA." + sig, "s")
    with pytest.raises(QRError) as e:
        verify_token("garbage", "s")
    assert e.value.code == "bad_format"


def test_api_validate_expired_token_is_410(client, monkeypatch):
    r = client.post(f"{API}/qr/issue", json={"subject_type": "bag", "subject_id": "bag-yasmine"})
    tok = r.json()["qr_token"]
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 61)
    r = client.post(f"{API}/qr/validate", json={"token": tok, "scanner_worker_id": "w-am-salah"})
    assert r.status_code == 410
    assert r.json()["detail"]["error"] == "qr_expired"


def test_api_validate_ok_returns_bag(client):
    tok = client.post(f"{API}/qr/issue", json={"subject_type": "bag", "subject_id": "bag-yasmine"}).json()["qr_token"]
    r = client.post(f"{API}/qr/validate", json={"token": tok, "scanner_worker_id": "w-am-salah"})
    assert r.status_code == 200
    assert r.json()["bag"]["items"] == {"pet": 2, "can": 1}


def test_api_validate_tampered_is_401(client):
    tok = client.post(f"{API}/qr/issue", json={"subject_type": "bag", "subject_id": "bag-yasmine"}).json()["qr_token"]
    r = client.post(f"{API}/qr/validate", json={"token": tok[:-3] + "xyz", "scanner_worker_id": "w-am-salah"})
    assert r.status_code == 401
