// Run against local Wrangler only. A second run after restart checks persistence.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';

const origin = 'http://127.0.0.1:8793';
const state = 'cloudflare/.wrangler/smoke.json';
let cookie = '';
async function request(path, body, expected = 200) {
  const res = await fetch(origin + path, {
    method: body ? 'POST' : 'GET', body, redirect: 'manual',
    headers: { cookie, referer: origin + path },
  });
  const session = res.headers.get('set-cookie');
  if (session) cookie = session.split(';')[0];
  console.log(res.status, path, res.headers.get('location') ?? '');
  if (res.status !== expected) {
    throw Error((await res.text()).slice(0, 1800));
  }
  return res;
}
async function post(path, values, page = path) {
  const html = await (await request(page)).text();
  const csrf_token = html.match(/name="csrf_token" value="([^"]+)"/)?.[1];
  assert.ok(csrf_token);
  const body = new URLSearchParams({ ...values, csrf_token });
  const res = await request(path, body, 302);
  return res.headers.get('location');
}

let group, receipt;
if (process.argv.includes('--resume')) {
  ({ group, receipt, cookie } = JSON.parse(readFileSync(state)));
} else {
  await request('/');
  await request('/static/style.css');
  const username = 'local-' + crypto.randomUUID();
  const password = 'Prüfung!' + crypto.randomUUID();
  assert.equal(await post('/register', {
    username, password, password2: password, email: username + '@example.org',
  }), '/login');
  const login = await request('/login');
  assert.match(login.headers.get('cache-control') ?? '', /no-store/);
  const invalid = await login.text();
  const wrong = new URLSearchParams({
    username, password: crypto.randomUUID(),
    csrf_token: invalid.match(/name="csrf_token" value="([^"]+)"/)[1],
  });
  assert.match(await (await request('/login', wrong)).text(), /Benutzername oder Passwort falsch/);
  assert.equal(await post('/login', { username, password }), '/dashboard');
  const dashboard = await (await request('/dashboard')).text();
  assert.ok(dashboard.includes('Hallo, ' + username));
  assert.match(dashboard, /Du bist noch in keiner Gruppe/);
  group = await post('/groups/create', { name: 'Testgruppe', currency: 'EUR' });
  assert.match(group, /^\/groups\/\d+$/);
  const path = group + '/expenses/add';
  const form = await (await request(path)).text();
  const user = form.match(/name="participants" value="(\d+)"/)[1];
  assert.equal(await post(path, {
    paid_by: user, participants: user, amount: '12.34', title: 'Testessen',
    date: '2026-03-10', currency: 'EUR',
  }), group);
  receipt = await post(group + '/receipts/demo/trattoria-eur', {}, group + '/receipts');
  assert.match(receipt, /\/receipts\/\d+$/);
  const upload = new FormData();
  const receipts = group + '/receipts';
  const html = await (await request(receipts)).text();
  upload.set('csrf_token', html.match(/name="csrf_token" value="([^"]+)"/)[1]);
  const png = readFileSync('app/static/demo/receipts/demo-familymart-jpy.png');
  upload.set('receipt', new Blob([png], { type: 'image/png' }), 'beleg.png');
  const uploaded = (await request(receipts, upload, 302)).headers.get('location');
  assert.match(uploaded, /\/receipts\/\d+$/);
  assert.notEqual(uploaded, receipt);
  await request(uploaded + '/image');
  await post(uploaded + '/image/delete', {}, uploaded);
  await request(uploaded + '/image', null, 404);
  writeFileSync(state, JSON.stringify({ cookie, group, receipt }));
}
assert.match(await (await request('/dashboard')).text(), /Testgruppe/);
assert.match(await (await request(group)).text(), /Testessen/);
await request(group + '/analytics');
assert.match(await (await request(receipt)).text(), /Trattoria/i);
const image = await request(receipt + '/image');
assert.equal(image.headers.get('content-type'), 'image/jpeg');
assert.ok((await image.arrayBuffer()).byteLength > 1000);
cookie = '';
await request(receipt + '/image', null, 302);
console.log('OK');
