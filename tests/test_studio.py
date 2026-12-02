import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

import main
from lambda_handler import handler
from studio import check_contract


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("GHOSTAPI_DYNAMODB_TABLE", raising=False)
    monkeypatch.setenv("GHOSTAPI_SQLITE_PATH", str(tmp_path / "checks.sqlite3"))
    with TestClient(main.app, base_url="https://studio.invalid") as test_client:
        yield test_client


def test_verification_gate_and_adapter(client):
    initial = client.get("/api/studio/demo").json()["endpoints"]
    assert len(initial) == 4
    assert all(not any(row["evidence"].values()) for row in initial)
    assert client.post("/api/studio/verify/submit/live").status_code == 501
    assert client.post("/api/studio/verify/imported/sandbox").status_code == 501
    assert client.get("/api/studio/fixtures/records").status_code == 501
    assert client.get("/api/studio/adapter").status_code == 501
    assert client.post("/api/studio/verify/records/live").json()["passed"]
    assert client.get("/api/studio/adapter").status_code == 501
    assert client.post("/api/studio/verify/records/sandbox").json()["passed"]
    assert client.get("/api/studio/fixtures/records").json()["body"]["records"][0]["id"] == "DEMO-101"
    with zipfile.ZipFile(io.BytesIO(client.get("/api/studio/adapter").content)) as archive:
        module = {}
        exec(compile(archive.read("ghostapi_adapter.py"), "ghostapi_adapter.py", "exec"), module)
        assert module["call"]("records")["records"][0]["id"] == "DEMO-101"
        with pytest.raises(module["EndpointUnavailable"]) as unavailable:
            module["call"]("submit")
        assert unavailable.value.status_code == 501
    assert client.post("/api/studio/verify/session/invalid").status_code == 400


def test_synthetic_login_and_live_checks(client):
    assert client.post("/api/demo/login").status_code == 403
    session = client.get("/api/demo/session")
    assert "httponly" in session.headers["set-cookie"].lower()
    token = session.json()["csrf"]
    assert client.post("/api/demo/login", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post("/api/demo/login", headers={"X-CSRF-Token": token, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/api/demo/login", headers={"X-CSRF-Token": token}).json()["stage"] == "authenticated"
    assert client.post("/api/demo/login", headers={"X-CSRF-Token": token}).status_code == 403
    for endpoint in ("session", "login", "records"):
        result = client.post(f"/api/studio/verify/{endpoint}/live")
        assert result.json()["passed"], result.text


def test_serverless_evidence_receipts(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert client.post("/api/studio/verify/session/sandbox").json()["passed"]
    assert client.post("/api/studio/verify/records/sandbox").json()["passed"]
    assert client.get("/api/studio/fixtures/session").status_code == 200
    assert client.get("/api/studio/adapter").status_code == 200
    client.cookies.clear()
    client.cookies.set(main.receipt_cookie, "invalid-receipt")
    assert client.get("/api/studio/adapter").status_code == 501


def test_frontend_and_lambda(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "GhostAPI" in page.text
    assert client.get("/legacy").status_code == 404
    result = handler({
        "version": "2.0", "routeKey": "$default", "rawPath": "/api/demo/records",
        "rawQueryString": "", "headers": {"host": "api.example.com"},
        "requestContext": {"http": {"method": "GET", "path": "/api/demo/records", "sourceIp": "127.0.0.1"}},
        "isBase64Encoded": False,
    }, None)
    body = base64.b64decode(result["body"]) if result["isBase64Encoded"] else result["body"]
    assert result["statusCode"] == 200
    assert json.loads(body)["records"][0]["id"] == "DEMO-101"


def test_contract_mismatch_is_not_verified():
    assert not check_contract("records", 502, {"records": []})["passed"]
    assert not check_contract("records", 200, {"unexpected": []})["passed"]
    assert not check_contract("records", 200, {"records": "bad"})["passed"]
