import assert from 'node:assert/strict';
import test from 'node:test';
import {inspectHar} from './har.js';

test('deduplicates observations and drops potential credentials from derived metadata', () => {
  const secret = 'private123';
  const url = 'https://' + secret + '.example/api/records/' + secret + '?q=' + secret + '&' + secret + '=x';
  const row = {request: {
    method: 'GET', url,
    headers: [{name: 'Cookie', value: secret}, {name: 'X-CSRF-Token', value: secret}],
    postData: {text: secret},
  }, response: {status: 200, content: {text: JSON.stringify({records: [secret], [secret]: 'x'})}}};
  const result = inspectHar({log: {entries: [row, {...row, response: {status: 403}}, null]}});
  assert.equal(result.length, 1);
  assert.deepEqual(result[0].statusCodes, [200, 403]);
  assert.deepEqual(result[0].auth, ['Session cookie', 'CSRF header']);
  assert.deepEqual(result[0].fields, ['records', '[redacted names]']);
  assert.deepEqual(result[0].query, ['q', '[redacted names]']);
  assert.equal(result[0].path, '/api/records/:redacted');
  assert.equal(result[0].count, 2);
  assert.ok(!JSON.stringify(result).includes(secret));
});

test('rejects invalid and oversized captures and ignores non-HTTP requests', () => {
  assert.throws(() => inspectHar({}));
  assert.throws(() => inspectHar({log: {entries: Array(2001)}}));
  assert.deepEqual(inspectHar({log: {entries: [{request: {method: 'GET', url: 'file:///etc/test'}}]}}), []);
});
