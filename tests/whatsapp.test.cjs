// Run from the project folder: node --test tests/whatsapp.test.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Load the real browser scripts with a stand-in window that records opened links
function load() {
  const opened = [];
  const window = { open: url => { opened.push(url); return {}; }, location: {} };
  const context = vm.createContext({ window, navigator: { onLine: true }, console, setTimeout: run => run() });
  for (const file of ['whatsapp', 'emergency-camera', 'location-sharing']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  const location = new window.LocationSharingService();
  location.locationData = { mapsUrl: 'https://maps.google.com/?q=1,2', accuracy: 5, timestamp: 0 };
  const camera = new window.EmergencyCameraService();
  return {
    window,
    opened,
    share: {
      photo: contacts => camera.sharePhotoOnline('Ravi', contacts, 'Help & hurry', 'https://example.com/p'),
      location: contacts => location.shareLocationOnline('Ravi', contacts),
    },
    location,
  };
}
const { toWhatsAppNumber } = load().window;

test('10-digit numbers get the country code', () => {
  for (const phone of ['9876543210', '6000000000', '98765 43210', '98765-43210', ' 9876543210 ']) {
    assert.match(toWhatsAppNumber(phone), /^91[6-9]\d{9}$/, phone);
  }
  assert.equal(toWhatsAppNumber('9876543210'), '919876543210');
  // A 10-digit number may itself start with 91
  assert.equal(toWhatsAppNumber('9198765432'), '919198765432');
});

test('+91, 91 and 0 prefixes are not duplicated', () => {
  for (const phone of ['+919876543210', '+91 98765 43210', '+91-98765-43210', '919876543210', '91 98765 43210', '09876543210']) {
    assert.equal(toWhatsAppNumber(phone), '919876543210', phone);
  }
});

test('invalid numbers are rejected with a clear error that hides the number', () => {
  for (const phone of ['', '   ', null, undefined, 'abc', '9876543210x', '112', '12345', '987654321', '98765432101',
    '1234567890', '5876543210', '911234567890', '9191987654321', '+9876543210', '+14155550123', '14155550123', '98765+43210']) {
    assert.throws(() => toWhatsAppNumber(phone), error => {
      assert.match(error.message, /Not a valid Indian mobile number/);
      return !phone || !phone.trim() || !error.message.includes(phone);
    }, String(phone));
  }
});

for (const kind of ['photo', 'location']) {
  test(`${kind} sharing opens the right chats, reports bad numbers and leaves contacts unchanged`, async () => {
    const { share, opened } = load();
    const contacts = [
      { name: 'Sunita', phone: '9876543210' },
      { name: 'Police', phone: '100' },
      { name: 'Amit', phone: '+91 91234 56789' },
    ];
    const before = structuredClone(contacts);
    const result = await share[kind](contacts);
    assert.deepEqual(opened.map(url => new URL(url).pathname), ['/919876543210', '/919123456789']);
    assert.ok(new URL(opened[0]).searchParams.get('text'));
    assert.match(result.message, /for 2 selected/);
    assert.deepEqual(Array.from(result.results).filter(r => r.status === 'failed').map(r => r.contact), ['Police']);
    assert.deepEqual(contacts, before);
  });

  test(`${kind} sharing fails clearly when no number is usable`, async () => {
    const { share, opened } = load();
    await assert.rejects(share[kind]([{ name: 'Police', phone: '100' }]), /Police: Not a valid Indian mobile number/);
    assert.deepEqual(opened, []);
  });
}

test('SMS links keep the stored number', () => {
  const [link] = load().location.generateSMSLinks('Ravi', [{ name: 'Sunita', phone: '9876543210' }]);
  assert.ok(link.smsUrl.startsWith('sms:9876543210?'));
});
