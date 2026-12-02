import io,zipfile
from app import app
from engine import analyze,normalize
def test_capture():
 h={'log':{'entries':[{'request':{'url':'https://api.github.com/search/repositories?q=secret','method':'GET','headers':[{'name':'Authorization','value':'secret'}]},'response':{'status':200}}]}}
 r=analyze(h)[0]; assert r['provider'] is None and 'secret' not in str(r) and r['verification']=='pending capture'
def test_normalize(): assert normalize('github',{'items':[{'full_name':'a/b'}]})[0]['title']=='a/b'
def test_routes():
 c=app.test_client(); assert c.get('/').status_code==200; assert c.post('/api/analyze',json={}).status_code==400; assert c.get('/api/search/nope').status_code==404
 z=zipfile.ZipFile(io.BytesIO(c.get('/api/export/github').data)); assert 'handler.py' in z.namelist(); compile(z.read('client.py'),'client.py','exec'); compile(z.read('handler.py'),'handler.py','exec')


def test_demo_session_round_trip():
    client = app.test_client()
    assert client.get('/api/demo/profile').status_code == 401
    state = client.get('/api/demo/session')
    assert 'HttpOnly' in state.headers['Set-Cookie']
    assert 'SameSite=Strict' in state.headers['Set-Cookie']
    assert state.headers['Cache-Control'] == 'no-store'
    csrf = {'X-CSRF-Token': state.json['csrf']}
    assert client.post('/api/demo/challenge').status_code == 403
    assert client.post('/api/demo/challenge', headers={**csrf, 'Sec-Fetch-Site': 'cross-site'}).status_code == 403
    challenge = client.post('/api/demo/challenge', headers=csrf)
    assert client.post('/api/demo/verify', headers=csrf, json={'otp': '000000'}).status_code == 400
    assert client.post('/api/demo/verify', headers=csrf, json={'otp': challenge.json['testOtp']}).status_code == 409
    challenge = client.post('/api/demo/challenge', headers=csrf)
    signed_in = client.post('/api/demo/verify', headers=csrf, json={'otp': challenge.json['testOtp']})
    assert signed_in.json['stage'] == 'authenticated'
    assert client.get('/api/demo/profile').json['name'] == 'GhostAPI Demo'
    assert app.test_client().get('/api/demo/profile').status_code == 401
    assert client.post('/api/demo/logout', headers=csrf).status_code == 403
    assert client.post('/api/demo/logout', headers={'X-CSRF-Token': signed_in.json['csrf']}).status_code == 200
    assert client.get('/api/demo/profile').status_code == 401


def test_books_zero_results():
    assert normalize('books', {'totalItems': 0}) == []


def test_all_generated_packages(tmp_path):
    import subprocess
    import sys

    script = '''
from unittest.mock import patch
import requests
from app import app
from client import PROVIDER
from handler import handler

event = {"queryStringParameters": {"q": "configured query"}}
client = app.test_client()
assert "Atlas &lt;preview&gt;" in client.get("/").text
assert 'value="configured query"' in client.get("/").text
assert handler({}, None)["statusCode"] == 400
assert client.get("/search").status_code == 400

payload = {
 "github": {"items": [{"full_name": "test/repository"}]},
 "wikipedia": {"pages": [{"title": "Test page", "key": "Test_page"}]},
 "books": {"items": [{"volumeInfo": {"title": "Test book"}}]},
}
with patch("client.requests.get") as get:
    get.return_value.status_code = 200
    get.return_value.json.return_value = payload[PROVIDER]
    assert handler(event, None)["statusCode"] == 200
    assert len(client.get("/search", query_string={"q": "configured query"}).json["items"]) == 1
    assert get.call_args.kwargs["params"]["q"] == "configured query"
    assert get.call_args.kwargs["allow_redirects"] is False
    get.return_value.json.return_value = {}
    assert handler(event, None)["statusCode"] == 502
    get.side_effect = requests.Timeout
    assert handler(event, None)["statusCode"] == 502
'''
    client = app.test_client()
    for provider in ('github', 'wikipedia', 'books'):
        response = client.get('/api/export/' + provider, query_string={'name': 'Atlas <preview>', 'q': 'configured query'})
        assert response.status_code == 200
        folder = tmp_path / provider
        with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
            assert archive.testzip() is None
            template = archive.read('template.yaml').decode()
            assert 'DefaultAuthorizer: AWS_IAM' in template
            assert 'RestApiId: !Ref SearchApi' in template
            archive.extractall(folder)
        result = subprocess.run([sys.executable, '-c', script], cwd=folder, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
