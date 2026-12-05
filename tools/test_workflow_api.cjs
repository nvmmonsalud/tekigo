const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const test = require('node:test');

const client = readFileSync(path.join(__dirname, '../docs/workflow-api.js'), 'utf8');
function apiWith(fetch) {
  return vm.runInNewContext(client + '\nworkflowApi', {fetch, Headers});
}

test('acquire the current session for each upload without replaying the POST', async () => {
  let session = 'first';
  const calls = [];
  const api = apiWith(async (url, options) => {
    calls.push(url);
    if (url === '/api/import-session') return Response.json({token: session});
    assert.equal(options.headers.get('X-Import-Token'), session);
    session = 'after-restart';
    return Response.json({id: 'snapshot'});
  });
  await api('/api/import', {method: 'POST', body: 'files'});
  await api('/api/documents/draft', {method: 'POST', body: 'documents'});
  assert.deepEqual(calls, ['/api/import-session', '/api/import', '/api/import-session', '/api/documents/draft']);
});

test('report a readable error for an HTML response and preserve server JSON errors', async () => {
  const html = apiWith(() => new Response('<!DOCTYPE html>', {status: 502, headers: {'Content-Type': 'text/html'}}));
  await assert.rejects(html('/api/workspace'), /local server \(HTTP 502\)/);
  const denied = apiWith(() => Response.json({error: 'Refresh the page.'}, {status: 403}));
  await assert.rejects(denied('/api/workspace'), /Refresh the page/);
});
