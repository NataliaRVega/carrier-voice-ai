import pytest

@pytest.fixture(autouse=True)
def isolated_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("CARRIER_DB_PATH", str(tmp_path / "sandbox.sqlite3"))
    monkeypatch.setenv("CARRIER_ALLOW_LOCAL_CALL_ID", "1")
    monkeypatch.setenv("TMS_MODE", "mock")
