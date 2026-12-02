const $ = id => document.getElementById(id);
const providers = {
  github: { label: 'GitHub', name: 'Repository explorer', query: 'python', url: 'https://api.github.com/search/repositories' },
  wikipedia: { label: 'Wikipedia', name: 'Knowledge explorer', query: 'Vijayawada', url: 'https://en.wikipedia.org/w/rest.php/v1/search/page' },
  books: { label: 'Google Books', name: 'Book finder', query: 'Pride and Prejudice', url: 'https://www.googleapis.com/books/v1/volumes' },
};

function element(tag, text, className) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (className) item.className = className;
  return item;
}

async function json(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

let current = 'github';
let pending;
function renderResults(items, mode) {
  $('mode').textContent = mode;
  $('results').replaceChildren();
  for (const item of items) {
    const row = element('div', '', 'result');
    row.append(element('strong', item.title), element('p', item.description));
    try {
      const url = new URL(item.url);
      if (url.protocol === 'https:') {
        const link = element('a', 'Open source ↗');
        link.href = url.href;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        row.append(link);
      }
    } catch {}
    $('results').append(row);
  }
  if (!items.length) $('results').append(element('p', 'No results.'));
}

function sample() {
  pending?.abort();
  renderResults([{ title: 'Example search result', description: 'Sample content for ' + providers[current].label + '.' }], 'Sample');
}

function syncConfig() {
  const name = $('appname').value.trim();
  $('previewname').textContent = name || 'Untitled application';
  $('download').href = '/api/export/' + current + '?' + new URLSearchParams({ name, q: $('query').value });
}

function select(key) {
  current = key;
  $('appname').value = providers[key].name;
  $('query').value = providers[key].query;
  $('endpoint').textContent = 'GET ' + providers[key].url;
  for (const button of $('providers').children) button.setAttribute('aria-pressed', button.dataset.key === key);
  syncConfig();
  sample();
}

for (const [key, provider] of Object.entries(providers)) {
  const button = element('button', provider.label, 'provider');
  button.dataset.key = key;
  button.onclick = () => select(key);
  $('providers').append(button);
}
select(current);
$('appname').oninput = $('query').oninput = syncConfig;
$('download').onclick = event => {
  if (!$('appname').value.trim()) {
    event.preventDefault();
    $('appname').focus();
  }
};
$('sample').onclick = sample;
$('search').onsubmit = async event => {
  event.preventDefault();
  pending?.abort();
  const controller = pending = new AbortController();
  $('mode').textContent = 'Searching';
  $('results').replaceChildren();
  try {
    const data = await json('/api/search/' + current + '?' + new URLSearchParams({ q: $('query').value }), { signal: controller.signal });
    if (!controller.signal.aborted) renderResults(data.items, 'Live');
  } catch (error) {
    if (controller.signal.aborted) return;
    $('mode').textContent = 'Unavailable';
    $('results').replaceChildren(element('p', error.message));
  }
};

async function tab(id) {
  for (const section of document.querySelectorAll('main section')) section.hidden = section.id !== id;
  for (const button of document.querySelectorAll('nav button')) {
    if (button.dataset.tab === id) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  if (id === 'portal') await authAction(refreshSession);
}
for (const button of document.querySelectorAll('nav button')) button.onclick = () => tab(button.dataset.tab);

function inspectCapture(har) {
  const entries = har?.log?.entries;
  if (!Array.isArray(entries) || entries.length > 2000) throw new Error('Expected a HAR with up to 2,000 requests.');
  $('endpoints').replaceChildren();
  let count = 0;
  for (const entry of entries) {
    const request = entry?.request;
    if (!request) continue;
    let url;
    try { url = new URL(request.url); } catch { continue; }
    if (!['http:', 'https:'].includes(url.protocol)) continue;
    const method = String(request.method || '').toUpperCase();
    const headers = Array.isArray(request.headers) ? request.headers : [];
    const auth = Boolean(request.cookies?.length || headers.some(header => /authorization|cookie|csrf|xsrf|token|api.key/i.test(header?.name)));
    const path = url.pathname.split('/').map(part => part.length > 24 || /[@%]|\d{5,}/.test(part) ? ':redacted' : part).join('/');
    const row = element('div', '', 'capture-row');
    const status = Number.isInteger(entry.response?.status) ? entry.response.status : 'unknown';
    row.append(element('strong', method + ' ' + url.hostname + path),
      element('p', 'HTTP ' + status + ' · ' + (auth ? 'Authentication metadata detected' : 'No authentication metadata detected')
        + ' · ' + new Set(url.searchParams.keys()).size + ' query parameters'));
    const key = Object.keys(providers).find(id => providers[id].url === url.origin + url.pathname);
    if (key && method === 'GET' && !auth) {
      const button = element('button', 'Open ' + providers[key].label);
      button.onclick = () => { select(key); tab('studio'); };
      row.append(button);
    }
    $('endpoints').append(row);
    count++;
  }
  $('capturestatus').textContent = count + ' requests inspected. Status codes come from the capture.';
}

$('analyze').onclick = async () => {
  try {
    const file = $('har').files[0];
    if (!file || file.size > 5 * 1024 * 1024) throw new Error('Choose a HAR file up to 5 MB.');
    inspectCapture(JSON.parse(await file.text()));
  } catch (error) {
    $('endpoints').replaceChildren();
    $('capturestatus').textContent = error.message;
  }
};

$('capture-demo').onclick = () => inspectCapture({ log: { entries: [
  { request: { url: providers.github.url + '?q=REDACTED', method: 'GET' }, response: { status: 200 } },
  { request: { url: 'https://example.test/api/profile', method: 'GET', headers: [{ name: 'Cookie' }] }, response: { status: 200 } },
] } });

let csrf;
let busy = false;
function showStage(stage, message) {
  const authenticated = stage === 'authenticated';
  $('challenge').hidden = authenticated;
  $('verify').hidden = stage !== 'challenge';
  $('profile').hidden = $('logout').hidden = !authenticated;
  $('profile-data').hidden = true;
  $('authstatus').textContent = message || (authenticated ? 'Signed in to the demo.' : 'Request a fresh test code to sign in.');
}

async function refreshSession() {
  const state = await json('/api/demo/session');
  csrf = state.csrf;
  showStage(state.stage);
}

function post(action, body = {}) {
  return json('/api/demo/' + action, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(body),
  });
}

async function authAction(action) {
  if (busy) return;
  busy = true;
  try { await action(); }
  catch (error) { $('authstatus').textContent = error.message; }
  finally { busy = false; }
}

$('challenge').onclick = () => authAction(async () => {
  await refreshSession();
  const data = await post('challenge');
  $('otp').value = '';
  showStage(data.stage, 'Test code ' + data.testOtp + ' expires in two minutes.');
  $('otp').focus();
});
$('verify').onsubmit = event => {
  event.preventDefault();
  authAction(async () => {
    try {
      const data = await post('verify', { otp: $('otp').value });
      csrf = data.csrf;
      showStage(data.stage);
    } catch (error) {
      showStage('guest', error.message);
    }
  });
};
$('profile').onclick = () => authAction(async () => {
  const data = await json('/api/demo/profile');
  $('profile-data').textContent = data.name + '\n' + data.workspace + ' / ' + data.role;
  $('profile-data').hidden = false;
});
$('logout').onclick = () => authAction(async () => {
  await post('logout');
  await refreshSession();
});
