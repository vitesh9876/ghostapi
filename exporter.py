import io,zipfile
from engine import PROVIDERS
def package(provider):
 p=PROVIDERS[provider]; buf=io.BytesIO()
 client=f'''import requests\nURL = {p['url']!r}\ndef search(query):\n    if not isinstance(query,str) or not 1 <= len(query.strip()) <= 200: raise ValueError("Invalid query")\n    r=requests.get(URL,params={{{p['param']!r}:query}},headers={{"User-Agent":"GhostAPI-Export/1.0","Accept":"application/json"}},timeout=12,allow_redirects=False)\n    if r.status_code != 200: raise RuntimeError(f"Upstream HTTP {{r.status_code}}")\n    data=r.json()\n    if not isinstance(data,dict) or not isinstance(data.get({p['items']!r}),list): raise ValueError("Unexpected schema")\n    return data\n'''
 handler='''import json\nfrom client import search\ndef handler(event, context):\n    try:\n        q=(event.get("queryStringParameters") or {}).get("q", "")\n        body=json.dumps(search(q))\n        if len(body.encode())>5000000: return {"statusCode":413,"body":"Response too large"}\n        return {"statusCode":200,"headers":{"Content-Type":"application/json"},"body":body}\n    except ValueError: return {"statusCode":400,"body":"Invalid query or upstream schema"}\n    except Exception: return {"statusCode":502,"body":"Upstream unavailable"}\n'''
 sam='''AWSTemplateFormatVersion: '2010-09-09'\nTransform: AWS::Serverless-2016-10-31\nResources:\n  Search:\n    Type: AWS::Serverless::Function\n    Properties:\n      Runtime: python3.12\n      Handler: handler.handler\n      CodeUri: .\n      Timeout: 20\n      Events:\n        SearchApi:\n          Type: Api\n          Properties:\n            Path: /search\n            Method: get\n            Auth:\n              Authorizer: AWS_IAM\n'''
 webapp='''from flask import Flask,request,jsonify
from client import search
app=Flask(__name__)
@app.get("/")
def home():
    return app.send_static_file("index.html")
@app.get("/search")
def run():
    try: return jsonify(search(request.args.get("q","")))
    except ValueError: return jsonify(error="Invalid query or schema"),400
    except Exception: return jsonify(error="Upstream unavailable"),502
if __name__=="__main__": app.run(port=8000)
'''
 html='''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>GhostAPI generated app</title><style>body{font:16px system-ui;max-width:800px;margin:40px auto;padding:20px;background:#101118;color:#eee}input,button{font:inherit;padding:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Generated search application</h1><form><input name="q" required maxlength="200" placeholder="Search"><button>Search</button></form><pre aria-live="polite"></pre><script>document.querySelector("form").onsubmit=async e=>{e.preventDefault();const out=document.querySelector("pre");out.textContent="Loading";try{const r=await fetch("/search?"+new URLSearchParams(new FormData(e.target)));out.textContent=JSON.stringify(await r.json(),null,2)}catch{out.textContent="Request failed"}};</script>'''
 with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
  for n,s in {'client.py':client,'app.py':webapp,'static/index.html':html,'handler.py':handler,'template.yaml':sam,'requirements.txt':'requests>=2.32,<3\nFlask>=3,<4\n','README.md':'# GhostAPI export\nStandalone web app: pip install -r requirements.txt then python app.py; open http://localhost:8000. Public documented API template; live verification required. Run sam build then sam deploy --guided with AWS credentials. API uses IAM authentication. Review upstream terms and AWS costs.\n'}.items(): z.writestr(n,s)
 return buf.getvalue()
