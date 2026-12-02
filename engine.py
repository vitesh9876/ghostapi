import json,re,os
from urllib.parse import urlsplit,parse_qsl,quote
PROVIDERS={
 'github':{'name':'GitHub','url':'https://api.github.com/search/repositories','param':'q','items':'items','title':'full_name','description':'description','link':'html_url'},
 'wikipedia':{'name':'Wikipedia','url':'https://en.wikipedia.org/w/rest.php/v1/search/page','param':'q','items':'pages','title':'title','description':'description','link':None},
 'books':{'name':'Google Books','url':'https://www.googleapis.com/books/v1/volumes','param':'q','items':'items','title':'volumeInfo.title','description':'volumeInfo.description','link':'volumeInfo.infoLink'}}
def upstream_parameters(provider, query):
 params = {'q': query}
 if provider == 'github':
  params['per_page'] = 12
 elif provider == 'wikipedia':
  params['limit'] = 12
 else:
  params['maxResults'] = 12
  if os.getenv('GOOGLE_BOOKS_API_KEY'):
   params['key'] = os.environ['GOOGLE_BOOKS_API_KEY']
 return params

def analyze(har):
 entries=har['log']['entries']
 if not isinstance(entries,list) or len(entries)>2000: raise ValueError('Expected at most 2000 entries')
 out=[]
 for e in entries:
  r=e['request']; u=urlsplit(r['url']); method=r['method'].upper()
  if u.scheme not in ('https','http') or not u.hostname: continue
  headers=[h['name'].lower() for h in r.get('headers',[])]
  auth=[h for h in headers if h in ('cookie','authorization') or 'csrf' in h or 'xsrf' in h]
  if r.get('cookies'): auth.append('cookie')
  response=e.get('response',{}); content=response.get('content',{}); fields=[]
  try:
   obj=json.loads(content.get('text','')); fields=list(obj)[:40] if isinstance(obj,dict) else ['[]'] if isinstance(obj,list) else []
  except (ValueError,TypeError): pass
  path='/'.join(':redacted' if len(s)>24 or '@' in s or '%' in s or re.search(r'\d{5,}',s) else s for s in u.path.split('/'))
  provider=next((k for k,p in PROVIDERS.items() if r['url'].split('?')[0]==p['url'] and method=='GET' and not auth),None)
  out.append(dict(method=method,host=u.hostname,path=path,query=list(dict.fromkeys(k for k,v in parse_qsl(u.query))),auth=sorted(set(auth)),status=response.get('status'),fields=fields,provider=provider,verification='pending capture',body=bool(r.get('postData'))))
 return out
def normalize(provider,data):
 p=PROVIDERS[provider]
 def get(obj,path):
  for key in path.split('.'):
   if not isinstance(obj,dict): return None
   obj=obj.get(key)
  return obj
 if provider == 'books' and isinstance(data, dict) and data.get('totalItems') == 0:
  return []
 if not isinstance(data,dict) or not isinstance(data.get(p['items']),list): raise ValueError('Unexpected response schema')
 return [{'title':str(get(x,p['title']) or 'Untitled'),'description':str(get(x,p['description']) or '')[:500],'url':get(x,p['link']) if p['link'] else 'https://en.wikipedia.org/wiki/' + quote(str(x.get('key') or x.get('title') or '').replace(' ', '_'), safe='')} for x in data[p['items']][:12] if isinstance(x,dict)]
