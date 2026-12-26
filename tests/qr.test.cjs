// Run from the project folder: node --test tests/qr.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function qrPage(response) {
  const message = { textContent: '' };
  const element = () => ({ style: {}, classList: { add() {}, remove() {} }, addEventListener() {}, querySelector: () => message });
  const elements = { qrImage: element(), qrInfo: element(), downloadLink: element() };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/js/qr.js'), 'utf8'), {
    window: { location: { search: '?token=abc' } },
    document: { getElementById: id => elements[id] },
    URLSearchParams,
    fetch: async () => response,
  });
  return { ...elements, message };
}

test('the QR image comes from the server and skips old cached images', () => {
  const page = qrPage();
  assert.equal(page.qrImage.src, '/api/qr/abc?v=2');
  assert.equal(page.downloadLink.href, page.qrImage.src);
});

test('the reason a QR code cannot be made is shown as text', async () => {
  const page = qrPage({ json: async () => ({ error: 'SITE_URL is not set up' }) });
  await page.qrImage.onerror();
  assert.equal(page.message.textContent, 'SITE_URL is not set up');
});

test('other failures keep the general message', async () => {
  const page = qrPage({ json: async () => { throw new Error('not JSON'); } });
  await page.qrImage.onerror();
  assert.match(page.qrInfo.innerHTML, /Unable to load QR code/);
});
