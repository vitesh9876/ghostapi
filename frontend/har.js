const methods = new Set(['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']);
const visibleSegments = new Set([
  'api', 'v1', 'v2', 'v3', 'rest', 'session', 'login', 'logout', 'auth', 'oauth',
  'challenge', 'verify', 'profile', 'records', 'submit', 'search', 'repositories',
  'users', 'items', 'account', 'accounts', 'orders', 'documents', 'status', 'demo',
]);
const visibleKeys = new Set([
  'q', 'page', 'limit', 'offset', 'sort', 'per_page', 'maxResults', 'id', 'name',
  'title', 'status', 'stage', 'records', 'items', 'count', 'total', 'data', 'error',
]);

function keys(values) {
  const unique = [...new Set(values.filter(value => typeof value === 'string'))];
  return [...unique.filter(key => visibleKeys.has(key)), ...(unique.some(key => !visibleKeys.has(key)) ? ['[redacted names]'] : [])];
}

function responseFields(content) {
  if (content?.encoding || typeof content?.text !== 'string' || content.text.length > 250_000) return [];
  try {
    const body = JSON.parse(content.text);
    if (Array.isArray(body)) return ['JSON array'];
    return body && typeof body === 'object' ? keys(Object.keys(body)) : [];
  } catch {
    return [];
  }
}

function headerNames(list) {
  return Array.isArray(list) ? list.flatMap(header => typeof header?.name === 'string' ? [header.name.toLowerCase()] : []) : [];
}

export function inspectHar(har) {
  const entries = har?.log?.entries;
  if (!Array.isArray(entries) || entries.length > 2000) {
    throw new Error('Choose a valid HAR containing up to 2,000 requests.');
  }
  const origins = new Map();
  const endpoints = new Map();
  let hiddenRoute = 0;
  for (const entry of entries) {
    const request = entry?.request;
    const method = typeof request?.method === 'string' ? request.method.toUpperCase() : '';
    if (!methods.has(method) || typeof request.url !== 'string') continue;
    let url;
    try { url = new URL(request.url); } catch { continue; }
    if (!['http:', 'https:'].includes(url.protocol)) continue;
    if (!origins.has(url.origin)) origins.set(url.origin, 'Origin ' + (origins.size + 1));

    const sanitized = url.pathname.split('/').map(segment => !segment || visibleSegments.has(segment) ? segment : ':redacted').join('/');
    const identity = JSON.stringify([url.origin, method, url.pathname]);
    const requestHeaders = headerNames(request.headers);
    const responseHeaders = headerNames(entry.response?.headers);
    const auth = [
      ...(requestHeaders.includes('cookie') || request.cookies?.length || responseHeaders.includes('set-cookie') || entry.response?.cookies?.length ? ['Session cookie'] : []),
      ...(requestHeaders.some(name => /csrf|xsrf/.test(name)) ? ['CSRF header'] : []),
      ...(requestHeaders.some(name => /authorization|api[-_]?key|token/.test(name) && !/csrf|xsrf/.test(name)) ? ['Credential header'] : []),
    ];
    const status = entry.response?.status;
    const statusCodes = Number.isInteger(status) && status >= 100 && status <= 599 ? [status] : [];
    const fields = responseFields(entry.response?.content);
    const query = keys([...url.searchParams.keys(), ...(Array.isArray(request.queryString) ? request.queryString.map(item => item?.name) : [])]);
    const existing = endpoints.get(identity);
    if (existing) {
      for (const [field, values] of Object.entries({ auth, statusCodes, fields, query })) {
        existing[field] = [...new Set([...existing[field], ...values])];
      }
      existing.count += 1;
    } else {
      endpoints.set(identity, {
        id: 'capture-' + endpoints.size, origin: origins.get(url.origin), method, path: sanitized,
        routeNumber: sanitized.includes(':redacted') ? ++hiddenRoute : null, auth, statusCodes, fields, query, count: 1,
      });
    }
  }
  return [...endpoints.values()];
}
