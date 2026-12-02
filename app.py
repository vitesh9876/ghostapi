import io

import requests
from flask import Flask, jsonify, request, send_file, send_from_directory

from engine import PROVIDERS, analyze, normalize, upstream_parameters
from exporter import package
from portal import configure_portal

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
configure_portal(app)


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.post("/api/analyze")
def inspect():
    try:
        return jsonify(endpoints=analyze(request.get_json()))
    except (ValueError, KeyError, TypeError, AttributeError):
        return jsonify(error="Invalid HAR capture"), 400


@app.get("/api/search/<provider>")
def search(provider):
    if provider not in PROVIDERS:
        return jsonify(error="Unsupported provider"), 404
    query = request.args.get("q", "").strip()
    if not 1 <= len(query) <= 200:
        return jsonify(error="Enter a query of 1–200 characters"), 400
    try:
        response = requests.get(
            PROVIDERS[provider]["url"], params=upstream_parameters(provider, query),
            headers={"User-Agent": "GhostAPI-Studio/1.0 (+https://github.com/vitesh9876/ghostapi)",
                     "Accept": "application/json"},
            timeout=8, allow_redirects=False,
        )
        if response.status_code != 200:
            return jsonify(error=f"Upstream returned HTTP {response.status_code}"), 502
        return jsonify(items=normalize(provider, response.json()), mode="live")
    except (requests.RequestException, ValueError):
        return jsonify(error="Upstream unavailable or response schema changed"), 502


@app.get("/api/export/<provider>")
def export(provider):
    if provider not in PROVIDERS:
        return jsonify(error="Unsupported provider"), 404
    title = request.args.get("name", PROVIDERS[provider]["name"]).strip()
    query = request.args.get("q", "").strip()
    if not 1 <= len(title) <= 80 or len(query) > 200:
        return jsonify(error="Enter an application name of 1–80 characters and a query of up to 200"), 400
    return send_file(io.BytesIO(package(provider, title, query)), mimetype="application/zip",
                     as_attachment=True, download_name=f"ghost-{provider}.zip")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
