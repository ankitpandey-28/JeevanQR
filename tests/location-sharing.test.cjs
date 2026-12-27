// Run from the project folder: node --test tests/location-sharing.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const CONTACTS = [{ name: 'Sunita', phone: '9876543210' }, { name: 'Bad <b>', phone: '100' }, { name: 'Amit', phone: '919123456789' }];

function element() {
  const classes = new Set();
  let html = '';
  return {
    children: [], style: {}, listeners: {}, textContent: '',
    classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c) },
    get innerHTML() { return html; },
    set innerHTML(value) { html = value; this.children = []; },
    append(...items) { this.children.push(...items); },
    appendChild(item) { this.children.push(item); },
    addEventListener(type, run) { this.listeners[type] = run; },
    click() { return this.listeners.click(); },
    querySelectorAll() { return this.children.map(row => row.children[0]).filter(box => box.checked); },
    get text() { return [this.textContent, ...this.children.map(c => (typeof c === 'string' ? c : c.text))].join(' '); },
  };
}

// Run the real scan page scripts against a minimal page, with GPS and windows faked
async function scanPage({ gps = 'ok', online = true, windows = Infinity, contacts = CONTACTS } = {}) {
  const page = { opened: [], gpsCalls: 0, logged: 0, elements: {} };
  const geolocation = {
    getCurrentPosition(ok, fail) {
      page.gpsCalls++;
      if (gps === 'ok') ok({ coords: { latitude: 30 + page.gpsCalls, longitude: 76, accuracy: 5 } });
      else fail({ code: gps, message: 'browser text' });
    },
  };
  const window = {
    location: { pathname: '/scan/token', href: '' },
    addEventListener() {},
    open(url) { if (page.opened.length >= windows) return null; page.opened.push(url); return {}; },
  };
  const context = vm.createContext({
    window,
    navigator: { onLine: online, geolocation: gps === 'missing' ? undefined : geolocation },
    document: {
      getElementById: id => (page.elements[id] ??= element()),
      createElement: element,
      createTextNode: text => text,
    },
    fetch: async (url, options) => {
      if (!url.endsWith('/api/scan')) { page.logged++; throw new Error('offline'); }
      return {
        ok: true,
        json: async () => ({
          fullName: 'Ravi', bloodGroup: 'B+', governmentHelplines: [],
          emergencyContacts: contacts.map(c => ({ name: c.name, phoneEncoded: btoa(c.phone) })),
        }),
      };
    },
    console: { log() {}, warn() {}, error() {} },
    setTimeout: run => run(),
    clearTimeout() {},
    AbortController,
    atob,
  });
  for (const file of ['qr-link', 'whatsapp', 'emergency-camera', 'location-sharing', 'scan']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  await new Promise(resolve => setImmediate(resolve));
  page.window = window;
  page.el = id => context.document.getElementById(id);
  page.status = () => page.el('locationStatus').textContent;
  page.buttons = () => page.el('resultsList').children.filter(c => c.listeners.click);
  page.chosen = () => page.opened.map(url => new URL(url).pathname);
  page.texts = () => new Set(page.opened.map(url => new URL(url).searchParams.get('text')));
  page.auto = () => page.el('locationBtn').click();
  page.manual = async () => {
    await page.el('locationManualBtn').click();
    page.el('locationContactList').children.forEach(row => { row.children[0].checked = true; });
    await page.el('locationShareConfirmBtn').click();
  };
  return page;
}
const claimsSent = text => /success|सफलतापूर्वक|message sent|\bsent\b/i.test(text.replaceAll('message not yet sent', ''));

test('auto-share asks for GPS once and reuses the location for every contact', async () => {
  const page = await scanPage();
  await page.auto();
  assert.equal(page.gpsCalls, 1);
  assert.deepEqual(page.chosen(), ['/']); // the WhatsApp contact picker
  for (const button of page.buttons()) button.click();
  assert.deepEqual(page.chosen(), ['/', '/919876543210', '/919123456789']);
  assert.equal(page.gpsCalls, 1);
  assert.equal(page.texts().size, 1);
  assert.match([...page.texts()][0], /https:\/\/maps\.google\.com\/\?q=31,76/);
  assert.equal(page.logged, 1);
});

test('each new auto-share captures a fresh location', async () => {
  const page = await scanPage();
  await page.auto();
  await page.auto();
  assert.equal(page.gpsCalls, 2);
  assert.equal(page.texts().size, 2);
});

test('opening WhatsApp is never reported as sent', async () => {
  const page = await scanPage();
  await page.auto();
  assert.match(page.status(), /Location captured\..*WhatsApp opened; message not yet sent\..*Select a contact and press Send/);
  assert.match(page.status(), /संदेश अभी नहीं भेजा गया है/);
  page.buttons()[0].click();
  assert.match(page.status(), /message not yet sent/);
  assert.equal(claimsSent(page.status() + page.el('resultsList').text), false);
});

test('a bad number is listed and does not stop the others', async () => {
  for (const run of ['auto', 'manual']) {
    const page = await scanPage();
    await page[run]();
    assert.equal(page.gpsCalls, 1, run);
    assert.equal(page.buttons().length, 2, run);
    assert.match(page.el('resultsList').text, /❌ Bad <b>: Not a valid Indian mobile number/, run);
    assert.doesNotMatch(page.el('resultsList').innerHTML, /Bad/, run); // names are never HTML
  }
});

test('selected contacts share one location and are not reported as sent', async () => {
  const page = await scanPage();
  await page.manual();
  assert.deepEqual(page.chosen(), ['/919876543210', '/919123456789']);
  assert.equal(page.texts().size, 1);
  assert.match(page.status(), /message not yet sent/);
  assert.equal(claimsSent(page.status()), false);
});

test('blocked windows leave a button for each contact and stay on the page', async () => {
  const auto = await scanPage({ windows: 0 });
  await auto.auto();
  assert.match(auto.status(), /WhatsApp did not open/);
  assert.doesNotMatch(auto.status(), /WhatsApp opened/);
  assert.equal(auto.buttons().length, 3); // picker and two contacts
  assert.equal(auto.window.location.href, '');

  const manual = await scanPage({ windows: 1 });
  await manual.manual();
  assert.deepEqual(manual.chosen(), ['/919876543210']);
  assert.equal(manual.buttons().length, 2);
  assert.equal(manual.window.location.href, '');
});

for (const [gps, reason] of [[1, /permission was denied.*अनुमति/], [2, /could not be found.*GPS चालू/], [3, /took too long.*बहुत समय/], ['missing', /does not support location/]]) {
  test(`GPS failure (${gps}) is explained and nothing is opened`, async () => {
    for (const run of ['locationBtn', 'locationManualBtn']) {
      const page = await scanPage({ gps });
      await page.el(run).click();
      assert.match(page.status(), /Location unavailable/);
      assert.match(page.status(), reason);
      assert.ok(page.gpsCalls <= 1);
      assert.deepEqual(page.opened, []);
      assert.equal(page.logged, 0);
      assert.equal(page.el('locationBtn').disabled ?? false, false); // can try again
      assert.equal(claimsSent(page.status()), false);
    }
  });
}

test('offline sharing offers an SMS with the location for each contact', async () => {
  for (const run of ['auto', 'manual']) {
    const page = await scanPage({ online: false });
    await page[run]();
    assert.equal(page.gpsCalls, 1, run);
    assert.deepEqual(page.opened, [], run);
    assert.equal(page.buttons().length, 3, run);
    page.buttons()[0].click();
    assert.match(page.window.location.href, /^sms:9876543210\?body=.*maps\.google\.com/, run);
    assert.match(page.status(), /Offline: tap a contact/, run);
  }
});
