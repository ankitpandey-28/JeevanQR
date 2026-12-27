// Run from the project folder: node --test tests/qr-link.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const FRONTEND = path.join(__dirname, '../frontend');
const NEW = 'v2.AbCdEfGhIjKlMnOpQrSt_-';
// Made by an earlier version, for an invented person: printed QRs hold codes like this
const OLD = 'eyJuIjoiVGVzdCBQZXJzb24iLCJiIjoiTysiLCJlIjpbeyJuIjoiU2FtcGxlIiwicCI6Ijk4NzY1NDMyMTAifV0sImciOlt7Im4iOiJQb2xpY2UiLCJwIjoiMTAwIn1dLCJ0IjoxNzk4MjkxMDYxNjAzfQ';
const SIGNED = `${OLD}.c2lnbmF0dXJl`;
const flush = () => new Promise(resolve => setImmediate(() => setImmediate(resolve)));

function element() {
  const classes = new Set();
  return {
    children: [], style: {}, listeners: {}, textContent: '', innerHTML: '',
    classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c) },
    append(...items) { this.children.push(...items); },
    appendChild(item) { this.children.push(item); },
    addEventListener(type, run) { this.listeners[type] = run; },
    querySelectorAll: () => [],
  };
}

async function open(address, { files = ['qr-link'], reply } = {}) {
  const url = new URL(address, 'https://site.example');
  const page = { requests: [], reloads: 0, events: {}, elements: {}, logged: [] };
  const location = { pathname: url.pathname, search: url.search, hash: url.hash, origin: url.origin, reload: () => { page.reloads++; } };
  const details = { fullName: 'Ravi', bloodGroup: 'B+', governmentHelplines: [], emergencyContacts: [{ name: 'Sunita', phoneEncoded: btoa('9876543210') }] };
  const context = vm.createContext({
    window: { location, addEventListener: (type, run) => { page.events[type] = run; } },
    navigator: { onLine: true },
    document: { getElementById: id => (page.elements[id] ??= element()), createElement: element, createTextNode: text => text },
    fetch: async (address, options) => { page.requests.push({ url: address, ...options }); return reply?.() ?? { ok: true, json: async () => details }; },
    console: Object.fromEntries(['log', 'warn', 'error'].map(level => [level, (...values) => page.logged.push(values.map(String).join(' '))])),
    setTimeout() {}, clearTimeout() {}, atob, AbortController,
  });
  for (const file of files) vm.runInContext(fs.readFileSync(path.join(FRONTEND, 'js', `${file}.js`), 'utf8'), context);
  await flush();
  page.location = location;
  page.window = context.window;
  return page;
}
const scan = (address, options) => open(address, { files: ['qr-link', 'whatsapp', 'emergency-camera', 'location-sharing', 'scan'], ...options });

test('the code is found in new and in printed links', async () => {
  for (const [address, code] of [
    [`/scan#${NEW}`, NEW], [`/scan/#${NEW}`, NEW], [`/scan?utm_source=app#${NEW}`, NEW],
    [`/scan#${encodeURIComponent(NEW).replace('.', '%2E')}`, NEW], [`/scan#${NEW}?utm_source=app`, NEW], [`/scan#${NEW}&x=1`, NEW],
    [`/scan/${NEW}`, NEW], [`/scan/${OLD}`, OLD], [`/scan/${SIGNED}`, SIGNED], [`/scan/${OLD}?utm=1`, OLD], [`/scan/${OLD}#top`, OLD], [`/scan/${OLD}==`, `${OLD}==`],
    [`/scan#${OLD}`, OLD], [`/qr.html#${NEW}`, NEW], [`/qr.html?token=${OLD}`, OLD], ['/scan/0123456789abcdef0123456789abcdef', '0123456789abcdef0123456789abcdef'],
  ]) assert.equal((await open(address)).window.QRLink.current(), code, address);
});

test('missing and damaged codes give nothing', async () => {
  for (const address of ['/scan', '/scan/', '/scan#', '/scan#%', '/scan#%E0%A4', '/scan#<img src=x>', '/scan#%3Cscript%3E', '/scan#a b', '/scan#:~:text=x', `/scan#${'a'.repeat(4097)}`, '/scan?x=1', '/qr.html', '/qr.html?token=']) {
    assert.equal((await open(address)).window.QRLink.current(), '', address);
  }
});

test('the scan page shows the profile for new and printed links, with the code only in the body', async () => {
  for (const [address, code] of [[`/scan#${NEW}`, NEW], [`/scan/${NEW}`, NEW], [`/scan/${OLD}`, OLD], [`/scan/${SIGNED}`, SIGNED]]) {
    const page = await scan(address);
    assert.equal(page.elements.personName.textContent, 'Ravi');
    assert.equal(page.elements.emergencyContactsList.children.length, 1);
    assert.deepEqual(page.requests.map(r => [r.method, r.url]), [['POST', '/api/scan']]);
    assert.deepEqual(JSON.parse(page.requests[0].body), { token: code });
    assert.equal(JSON.stringify(page.requests[0].headers).includes(code), false);
  }
});

test('without a usable code the server is not asked, and 112 is named', async () => {
  for (const address of ['/scan', '/scan#', '/scan#%', '/scan#<b>']) {
    const page = await scan(address);
    assert.equal(page.requests.length, 0, address);
    assert.equal(page.elements.personName.textContent, 'QR not valid');
    assert.match(page.elements.loadError.textContent, /no QR code in it.*call 112/);
  }
});

test('an unknown and a deleted code are explained, and the code is not logged', async () => {
  for (const [status, error] of [[404, 'User not found'], [410, 'The owner has deleted this QR code.']]) {
    const page = await scan(`/scan#${NEW}`, { reply: () => ({ ok: false, status, json: async () => ({ error }) }) });
    assert.equal(page.elements.personName.textContent, 'QR not valid');
    assert.match(page.elements.loadError.textContent, new RegExp(`${error}.*call 112`));
    assert.equal(page.logged.join().includes(NEW), false);
  }
});

test('a second QR in the same tab does not keep the first person on the page', async () => {
  const page = await scan(`/scan#${NEW}`);
  page.events.hashchange();
  assert.equal(page.reloads, 0); // the same code
  page.location.hash = `#${NEW.replace('Ab', 'Zz')}`;
  page.events.hashchange();
  assert.equal(page.reloads, 1);
});

test('no page puts a code into the address of a request', () => {
  const files = ['js', '.'].flatMap(folder => fs.readdirSync(path.join(FRONTEND, folder)).filter(name => /\.(js|html)$/.test(name)).map(name => path.join(FRONTEND, folder, name)));
  for (const file of files) {
    const source = fs.readFileSync(file, 'utf8');
    assert.doesNotMatch(source, /api\/users\/|api\/qr\/|\?token=['"`]|\?token=\$/, file);
    // Nothing that reports visits: it could send the whole address, with the part behind #
    assert.doesNotMatch(source, /gtag|google-analytics|googletagmanager|_vercel\/(insights|speed)|sendBeacon|plausible|sentry/i, file);
    for (const [, address] of source.matchAll(/<script[^>]+src="([^"]+)"/g)) assert.match(address, /^\/js\//, file);
  }
  for (const page of ['scan', 'qr', 'privacy-settings']) {
    const source = fs.readFileSync(path.join(FRONTEND, `${page}.html`), 'utf8');
    assert.ok(source.indexOf('/js/qr-link.js') > 0 && source.indexOf('/js/qr-link.js') < source.indexOf(`/js/${page}.js`), page);
  }
});
