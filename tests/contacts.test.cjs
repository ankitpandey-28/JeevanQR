// Run from the project folder: node --test tests/contacts.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Run a registration page script with rows of [name, number] already typed in
function formPage(script, rowClass, rows) {
  const values = { userData: '{"fullName":"Ravi"}' };
  const elements = {};
  const items = rows.map(([name, number]) => ({
    querySelector: selector => ({ value: selector.endsWith('-name') ? name : number }),
  }));
  const el = id => (elements[id] ??= {
    textContent: '', innerHTML: '', listeners: {}, classList: { add() {}, remove() {} }, appendChild() {},
    querySelector: () => null, querySelectorAll: selector => (selector === rowClass ? items : []),
    addEventListener(type, run) { this.listeners[type] = run; },
  });
  const window = { location: { href: '' } };
  const field = () => ({ dataset: {}, querySelector: () => ({}) });
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/js', script), 'utf8'), {
    window, console, document: { getElementById: el, createElement: field },
    sessionStorage: { getItem: key => values[key] ?? null, setItem(key, value) { values[key] = value; } },
    fetch: async () => { window.sent = true; return { ok: false, json: async () => ({}) }; },
  });
  return { el, values, window };
}

test('Back keeps the contacts that were typed', () => {
  const page = formPage('emergency-contacts.js', '.contact-item', [['Sunita', '9876543210'], ['Amit', '']]);
  page.el('backBtn').listeners.click();
  assert.equal(page.window.location.href, '/');
  assert.deepEqual(JSON.parse(page.values.emergencyContacts), [{ name: 'Sunita', phone: '9876543210' }, { name: 'Amit', phone: '' }]);
});

test('Back with nothing typed saves nothing', () => {
  const page = formPage('emergency-contacts.js', '.contact-item', [['', '']]);
  page.el('backBtn').listeners.click();
  assert.equal(page.values.emergencyContacts, undefined);
});

test('a foreign helpline is refused before anything is sent', async () => {
  for (const [number, sent] of [['+14155550123', undefined], ['1033', true], ['+911123456789', true]]) {
    const page = formPage('government-helplines.js', '.helpline-item', [['Help', number]]);
    await page.el('generateBtn').listeners.click();
    assert.equal(page.window.sent, sent, number);
  }
});
