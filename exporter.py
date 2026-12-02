import io
import json
import zipfile
from pathlib import Path

from engine import PROVIDERS

ROOT = Path(__file__).resolve().parent

CLIENT = '''import requests

from engine import PROVIDERS, normalize, upstream_parameters

PROVIDER = {provider!r}


class InvalidQuery(ValueError):
    pass


def search(query):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
        raise InvalidQuery("Enter a query of 1–200 characters")
    response = requests.get(
        PROVIDERS[PROVIDER]["url"], params=upstream_parameters(PROVIDER, query.strip()),
        headers={{"User-Agent": "GhostAPI-Export/1.0 (+https://github.com/vitesh9876/ghostapi)",
                  "Accept": "application/json"}},
        timeout=8, allow_redirects=False,
    )
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("Unexpected upstream response")
    return normalize(PROVIDER, response.json())
'''

HANDLER = '''import json
import requests

from client import InvalidQuery, search


def handler(event, context):
    query = (event.get("queryStringParameters") or {}).get("q", "")
    try:
        payload, status = {"items": search(query)}, 200
    except InvalidQuery as exc:
        payload, status = {"error": str(exc)}, 400
    except (requests.RequestException, ValueError):
        payload, status = {"error": "Upstream unavailable or response schema changed"}, 502
    return {"statusCode": status, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(payload)}
'''

SAM = '''AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31
Resources:
  SearchApi:
    Type: AWS::Serverless::Api
    Properties:
      StageName: Prod
      Auth:
        DefaultAuthorizer: AWS_IAM
  Search:
    Type: AWS::Serverless::Function
    Properties:
      Runtime: python3.12
      Handler: handler.handler
      CodeUri: .
      Timeout: 20
      Events:
        Search:
          Type: Api
          Properties:
            RestApiId: !Ref SearchApi
            Path: /search
            Method: get
'''

WEB = '''import json

from flask import Flask, jsonify, request

from handler import handler

app = Flask(__name__)


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/search")
def run():
    response = handler({"queryStringParameters": {"q": request.args.get("q", "")}}, None)
    return jsonify(json.loads(response["body"])), response["statusCode"]


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
'''

HTML = '''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{name}</title>
<style>
body{{font:16px system-ui;max-width:720px;margin:10vh auto;padding:0 20px;background:#10151b;color:#eff5fc}}
input,button{{font:inherit;padding:12px;margin:6px 0;max-width:100%;box-sizing:border-box}}
article{{border-top:1px solid #456;padding:14px 0;overflow-wrap:anywhere}} a{{color:#b7f16e}}
</style>
<h1>{name}</h1><p>Search {provider}.</p>
<form><label for="q">Search query</label><br><input id="q" name="q" value="{query}" required maxlength="200">
<button>Search</button></form><p id="status" role="status"></p><div id="results"></div>
<script>
const statusLine = document.querySelector('#status');
const results = document.querySelector('#results');
let pending;
document.querySelector('form').onsubmit = async event => {{
  event.preventDefault();
  pending?.abort();
  const request = pending = new AbortController();
  results.replaceChildren();
  statusLine.textContent = 'Searching…';
  try {{
    const response = await fetch('/search?' + new URLSearchParams(new FormData(event.target)), {{signal: request.signal}});
    const data = await response.json();
    if (request.signal.aborted) return;
    if (!response.ok) throw new Error(data.error);
    for (const item of data.items) {{
      const row = document.createElement('article');
      const title = document.createElement('strong');
      title.textContent = item.title;
      const description = document.createElement('p');
      description.textContent = item.description;
      row.append(title, description);
      try {{
        const url = new URL(item.url);
        if (url.protocol === 'https:') {{
          const link = document.createElement('a');
          link.href = url.href;
          link.textContent = 'Open source';
          row.append(link);
        }}
      }} catch {{}}
      results.append(row);
    }}
    statusLine.textContent = data.items.length ? data.items.length + ' results' : 'No results';
  }} catch (error) {{
    if (!request.signal.aborted) statusLine.textContent = error.message;
  }}
}};
</script></html>
'''

README = """# GhostAPI standalone export

Run `python -m pip install -r requirements.txt` and `python app.py`, then open
http://127.0.0.1:8000 to use the generated application. It contacts the configured
public provider directly from its Python backend. Google Books optionally uses
`GOOGLE_BOOKS_API_KEY` from the runtime environment.

For AWS, run `sam validate`, `sam build` and `sam deploy --guided` with an
authorized AWS account. The /search endpoint uses AWS IAM authentication and
expects an AWS Signature Version 4 request. Dependency installation, cloud
deployment and upstream availability depend on the destination environment.
"""


def package(provider, title=None, query=""):
    from html import escape

    label = PROVIDERS[provider]["name"]
    buf = io.BytesIO()
    files = {
        "engine.py": (ROOT / "engine.py").read_text(encoding="utf-8"),
        "client.py": CLIENT.format(provider=provider),
        "app.py": WEB,
        "handler.py": HANDLER,
        "template.yaml": SAM,
        "static/index.html": HTML.format(name=escape(title or label), provider=escape(label), query=escape(query)),
        "requirements.txt": "requests>=2.32,<3\nFlask>=3,<4\n",
        "README.md": README,
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buf.getvalue()
