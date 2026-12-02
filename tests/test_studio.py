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
