from flask import Flask,request,jsonify,send_from_directory,send_file
import requests,io
from engine import analyze,normalize,PROVIDERS
from exporter import package
app=Flask(__name__,static_folder='static'); app.config['MAX_CONTENT_LENGTH']=5*1024*1024
@app.get('/')
def index(): return send_from_directory('static','index.html')
@app.post('/api/analyze')
def inspect():
 try: return jsonify(endpoints=analyze(request.get_json()))
 except (ValueError,KeyError,TypeError,AttributeError): return jsonify(error='Invalid HAR capture'),400
@app.get('/api/search/<provider>')
def search(provider):
 if provider not in PROVIDERS: return jsonify(error='Unsupported provider'),404
 q=request.args.get('q','').strip()
 if not q or len(q)>200: return jsonify(error='Enter a query of 1–200 characters'),400
 p=PROVIDERS[provider]
 try:
  r=requests.get(p['url'],params={p['param']:q},headers={'User-Agent':'GhostAPI-Studio/1.0','Accept':'application/json'},timeout=12,allow_redirects=False)
  if r.status_code!=200: return jsonify(error=f'Upstream returned HTTP {r.status_code}'),502
  return jsonify(items=normalize(provider,r.json()),mode='live')
 except (requests.RequestException,ValueError): return jsonify(error='Upstream unavailable or response schema changed'),502
@app.get('/api/export/<provider>')
def export(provider):
 if provider not in PROVIDERS: return jsonify(error='Unsupported provider'),404
 return send_file(io.BytesIO(package(provider)),mimetype='application/zip',as_attachment=True,download_name=f'ghost-{provider}.zip')
if __name__=='__main__': app.run(host='127.0.0.1',port=8000)
