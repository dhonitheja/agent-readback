import pytest

pytest.importorskip("flask")
from examples.healthcare.monitor import create_app

HEADERS = {"X-Readback": "demo"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("READBACK_DEMO_DATABASE", raising=False)
    monkeypatch.delenv("READBACK_TRACE", raising=False)
    return create_app().test_client()


@pytest.mark.parametrize("case,status", [("drop", "failed"), ("offline", "unverified")])
def test_approved_recovery(client, case, status):
    run = client.post("/run/" + case, headers=HEADERS).json
    assert run["status"] == status
    path = "/approve/" + run["id"]
    assert client.post(path).status_code == 403
    result = client.post(path, headers=HEADERS).json
    assert result["status"] == "verified" and result["original"] == status
    assert client.post(path, headers=HEADERS).status_code == 409
    assert client.get("/runs").json["runs"] == [result]


def test_manual_review(client):
    assert client.get("/").status_code == 200
    for case in ["wrong_time", "wrong_practitioner", "duplicate", "ok"]:
        run = client.post("/run/" + case, headers=HEADERS).json
        assert not run["action"]
        assert client.post("/approve/" + run["id"], headers=HEADERS).status_code == 409


@pytest.mark.parametrize("case,status,count", [
    ("refund_ok", "verified", 1),
    ("refund_wrong", "failed", 1),
    ("refund_duplicate", "failed", 2),
    ("refund_missing", "failed", 0),
    ("refund_pending", "unverified", 1),
])
def test_refund_evidence(client, case, status, count):
    run = client.post("/run/" + case, headers=HEADERS).json
    assert run["status"] == status
    assert run["expected"]["amount"] == 2500
    assert len(run["observed"]["created"]) == count
    assert client.post("/approve/" + run["id"], headers=HEADERS).status_code == 409


def test_history_keeps_original_evidence(client):
    run = client.post("/run/drop", headers=HEADERS).json
    result = client.post("/approve/" + run["id"], headers=HEADERS).json
    assert result["prior"] == run
    assert result["prior"]["observed"]["created"] == []
    assert len(result["observed"]["created"]) == 1
