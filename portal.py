"""Same-origin portal for the built-in synthetic contracts."""
import hmac
import os
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response

portal = APIRouter(prefix="/api/demo")


def signing_key():
    key = os.getenv("GHOSTAPI_SESSION_SECRET")
    if key:
        return key
    path = Path(__file__).with_name(".ghostapi-session-key")
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    return secrets.token_urlsafe(48)


@portal.get("/session")
def session(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if "csrf" not in request.session:
        request.session["csrf"] = secrets.token_urlsafe(32)
    return {"stage": request.session.get("stage", "guest"), "csrf": request.session["csrf"]}


@portal.post("/login")
def login(request: Request, response: Response):
    token = request.headers.get("X-CSRF-Token", "")
    expected = request.session.get("csrf")
    if request.headers.get("Sec-Fetch-Site") == "cross-site" or not expected or not hmac.compare_digest(expected.encode(), token.encode()):
        raise HTTPException(403, "Synthetic login requires a demo session and its CSRF token")
    request.session.update(stage="authenticated", csrf=secrets.token_urlsafe(32))
    response.headers["Cache-Control"] = "no-store"
    return {"stage": "authenticated", "workspace": "Synthetic portal"}


@portal.get("/records")
def records():
    return {"records": [
        {"id": "DEMO-101", "title": "Sample case index", "status": "open"},
        {"id": "DEMO-102", "title": "Sample evidence register", "status": "closed"},
    ]}
