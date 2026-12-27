// Run from the project folder: node --test tests/qr.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const PICTURE = { ok: true, blob: async () => 'the picture' };
const flush = () => new Promise(resolve => setImmediate(() => setImmediate(resolve)));

async function qrPage({ reply = () => PICTURE, location = { pathname: '/qr.html', hash: '#v2.abc' } } = {}) {
  const message = { textContent: '' };
  const element = () => ({ style: {}, classList: { add() {}, remove() {} }, addEventListener() {}, querySelector: () => message });
  const elements = { qrImage: element(), qrInfo: element(), downloadLink: element() };
  const requests = [];
  const context = vm.createContext({
    window: { location, addEventListener() {} },
    document: { getElementById: id => elements[id] },
    URL: { createObjectURL: blob => `blob:${blob}` },
    fetch: async (url, options) => { requests.push({ url, ...options }); return reply(); },
  });
  for (const file of ['qr-link', 'qr']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  await flush();
  return { ...elements, message, requests };
}

test('the QR image comes from the server, and the code is not in the address', async () => {
  for (const location of [{ pathname: '/qr.html', hash: '#v2.abc' }, { pathname: '/qr.html', search: '?token=v2.abc' }]) {
    const page = await qrPage({ location });
    assert.equal(page.qrImage.src, 'blob:the picture');
    assert.equal(page.downloadLink.href, page.qrImage.src);
    assert.equal(page.requests.length, 1);
    assert.equal(page.requests[0].url, '/api/scan/qr');
    assert.deepEqual(JSON.parse(page.requests[0].body), { token: 'v2.abc' });
  }
});

test('the reason a QR code cannot be made is shown as text', async () => {
  const page = await qrPage({ reply: () => ({ ok: false, json: async () => ({ error: 'SITE_URL is not set up' }) }) });
  assert.equal(page.message.textContent, 'SITE_URL is not set up');
  assert.equal(page.qrImage.src, undefined);
});

test('other failures keep the general message', async () => {
  for (const reply of [() => ({ ok: false, json: async () => { throw new Error('not JSON'); } }), () => { throw new Error('offline'); }]) {
    const page = await qrPage({ reply });
    assert.match(page.qrInfo.innerHTML, /Unable to load QR code/);
    assert.equal(page.message.textContent, '');
  }
});

test('without a code nothing is asked', async () => {
  const page = await qrPage({ location: { pathname: '/qr.html' } });
  assert.equal(page.requests.length, 0);
  assert.match(page.qrInfo.innerHTML, /Missing token/);
});
