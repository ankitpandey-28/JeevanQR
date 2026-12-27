// Run from the project folder: node --test tests/privacy.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const storage = (values = {}) => ({
  values,
  getItem: key => values[key] ?? null,
  setItem(key, value) { values[key] = value; },
  removeItem(key) { delete values[key]; },
  clear() { Object.keys(values).forEach(key => delete values[key]); },
});

function privacyPage({ saved = [], settings, reply = () => ({ ok: true, json: async () => ({ deleted: true }) }) } = {}) {
  const elements = {};
  const page = { requests: [], localStorage: storage({ ...(saved.length && { myQRCodes: JSON.stringify(saved) }), ...(settings && { privacySettings: settings }) }) };
  page.el = id => (elements[id] ??= {
    value: '', textContent: '', listeners: {}, classList: { add() {}, remove() {} },
    addEventListener(type, run) { this.listeners[type] = run; },
  });
  const context = vm.createContext({
    window: {}, document: { getElementById: page.el }, confirm: () => true,
    localStorage: page.localStorage, sessionStorage: storage(),
    fetch: async (url, options) => { page.requests.push({ url, ...options }); return reply(url); },
  });
  for (const file of ['qr-link', 'privacy-settings']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  page.remove = () => page.el('deleteDataBtn').listeners.click();
  return page;
}
const MINE = { token: 'abc.def', manageKey: 'key1' };

test('deletion is reported only after the server confirms it', async () => {
  const page = privacyPage({ saved: [MINE] });
  await page.remove();
  assert.equal(page.requests[0].url, '/api/scan/delete');
  assert.deepEqual(JSON.parse(page.requests[0].body), { token: 'abc.def' });
  assert.equal(page.requests[0].headers['X-Manage-Key'], 'key1');
  assert.match(page.el('success').textContent, /Deleted from the server: 1/);
  assert.deepEqual(page.localStorage.values, {});
});

test('a refused or unreachable deletion is an error and keeps the code', async () => {
  for (const reply of [
    () => ({ ok: false, status: 501, json: async () => ({ error: 'no permanent storage' }) }),
    () => ({ ok: true, status: 200, json: async () => ({}) }),
    () => { throw new Error('offline'); },
  ]) {
    const page = privacyPage({ saved: [MINE], reply });
    await page.remove();
    assert.equal(page.el('success').textContent, '');
    assert.match(page.el('message').textContent, /Deleted 0 of 1/);
    assert.deepEqual(JSON.parse(page.localStorage.values.myQRCodes), [MINE]);
  }
});

test('clearing only the browser is not called a deletion', async () => {
  const page = privacyPage();
  await page.remove();
  assert.equal(page.requests.length, 0);
  assert.equal(page.el('success').textContent, '');
  assert.match(page.el('message').textContent, /Only this browser was cleared/);
});

test('a QR from another browser can be deleted with its link and code', async () => {
  for (const link of ['https://site.example/scan#abc.def', 'https://site.example/qr.html#abc.def', 'https://site.example/scan/abc.def', 'https://site.example/qr.html?token=abc.def', 'abc.def']) {
    const page = privacyPage();
    page.el('deleteLink').value = link;
    page.el('deleteCode').value = 'key2';
    await page.remove();
    assert.equal(page.requests[0].url, '/api/scan/delete');
    assert.equal(JSON.parse(page.requests[0].body).token, 'abc.def', link);
  }
  const page = privacyPage();
  page.el('deleteLink').value = 'abc.def';
  await page.remove();
  assert.equal(page.requests.length, 0);
  assert.match(page.el('message').textContent, /both/);
});

test('photos that could not be deleted are reported, and the code is kept to try again', async () => {
  const page = privacyPage({ saved: [MINE], reply: () => ({ ok: true, json: async () => ({ deleted: true, photosPending: 2 }) }) });
  await page.remove();
  assert.equal(page.el('success').textContent, '');
  assert.match(page.el('message').textContent, /no longer works, but some photos could not be deleted yet/);
  assert.deepEqual(JSON.parse(page.localStorage.values.myQRCodes), [MINE]);
});

test('damaged saved settings do not take the Delete button away', async () => {
  const page = privacyPage({ saved: [MINE], settings: '{broken' });
  await page.remove();
  assert.match(page.el('success').textContent, /Deleted from the server: 1/);
});
