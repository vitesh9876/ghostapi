"""A same-origin authentication playground with a fixed, synthetic identity."""
import hmac
import os
import secrets
import time
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, session

portal = Blueprint("portal", __name__, url_prefix="/api/demo")
TEST_OTP = "246810"


@portal.before_request
def guard():
    if not current_app.secret_key:
        return jsonify(error="Demo session signing is unavailable"), 503
    if request.method == "POST":
        token = request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf")
        if (request.headers.get("Sec-Fetch-Site") == "cross-site"
                or not expected or not hmac.compare_digest(expected.encode(), token.encode())):
            return jsonify(error="Refresh the demo session to obtain a CSRF token"), 403


@portal.after_request
def prevent_caching(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@portal.get("/session")
def state():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    stage = session.get("stage", "guest")
    if session.get("expires", 0) < time.time():
        stage = "guest"
    return jsonify(stage=stage, csrf=session["csrf"])


@portal.post("/challenge")
def challenge():
    session.update(stage="challenge", expires=time.time() + 120)
    return jsonify(stage="challenge", testOtp=TEST_OTP)


@portal.post("/verify")
def verify():
    if session.get("stage") != "challenge" or session.get("expires", 0) < time.time():
        return jsonify(error="Start a new demo challenge"), 409
    # Consume this challenge even after an incorrect attempt.
    session.pop("stage", None)
    session.pop("expires", None)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload.get("otp") != TEST_OTP:
        return jsonify(error="Incorrect test code. Start a new challenge."), 400
    session.update(stage="authenticated", expires=time.time() + 600, csrf=secrets.token_urlsafe(32))
    return jsonify(stage="authenticated", csrf=session["csrf"])


@portal.get("/profile")
def profile():
    if session.get("stage") != "authenticated" or session.get("expires", 0) < time.time():
        return jsonify(error="Demo sign-in required"), 401
    return jsonify(name="GhostAPI Demo", workspace="Sandbox", role="Demo viewer")


@portal.post("/logout")
def logout():
    session.clear()
    return jsonify(stage="guest")


def configure_portal(app):
    secret = os.environ.get("GHOSTAPI_SESSION_SECRET")
    on_vercel = bool(os.environ.get("VERCEL"))
    if not secret and on_vercel:
        path = Path(__file__).with_name(".ghostapi-session-key")
        if path.is_file():
            secret = path.read_text(encoding="utf-8").strip()
    if not secret and not on_vercel:
        secret = secrets.token_urlsafe(32)
    app.config.update(
        SECRET_KEY=secret,
        SESSION_COOKIE_NAME="ghostapi_demo",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=on_vercel,
        SESSION_COOKIE_SAMESITE="Strict",
    )
    app.register_blueprint(portal)
