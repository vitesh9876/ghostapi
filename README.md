# GhostAPI

Turn browser network traffic into reliable backend integrations.

GhostAPI is a developer workspace for inspecting browser captures, understanding authentication dependencies, and verifying API contracts. The included demo uses a synthetic legal-records portal.

## Run locally

```sh
npm ci
npm run build
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Open [GhostAPI Studio](http://localhost:8000). FastAPI serves the React and Tailwind frontend and the [OpenAPI reference](http://localhost:8000/docs).

## Interview demo

1. Load the built-in demo. Inspect `POST /api/demo/login` to see the session cookie and CSRF requirements.
2. Select **Sandbox** and **Verify demo** to check the bundled offline fixtures. Open the records fixture and download the Python adapter.
3. Switch to **Live demo** and verify again. These checks exercise the actual synthetic portal and its session middleware in-process. Verification of login includes a request without the CSRF header and a request with a token obtained from a fresh synthetic session.
4. Select `POST /api/demo/submit`. It has no executable contract. Its verification and fixture API routes return HTTP 501.
5. Export a sanitized HAR from the Chrome or Edge Network panel and choose **Import network capture**. Observe methods, redacted route patterns, deduplicated requests, response codes, and cookie or CSRF indicators. The file is processed in browser memory. Captures produce observations and remain pending.

The adapter uses `requests` for the hosted synthetic records endpoint and loads bundled fixture data offline. Authentication fixtures contain placeholders. Arbitrary HAR destinations, cookies, tokens, or request bodies are never replayed or copied to an adapter.

## Storage and deployment

- **Local** uses SQLite for evidence from the fixed synthetic contracts. Override `GHOSTAPI_SQLITE_PATH` to point at a writable database location. Set `GHOSTAPI_SESSION_SECRET` for a stable signing key across local restarts.
- **Vercel** uses the repo's FastAPI entrypoint and Vite build. It stores demo verification evidence in a signed, HTTP-only browser cookie unless DynamoDB is configured. Set a private `GHOSTAPI_SESSION_SECRET` for signing across deployments. The build supplies a deployment-specific key when the environment override is absent.
- **AWS** includes a SAM template for API Gateway HTTP API, Lambda, and a DynamoDB evidence registry. The included function role grants only GetItem and PutItem on that table. Build the frontend before packaging. Supply a private `SessionSecret` parameter of at least 32 characters from your deployment environment.

```sh
npm ci
npm run build
sam validate --lint
sam build
sam deploy --guided
```

AWS deployment requires an AWS account and can incur charges.

## Tests

```sh
npm test
npm run build
python -m pytest -q
```

GitHub Actions runs both suites and checks the production frontend build on pushes and pull requests.
