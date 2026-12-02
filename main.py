"""GhostAPI Studio API and same-origin synthetic demo."""
import os

import httpx

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from itsdangerous import BadData, URLSafeTimedSerializer
from starlette.middleware.sessions import SessionMiddleware

from portal import portal, signing_key
from studio import CONTRACTS, FIXTURES, MODES, REVISION, ROOT, adapter_zip, check_contract, read_evidence, save_evidence

app = FastAPI(title="GhostAPI Studio")
secure_cookies = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
secret = signing_key()
app.add_middleware(SessionMiddleware, secret_key=secret, session_cookie="ghostapi_demo",
                   max_age=600, same_site="strict", https_only=secure_cookies)
app.include_router(portal)
assets = ROOT / "frontend-dist"
receipts = URLSafeTimedSerializer(secret, salt="ghostapi-verification/" + REVISION)
receipt_cookie = "ghostapi_evidence"
receipt_duration = 86400


@app.get("/", include_in_schema=False)
def index():
    entry = assets / "index.html"
    if not entry.is_file():
        raise HTTPException(503, "Build the frontend with npm run build")
    return FileResponse(entry, headers={"Cache-Control": "no-cache"})


@app.get("/studio/assets/{filename}", include_in_schema=False)
def studio_asset(filename: str):
    path = assets / "assets" / filename
    if filename in {".", ".."} or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


def uses_receipts():
    return bool(os.getenv("VERCEL") and not os.getenv("GHOSTAPI_DYNAMODB_TABLE"))


def receipt_data(request):
    try:
        return receipts.loads(request.cookies.get(receipt_cookie, ""), max_age=receipt_duration)
    except BadData:
        return {}


def evidence_for(request, endpoint, mode):
    if uses_receipts():
        return receipt_data(request).get(endpoint, {}).get(mode)
    return read_evidence(endpoint, mode)


@app.get("/api/studio/demo")
def demo(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"endpoints": [
        {"id": endpoint, "method": contract["method"], "path": contract["path"],
         "fields": contract["fields"], "auth": contract["auth"],
         "evidence": {mode: evidence_for(request, endpoint, mode) for mode in MODES} if endpoint in FIXTURES else {}}
        for endpoint, contract in CONTRACTS.items()
    ]}


def demo_contract(endpoint):
    if endpoint not in FIXTURES:
        raise HTTPException(501, "No executable contract for this endpoint")
    return CONTRACTS[endpoint]


async def run_live_check(endpoint, contract):
    # Dispatch only fixed synthetic contracts using a private in-process session.
    # This runs the portal's real routes and middleware without a network hop.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://demo.invalid") as client:
        headers = {}
        if endpoint == "login":
            session = await client.get("/api/demo/session")
            denied = await client.post("/api/demo/login")
            if session.status_code != 200 or denied.status_code != 403:
                return denied.status_code, {}, False
            token = session.json().get("csrf")
            if not token:
                return session.status_code, {}, False
            headers["X-CSRF-Token"] = token
        result = await client.request(contract["method"], contract["path"], headers=headers)
        cookie = result.headers.get("Set-Cookie", "").lower()
        cookie_ok = endpoint != "session" or ("httponly" in cookie and "samesite=strict" in cookie)
        try:
            payload = result.json()
        except ValueError:
            payload = None
        return result.status_code, payload, cookie_ok


@app.post("/api/studio/verify/{endpoint}/{mode}")
async def verify(endpoint: str, mode: str, request: Request, response: Response):
    contract = demo_contract(endpoint)
    if mode == "sandbox":
        fixture = FIXTURES[endpoint]
        status, body, security_ok = fixture["status"], fixture["body"], True
    elif mode == "live":
        status, body, security_ok = await run_live_check(endpoint, contract)
    else:
        raise HTTPException(400, "Choose sandbox or live")
    evidence = check_contract(endpoint, status, body)
    evidence["passed"] = evidence["passed"] and security_ok
    response.headers["Cache-Control"] = "no-store"
    if uses_receipts():
        recorded = receipt_data(request)
        recorded.setdefault(endpoint, {})[mode] = evidence
        response.set_cookie(receipt_cookie, receipts.dumps(recorded), max_age=receipt_duration,
                            secure=secure_cookies, httponly=True, samesite="strict")
    else:
        await run_in_threadpool(save_evidence, endpoint, mode, evidence)
    return evidence


@app.get("/api/studio/fixtures/{endpoint}")
def fixture_response(endpoint: str, request: Request, response: Response):
    demo_contract(endpoint)
    if not (evidence_for(request, endpoint, "sandbox") or {}).get("passed"):
        raise HTTPException(501, "Run sandbox verification first")
    response.headers["Cache-Control"] = "no-store"
    return FIXTURES[endpoint]


@app.get("/api/studio/adapter")
def export_adapter(request: Request):
    verified = [endpoint for endpoint in FIXTURES if (evidence_for(request, endpoint, "sandbox") or {}).get("passed")]
    if not verified:
        raise HTTPException(501, "Run at least one sandbox verification before exporting")
    return Response(adapter_zip(verified), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="ghostapi-adapter.zip"', "Cache-Control": "no-store"})
