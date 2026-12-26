from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from carrier_sales.api.app import app

TOKEN = "test-only-token-not-for-deployment"

@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("CARRIER_SALES_API_TOKEN", TOKEN)
    monkeypatch.delenv("CARRIER_ALLOW_LOCAL_CALL_ID", raising=False)
    return TestClient(app)

def call(api, session, endpoint, **payload):
    return api.post(endpoint, json={"call_id": session, **payload}, headers={
        "Authorization": f"Bearer {TOKEN}", "X-Conversation-ID": session})

def prepare(api, session):
    assert call(api, session, "/verify-carrier", mc_number="123456").status_code == 200
    assert call(api, session, "/send-otp", destination="test@example.com").status_code == 200
    assert call(api, session, "/verify-otp", code="123456").json()["verified"]
    assert call(api, session, "/search-loads", origin="Chicago", destination="Dallas").status_code == 200

def ready(api, session):
    prepare(api, session)
    assert call(api, session, "/select-load", load_id="LOAD-001").status_code == 200
    assert call(api, session, "/negotiate-rate", carrier_offer="1700.25").json()["decision"] == "ACCEPT"

def test_token_fail_closed(api, monkeypatch):
    monkeypatch.delenv("CARRIER_SALES_API_TOKEN")
    assert call(api, "a", "/verify-carrier", mc_number="123456").status_code == 503

def test_conversation_bound_to_header(api):
    r=api.post("/verify-carrier", json={"call_id":"other","mc_number":"123456"},
               headers={"Authorization":f"Bearer {TOKEN}","X-Conversation-ID":"mine"})
    assert r.status_code == 403

def test_missing_header(api):
    assert api.post("/verify-carrier", json={"call_id":"a","mc_number":"123456"},
                    headers={"Authorization":f"Bearer {TOKEN}"}).status_code == 403

def test_otp_requires_send_and_limits_attempts(api):
    call(api,"a","/verify-carrier",mc_number="123456")
    assert call(api,"a","/verify-otp",code="123456").status_code == 409
    assert call(api,"a","/send-otp",destination="test@example.com").status_code == 200
    for _ in range(3):
        assert not call(api,"a","/verify-otp",code="000000").json()["verified"]
    assert call(api,"a","/verify-otp",code="123456").status_code == 429

def test_otp_expiration(api, monkeypatch):
    call(api,"a","/verify-carrier",mc_number="123456")
    monkeypatch.setattr("carrier_sales.api.app.time.time", lambda: 1000)
    call(api,"a","/send-otp",destination="test@example.com")
    monkeypatch.setattr("carrier_sales.api.app.time.time", lambda: 1400)
    assert call(api,"a","/verify-otp",code="123456").status_code == 409

def test_only_offered_loads(api):
    prepare(api,"a")
    assert call(api,"a","/select-load",load_id="LOAD-002").status_code == 409

@pytest.mark.parametrize("value", ["-1","0","1.001","NaN","Infinity"])
def test_bad_money(api,value):
    assert call(api,"a","/negotiate-rate",carrier_offer=value).status_code == 422

def test_booking_confirmation_strict(api):
    ready(api,"a")
    assert call(api,"a","/book-load",carrier_confirmed="true").status_code == 422
    assert not call(api,"a","/book-load",carrier_confirmed=False).json()["success"]

def test_persistence_and_concurrent_replay(api):
    ready(api,"a")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _: call(api,"a","/book-load",carrier_confirmed=True).json(), range(2)))
    assert all(r["success"] for r in results)
    assert results[0]["booking_id"] == results[1]["booking_id"]
    assert sum(r["reason"] == "IDEMPOTENT_REPLAY" for r in results) == 1
    with TestClient(app) as fresh:
        assert call(fresh,"a","/book-load",carrier_confirmed=True).json()["reason"] == "IDEMPOTENT_REPLAY"

def test_two_sessions_cannot_reserve_same_load(api):
    ready(api,"a")
    ready(api,"b")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda s:call(api,s,"/book-load",carrier_confirmed=True),["a","b"]))
    assert sorted(r.status_code for r in results) == [200,409]

def test_legacy_mode_blocked(api,monkeypatch):
    monkeypatch.setenv("TMS_MODE","legacy_tcp")
    assert call(api,"a","/verify-carrier",mc_number="123456").status_code == 503
