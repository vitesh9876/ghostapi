"""Verification and adapter export for the bundled synthetic integration."""
import io
import json
import os
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTRACTS = {
    "session": {"method": "GET", "path": "/api/demo/session", "fields": ["stage", "csrf"], "auth": ["Session cookie"], "status": 200},
    "login": {"method": "POST", "path": "/api/demo/login", "fields": ["stage", "workspace"], "auth": ["Session cookie", "CSRF header"], "status": 200},
    "records": {"method": "GET", "path": "/api/demo/records", "fields": ["records"], "auth": [], "status": 200},
    "submit": {"method": "POST", "path": "/api/demo/submit", "fields": [], "auth": ["Session cookie", "CSRF header"], "status": None},
}
FIXTURES = json.loads((ROOT / "fixtures" / "studio.json").read_text())
REVISION = "demo-v1"
MODES = ("sandbox", "live")


def database():
    default = "/tmp/ghostapi-verification.sqlite3" if os.getenv("VERCEL") else str(ROOT / "ghostapi-verification.sqlite3")
    return sqlite3.connect(os.getenv("GHOSTAPI_SQLITE_PATH", default))


def table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["GHOSTAPI_DYNAMODB_TABLE"])


def evidence_key(endpoint, mode):
    return f"{REVISION}/{mode}/{endpoint}"


def read_evidence(endpoint, mode):
    key = evidence_key(endpoint, mode)
    if os.getenv("GHOSTAPI_DYNAMODB_TABLE"):
        item = table().get_item(Key={"id": key}, ConsistentRead=True).get("Item")
        return json.loads(item["evidence"]) if item else None
    with closing(database()) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, details TEXT NOT NULL)")
        row = connection.execute("SELECT details FROM evidence WHERE id = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def save_evidence(endpoint, mode, details):
    key = evidence_key(endpoint, mode)
    encoded = json.dumps(details)
    if os.getenv("GHOSTAPI_DYNAMODB_TABLE"):
        table().put_item(Item={"id": key, "evidence": encoded})
        return
    with closing(database()) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, details TEXT NOT NULL)")
        connection.execute("INSERT OR REPLACE INTO evidence VALUES (?, ?)", (key, encoded))


def check_contract(endpoint, status, payload):
    contract = CONTRACTS[endpoint]
    fields = contract["fields"]
    present = [key for key in fields if isinstance(payload, dict) and key in payload]
    passed = status == contract["status"] and present == fields
    if passed and endpoint == "records":
        records = payload["records"]
        passed = isinstance(records, list) and all(
            isinstance(record, dict) and all(isinstance(record.get(key), str) for key in ("id", "title", "status"))
            for record in records
        )
    elif passed and endpoint == "session":
        passed = payload["stage"] == "guest" and isinstance(payload["csrf"], str) and bool(payload["csrf"])
    elif passed and endpoint == "login":
        passed = payload["stage"] == "authenticated" and isinstance(payload["workspace"], str)
    return {
        "passed": passed,
        "status": status,
        "fields": present,
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def adapter_zip(verified):
    contracts = {key: CONTRACTS[key] for key in verified}
    fixtures = {key: FIXTURES[key]["body"] for key in verified}
    module = f"""\
import requests

CONTRACTS = {contracts!r}
FIXTURES = {fixtures!r}
LIVE_RECORDS = "https://ghostapi-gamma.vercel.app/api/demo/records"


class EndpointUnavailable(Exception):
    status_code = 501


def call(endpoint, mode="sandbox"):
    if endpoint not in CONTRACTS:
        raise EndpointUnavailable("No verified offline contract for this endpoint")
    if mode == "sandbox":
        from copy import deepcopy
        return deepcopy(FIXTURES[endpoint])
    if mode != "live":
        raise ValueError("Use sandbox or live")
    if endpoint != "records":
        raise EndpointUnavailable("Live adapter access is limited to synthetic records")
    response = requests.get(LIVE_RECORDS, timeout=8, allow_redirects=False)
    if response.status_code != 200:
        raise ValueError("Demo portal returned an unexpected status")
    data = response.json()
    if not isinstance(data, dict) or "records" not in data:
        raise ValueError("Demo portal response schema changed")
    return data
"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("ghostapi_adapter.py", module)
        bundle.writestr("requirements.txt", "requests>=2.32,<3\n")
        bundle.writestr("README.md", "# GhostAPI demo adapter\n\n"
                        "Install the requirements, then import call from ghostapi_adapter.\n"
                        "Use call('records') for offline data and call('records', 'live') for the hosted synthetic demo. "
                        "Sandbox export includes endpoints that passed fixture verification. "
                        "Unsupported operations raise EndpointUnavailable with status_code 501.\n")
    return buffer.getvalue()
