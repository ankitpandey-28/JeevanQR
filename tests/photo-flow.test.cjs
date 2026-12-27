// Run from the project folder: node --test tests/photo-flow.test.cjs
// The camera, network and WhatsApp windows are stand-ins here. This checks the
// logic only; docs/MOBILE_TESTING.md covers real phones and real uploads.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const PHOTO_URL = 'https://res.cloudinary.com/dxnr97voo/image/upload/v1/a.jpg';
const flush = () => new Promise(resolve => setImmediate(() => setImmediate(resolve)));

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
  };
}

// Run the real scan page scripts against a minimal page
async function scanPage(options = {}) {
  const page = { records: [], uploads: [], opened: [], streams: [], pixel: 200, online: true, windows: Infinity, gps: true, preset: 'test_preset', ...options };
  page.reply ??= () => ({ ok: true, status: 200, json: async () => ({ secure_url: PHOTO_URL, resource_type: 'image' }) });
  const elements = {};
  const events = {};
  const canvas = () => ({
    getContext: () => ({ drawImage() {}, getImageData: () => ({ data: [page.pixel, 0, 0, 255] }) }),
    toBlob: done => page.hangs || done(page.badBlob ? null : { size: 5000, type: 'image/jpeg' }),
    toDataURL: () => 'data:image/jpeg;base64,AA',
  });
  const mediaDevices = {
    async getUserMedia() {
      page.asked = (page.asked ?? 0) + 1;
      await page.permission; // an unanswered question, if a test sets one
      if (page.cameraError) throw Object.assign(new Error('browser text'), { name: page.cameraError });
      const track = {
        readyState: 'live', muted: false, listeners: {},
        addEventListener(type, run) { this.listeners[type] = run; },
        stop() { this.readyState = 'ended'; },
      };
      const stream = { track, getTracks: () => [track], getVideoTracks: () => [track] };
      page.streams.push(stream);
      return stream;
    },
  };
  const window = {
    CLOUDINARY_UPLOAD_URL: 'https://api.cloudinary.com/v1_1/dxnr97voo/image/upload',
    CLOUDINARY_UPLOAD_PRESET: page.preset,
    location: { pathname: '/scan/token', href: '', origin: 'https://site.example' },
    addEventListener(type, run) { events[type] = run; },
    open(url) { if (page.opened.length >= page.windows) return null; page.opened.push(url); return {}; },
  };
  const navigator = {
    get onLine() { return page.online; },
    mediaDevices: page.insecure ? undefined : mediaDevices,
    geolocation: {
      getCurrentPosition: (ok, fail) => (page.gps === 'waiting' ? undefined : page.gps
        ? ok({ coords: { latitude: 30, longitude: 76, accuracy: 5 } })
        : fail({ code: 1, message: 'denied' })),
    },
  };
  const document = {
    hidden: false,
    getElementById: id => (elements[id] ??= element()),
    createElement: tag => (tag === 'canvas' ? canvas() : element()),
    createTextNode: text => text,
  };
  const context = vm.createContext({
    window, navigator, document, atob, URL, AbortController,
    clearTimeout: timer => { if (timer) timer.stopped = true; },
    FormData: class { constructor() { this.fields = {}; } append(name, value) { this.fields[name] = value; } },
    fetch: async (url, request) => {
      if (String(url).endsWith('/photos')) { page.records.push({ url, body: JSON.parse(request.body) }); throw new Error('offline'); }
      if (String(url).endsWith('/photos/sign')) { if (page.ticket instanceof Error) throw page.ticket; return { ok: true, json: async () => page.ticket ?? { protected: false } }; }
      if (request && !String(url).endsWith('/api/scan')) { page.uploads.push({ url, fields: request.body.fields }); return page.reply(page.uploads.length); }
      if (page.details) return page.details(request);
      return {
        ok: true,
        json: async () => ({
          fullName: 'Ravi', bloodGroup: 'B+', governmentHelplines: page.helplines ?? [],
          emergencyContacts: [['Sunita', '9876543210'], ['Amit <b>', '9123456789'], ['Office', '100']]
            .map(([name, phone]) => ({ name, phoneEncoded: btoa(phone) })),
        }),
      };
    },
    console: { log() {}, warn() {}, error() {} },
    // Only these run, and at once. The others, such as the limit for the upload, would end what a test waits for
    setTimeout: (run, ms) => {
      const timer = { stopped: false };
      const runs = ms < 1000 || (ms === 3000 && page.retry) || ([12000, 30000].includes(ms) && page.gps === 'waiting') || page.late?.includes(ms);
      if (runs) setImmediate(() => { if (!timer.stopped) run(); });
      return timer;
    },
  });
  page.prepare?.(document.getElementById);
  for (const file of ['qr-link', 'whatsapp', 'emergency-camera', 'location-sharing', 'scan']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  await flush();
  page.el = document.getElementById;
  Object.assign(page.el('cameraVideo'), { play: async () => {}, videoWidth: 1280, videoHeight: 720, readyState: 4 });
  page.window = window;
  page.status = () => page.el('cameraStatus').textContent;
  page.hidden = id => page.el(id).classList.contains('hidden');
  page.open = () => page.el('cameraBtn').click();
  page.el('photoPublicBtn').classList.add('hidden'); // as in scan.html
  page.agree = () => page.el('photoPublicBtn').click();
  // Most tests are about what follows, so the person agrees to a public link
  page.capture = async () => {
    await page.el('captureBtn').click();
    if (!page.refuse && !page.hidden('photoPublicBtn')) await page.agree();
  };
  page.live = () => page.streams.filter(stream => stream.track.readyState === 'live').length;
  page.goOnline = () => { events.online(); return flush(); };
  page.hide = () => { document.hidden = true; events.visibilitychange(); };
  page.share = async (count = 3) => {
    page.el('photoShareStartBtn').click();
    page.el('photoContactList').children.slice(0, count).forEach(row => { row.children[0].checked = true; });
    await page.el('photoShareConfirmBtn').click();
  };
  page.buttons = () => page.el('photoStatus').children.filter(child => child.listeners.click);
  return page;
}

test('capture uploads one photo, turns the camera off and offers sharing', async () => {
  const page = await scanPage();
  await page.open();
  assert.equal(page.streams.length, 1); // the camera is opened once, not twice
  assert.equal(page.live(), 1);
  await page.capture();
  assert.equal(page.live(), 0);
  assert.equal(page.uploads.length, 1);
  assert.deepEqual(Object.keys(page.uploads[0].fields), ['file', 'upload_preset']); // no secret, no personal data
  assert.equal(page.uploads[0].fields.upload_preset, 'test_preset');
  assert.equal(page.hidden('photoShareActions'), false);
  assert.match(page.el('photoStatus').textContent, /Anyone who has the link/);
});

test('camera errors are explained and offer the phone camera app', async () => {
  for (const [name, text] of [['NotAllowedError', /permission was denied/], ['NotFoundError', /No camera/], ['NotReadableError', /another app/]]) {
    const page = await scanPage({ cameraError: name });
    page.el('nativeCameraBtn').classList.add('hidden');
    await page.open();
    assert.match(page.status(), text);
    assert.equal(page.hidden('nativeCameraBtn'), false);
    assert.equal(page.hidden('cameraBtn'), false);
    assert.equal(page.el('cameraBtn').disabled, false);
  }
  const insecure = await scanPage({ insecure: true });
  await insecure.open();
  assert.match(insecure.status(), /https/);
});

test('black, broken and frameless pictures are never uploaded', async () => {
  for (const problem of [{ pixel: 3 }, { badBlob: true }, { noFrame: true }]) {
    const page = await scanPage(problem);
    await page.open();
    if (problem.noFrame) page.el('cameraVideo').readyState = 1;
    await page.capture();
    assert.match(page.status(), /❌/);
    assert.equal(page.uploads.length, 0);
    assert.equal(page.live(), 1); // still open: try again at once
    Object.assign(page, { pixel: 200, badBlob: false });
    page.el('cameraVideo').readyState = 4;
    await page.capture();
    assert.equal(page.uploads.length, 1);
  }
});

test('a dark night photo is still accepted', async () => {
  const page = await scanPage({ pixel: 40 });
  await page.open();
  await page.capture();
  assert.equal(page.uploads.length, 1);
});

test('losing the camera closes the preview and it can be opened again', async () => {
  const page = await scanPage();
  await page.open();
  const { track } = page.streams[0];
  track.readyState = 'ended';
  track.listeners.ended();
  assert.match(page.status(), /camera stopped/);
  assert.equal(page.hidden('cameraPreview'), true);
  await page.open();
  page.streams[1].track.muted = true; // iPhone during a call
  await page.capture();
  assert.equal(page.uploads.length, 0);
  page.streams[1].track.muted = false;
  await page.capture();
  assert.equal(page.uploads.length, 1);
});

test('cancel and leaving the page turn the camera off', async () => {
  const page = await scanPage();
  await page.open();
  page.el('cancelCameraBtn').click();
  assert.equal(page.live(), 0);
  await page.open();
  page.hide();
  assert.equal(page.live(), 0);
  assert.equal(page.hidden('cameraBtn'), false);
});

test('a failed upload keeps the photo; sending again sends the same one, then never again', async () => {
  const failures = [
    () => { throw new Error('network'); },
    () => ({ ok: false, status: 400, json: async () => ({ error: { message: 'Upload preset not found' } }) }),
  ];
  const page = await scanPage();
  const good = page.reply;
  page.reply = count => (failures[count - 1] || good)();
  await page.open();
  await page.capture();
  assert.match(page.status(), /your photo is kept/);
  assert.equal(page.hidden('photoRetryBtn'), false);
  assert.equal(page.hidden('photoResult'), false);
  await page.el('photoPublicBtn').click();
  assert.match(page.status(), /Upload preset not found/);
  await Promise.all([page.el('photoPublicBtn').click(), page.el('photoPublicBtn').click()]); // double tap
  assert.equal(page.uploads.length, 3);
  assert.equal(page.uploads[0].fields.file, page.uploads[2].fields.file);
  await page.el('photoPublicBtn').click();
  assert.equal(page.uploads.length, 3);
  assert.equal(page.hidden('photoRetryBtn'), true);
});

test('only an https image link from our own Cloudinary account is accepted', async () => {
  for (const secure_url of [undefined, '', 'http://res.cloudinary.com/dxnr97voo/image/upload/a.jpg',
    'https://evil.example/dxnr97voo/image/upload/a.jpg', 'https://res.cloudinary.com/other/image/upload/a.jpg',
    'https://res.cloudinary.com.evil.example/dxnr97voo/image/upload/a.jpg', 'javascript:alert(1)']) {
    const page = await scanPage({ reply: () => ({ ok: true, status: 200, json: async () => ({ secure_url }) }) });
    await page.open();
    await page.capture();
    assert.match(page.status(), /did not return a valid photo link/, String(secure_url));
    assert.equal(page.hidden('photoRetryBtn'), false);
  }
});

test('a missing preset is explained when the server cannot store photos', async () => {
  for (const preset of ['', '<your_unsigned_upload_preset>', '<YOUR_UNSIGNED_UPLOAD_PRESET>']) {
    const page = await scanPage({ preset, reply: () => ({ ok: false, status: 503, json: async () => ({}) }) });
    await page.open();
    await page.capture();
    assert.equal(page.uploads[0].url, '/api/upload-photo');
    assert.match(page.status(), /Cloudinary upload preset is missing/);
  }
});

test('each contact gets a button with photo, location and patient details', async () => {
  const page = await scanPage({ windows: 1 });
  await page.open();
  await page.capture();
  await page.share();
  assert.equal(page.opened.length, 1);
  assert.equal(page.buttons().length, 2);
  page.windows = Infinity;
  page.buttons()[1].click();
  assert.deepEqual(page.opened.map(url => new URL(url).pathname), ['/919876543210', '/919123456789']);
  const text = new URL(page.opened[1]).searchParams.get('text');
  for (const part of [PHOTO_URL, 'https://maps.google.com/?q=30,76', 'Ravi', 'B+', 'Sunita, Amit <b>']) {
    assert.ok(text.includes(part), part);
  }
  assert.doesNotMatch(text, /9876543210|9123456789/); // numbers stay private
  assert.match(page.el('photoStatus').textContent, /not yet sent/);
  const failed = page.el('photoStatus').children.find(child => /Office/.test(child.textContent));
  assert.match(failed.textContent, /Not a valid Indian mobile number/);
  await page.share(1); // sharing again reuses the uploaded photo
  assert.equal(page.uploads.length, 1);
});

test('without location the photo is still shared and the helper is told', async () => {
  const page = await scanPage({ gps: false });
  await page.open();
  await page.capture();
  await page.share(1);
  assert.equal(page.opened.length, 1);
  assert.match(new URL(page.opened[0]).searchParams.get('text'), /Location not available/);
  assert.match(page.el('photoStatus').textContent, /Location was not available/);
});

test('going offline after the upload offers SMS for each contact', async () => {
  const page = await scanPage();
  await page.open();
  await page.capture();
  page.online = false;
  await page.share(2);
  assert.deepEqual(page.opened, []);
  page.buttons()[0].click();
  assert.match(page.window.location.href, /^sms:9876543210\?body=.*res\.cloudinary\.com/);
});

test('numbers saved with 91 are dialled with +91', async () => {
  const page = await scanPage();
  for (const [saved, dialled] of [['919876543210', 'tel:+919876543210'], ['9198765432', 'tel:9198765432'], ['09876543210', 'tel:09876543210'], ['112', 'tel:112']]) {
    page.window.callContact(btoa(saved));
    assert.equal(page.window.location.href, dialled);
  }
});

test('an unanswered location question does not hold back the photo', async () => {
  const page = await scanPage({ gps: 'waiting' });
  await page.open();
  await page.capture();
  await page.share(1);
  assert.equal(page.opened.length, 1);
  assert.match(page.el('photoStatus').textContent, /GPS took too long/);
});

test('denied location is explained when sharing a photo', async () => {
  const page = await scanPage({ gps: false });
  await page.open();
  await page.capture();
  await page.share(1);
  assert.match(page.el('photoStatus').textContent, /permission was denied/);
});

test('the scan page always has a 112 link that needs no script', () => {
  assert.match(fs.readFileSync(path.join(__dirname, '../frontend/scan.html'), 'utf8'), /<a href="tel:112"/);
});

test('cancelling while the camera question is open leaves the camera off', async () => {
  for (const leave of [page => page.el('cancelCameraBtn').click(), page => page.hide()]) {
    let answer;
    const page = await scanPage({ permission: new Promise(resolve => { answer = resolve; }) });
    const opening = page.open();
    leave(page);
    answer();
    await opening;
    assert.equal(page.live(), 0);
    assert.equal(page.hidden('cameraBtn'), false);
    assert.equal(page.hidden('cameraPreview'), true);
    await page.open(); // and it can be opened again
    assert.equal(page.live(), 1);
  }
});

test('a helpline in an invented QR cannot dial a phone settings code', async () => {
  const page = await scanPage({ helplines: [{ name: 'Police', number: '*21*9876543210#' }, { name: 'Toll free', number: '1800-11-4000' }] });
  const dial = index => {
    page.el('governmentHelplinesList').children[index].children[0].click();
    return page.window.location.href;
  };
  assert.doesNotMatch(dial(0), /[*#]|%2A|%23/i);
  assert.equal(dial(1), 'tel:1800114000');
});

test('no network is not called an invalid QR, and it loads once back online', async () => {
  for (const details of [() => { throw new TypeError('Failed to fetch'); }, () => ({ ok: false, status: 503, json: async () => ({}) })]) {
    const page = await scanPage({ details });
    assert.doesNotMatch(page.el('personName').textContent, /not valid/);
    assert.match(page.el('loadError').textContent, /112/);
    page.details = null;
    await page.goOnline();
    assert.equal(page.el('personName').textContent, 'Ravi');
    assert.equal(page.hidden('loadError'), true);
    assert.equal(page.el('locationBtn').disabled, false);
  }
  const unknown = await scanPage({ details: () => ({ ok: false, status: 404, json: async () => ({ error: 'User not found' }) }) });
  assert.match(unknown.el('personName').textContent, /not valid/);
});

test('an unanswered location question does not block location sharing for ever', async () => {
  const page = await scanPage({ gps: 'waiting' });
  const result = await Promise.race([
    page.el('locationBtn').click().then(() => 'finished'),
    new Promise(resolve => setTimeout(resolve, 300, 'stuck')),
  ]);
  assert.equal(result, 'finished');
  assert.match(page.el('locationStatus').textContent, /Location unavailable/);
  assert.equal(page.el('locationBtn').disabled, false);
});

test('an older QR that nobody can confirm shows a warning, a confirmed one does not', async () => {
  const contacts = [{ name: 'Sunita', phoneEncoded: btoa('9876543210') }];
  for (const verified of [false, true, undefined]) {
    const page = await scanPage({ prepare: el => el('olderQr').classList.add('hidden'), details: () => ({ ok: true, json: async () => ({ fullName: 'Ravi', bloodGroup: 'B+', emergencyContacts: contacts, governmentHelplines: [], verified }) }) });
    assert.equal(page.hidden('olderQr'), verified !== false);
    assert.equal(page.el('personName').textContent, 'Ravi'); // the details are shown in any case
  }
});

test('long names wrap and buttons are big enough to tap', () => {
  const css = fs.readFileSync(path.join(__dirname, '../frontend/css/styles.css'), 'utf8');
  assert.match(css, /body\s*{[^}]*overflow-wrap: anywhere/);
  assert.match(css, /\.btn-secondary\s*{[^}]*min-height: 44px/);
});

test('the server is told which photo belongs to the QR, and sharing does not wait for it', async () => {
  const answer = { secure_url: PHOTO_URL, resource_type: 'image', public_id: 'jeevanqr/a', version: 5, signature: 'f'.repeat(40) };
  const page = await scanPage({ reply: () => ({ ok: true, status: 200, json: async () => answer }) });
  await page.open();
  await page.capture();
  assert.equal(page.records.length, 1);
  assert.equal(page.records[0].url, '/api/scan/photos');
  assert.deepEqual(page.records[0].body, { token: 'token', publicId: 'jeevanqr/a', version: 5, signature: 'f'.repeat(40) });
  assert.match(page.status(), /ready to share/); // although the record could not be sent
});

test('an upload answer without a signature is still shared', async () => {
  const page = await scanPage();
  await page.open();
  await page.capture();
  assert.equal(page.records.length, 0);
  assert.match(page.status(), /ready to share/);
});

test('a database that is waking up is tried again, but not for ever', async () => {
  let tries = 0;
  const down = { ok: false, status: 503, json: async () => ({ error: 'waking up' }) };
  const page = await scanPage({ retry: true, details: () => { tries += 1; if (tries === 3) page.details = null; return down; } });
  for (let i = 0; i < 10; i += 1) await flush();
  assert.equal(page.el('personName').textContent, 'Ravi');
  assert.equal(page.hidden('loadError'), true);

  tries = 0;
  const dead = await scanPage({ retry: true, details: () => { tries += 1; return down; } });
  for (let i = 0; i < 20; i += 1) await flush();
  assert.equal(tries, 4);
  assert.match(dead.el('loadError').textContent, /112/);
});

const TICKET = {
  protected: true, viewPath: '/photo/abc', linkDays: 7,
  url: 'https://api.cloudinary.com/v1_1/dxnr97voo/image/upload',
  fields: { public_id: 'jeevanqr/1', type: 'authenticated', signature: 'aa' },
};
const kept = () => ({ ok: true, status: 200, json: async () => ({ public_id: 'jeevanqr/1', type: 'authenticated', bytes: 5000 }) });

test('a protected photo is shared only through our own link', async () => {
  const page = await scanPage({ ticket: TICKET, reply: kept });
  await page.open();
  await page.capture();
  assert.equal(page.uploads.length, 1);
  assert.equal(page.uploads[0].fields.signature, 'aa');
  assert.equal(page.uploads[0].fields.upload_preset, undefined);
  assert.match(page.el('photoStatus').textContent, /for 7 days/);
  await page.share(1);
  const message = decodeURIComponent(page.opened[0]);
  assert.match(message, /https:\/\/site\.example\/photo\/abc/);
  assert.doesNotMatch(message, /cloudinary/);
});

test('if protection is not possible nothing is sent until the person agrees to a public link', async () => {
  const refused = n => (n === 1 ? { ok: false, status: 401, json: async () => ({}) }
    : { ok: true, status: 200, json: async () => ({ secure_url: PHOTO_URL, resource_type: 'image' }) });
  for (const [options, uploads] of [
    [{ ticket: TICKET, reply: refused }, 1],
    [{ ticket: new Error('offline') }, 0],
    [{ ticket: { ...TICKET, url: 'https://evil.example/upload' } }, 0],
    [{}, 0], // no Cloudinary secret on the server
  ]) {
    const page = await scanPage({ ...options, refuse: true });
    await page.open();
    await page.capture();
    assert.equal(page.uploads.length, uploads);
    assert.ok(page.uploads.every(({ fields }) => !fields.upload_preset));
    assert.match(page.status(), /not sent/);
    assert.equal(page.el('photoStatus').textContent, '');
    assert.equal(page.hidden('photoShareActions'), true);
    assert.equal(page.hidden('photoRetryBtn'), false);
    assert.equal(page.hidden('photoPublicBtn'), false);

    await page.agree();
    assert.equal(page.uploads.length, uploads + 1);
    assert.ok(page.uploads.every(({ url }) => url.startsWith('https://api.cloudinary.com/v1_1/dxnr97voo/')));
    assert.match(page.el('photoStatus').textContent, /Anyone who has the link/);
    assert.equal(page.hidden('photoPublicBtn'), true);
  }
});

test('Retry tries the protected upload again, never the public one', async () => {
  const page = await scanPage({ ticket: TICKET, refuse: true, reply: n => (n === 1 ? { ok: false, status: 500, json: async () => ({}) } : kept()) });
  await page.open();
  await page.capture();
  await page.el('photoRetryBtn').click();
  assert.equal(page.uploads.length, 2);
  assert.ok(page.uploads.every(({ fields }) => !fields.upload_preset));
  assert.match(page.el('photoStatus').textContent, /for 7 days/);
  assert.equal(page.hidden('photoPublicBtn'), true);
});

const never = () => new Promise(() => {});
const [SLOW, GIVE_UP, PHOTO_WORK, LOADING] = [5000, 20000, 15000, 15000]; // the limits in scan.js and emergency-camera.js
const usable = page => {
  assert.equal(page.el('cameraBtn').disabled, false);
  assert.equal(page.hidden('cameraBtn'), false);
  assert.equal(page.hidden('cameraPreview'), true);
  assert.equal(page.live(), 0);
};

test('a camera that never answers is given up, and the phone camera app is offered', async () => {
  const page = await scanPage({ permission: never(), late: [GIVE_UP] });
  page.el('nativeCameraBtn').classList.add('hidden');
  await page.open();
  assert.match(page.status(), /did not open in time/);
  assert.equal(page.hidden('nativeCameraBtn'), false);
  usable(page);
  page.permission = null;
  await page.open(); // and the same button works again
  assert.equal(page.live(), 1);
  assert.match(page.status(), /Camera ready/);
});

test('a picture that never starts is given up too, and the camera is turned off', async () => {
  const page = await scanPage({ late: [GIVE_UP] });
  page.el('cameraVideo').play = never;
  await page.open();
  assert.match(page.status(), /did not open in time/);
  assert.equal(page.streams.length, 1);
  usable(page);
});

test('a camera allowed only after the time is over does not stay on', async () => {
  let answer;
  const page = await scanPage({ permission: new Promise(resolve => { answer = resolve; }), late: [GIVE_UP] });
  await page.open();
  answer();
  await flush();
  assert.equal(page.streams.length, 1);
  usable(page);
});

test('while the camera is slow the phone camera app is offered, and waiting goes on', async () => {
  let answer;
  const page = await scanPage({ permission: new Promise(resolve => { answer = resolve; }), late: [SLOW] });
  page.el('nativeCameraBtn').classList.add('hidden');
  const opening = page.open();
  await flush();
  assert.match(page.status(), /still opening/);
  assert.equal(page.hidden('nativeCameraBtn'), false);
  assert.equal(page.el('cameraBtn').disabled, true); // one question at a time
  answer();
  await opening;
  assert.match(page.status(), /Camera ready/);
  assert.equal(page.hidden('nativeCameraBtn'), true);
  assert.equal(page.live(), 1);
});

test('the limits do nothing to a camera that opened in time', async () => {
  const page = await scanPage({ late: [SLOW, GIVE_UP] });
  await page.open();
  await flush();
  assert.match(page.status(), /Camera ready/);
  assert.equal(page.live(), 1);
});

test('Cancel frees the button at once, even if the browser never answers', async () => {
  for (const leave of [page => page.el('cancelCameraBtn').click(), page => page.hide()]) {
    const page = await scanPage({ permission: never() });
    page.open();
    leave(page);
    await flush();
    usable(page);
    page.permission = null;
    await page.open();
    assert.equal(page.live(), 1);
  }
});

test('the phone camera app can be used while the live camera hangs', async () => {
  const page = await scanPage({ permission: never(), ticket: { protected: false }, refuse: true });
  page.open();
  const { EmergencyCameraService } = page.window;
  EmergencyCameraService.prototype.pickPhoto = function pickPhoto() {
    return this.savePhoto({}, 1600, 1200); // the file dialog itself needs a real phone
  };
  await page.el('nativeCameraBtn').click();
  usable(page);
  assert.equal(page.hidden('photoResult'), false);
  assert.match(page.status(), /not sent/); // it reached the upload
});

test('a photo that the browser never finishes is given up, and capturing is possible again', async () => {
  const page = await scanPage({ hangs: true, late: [PHOTO_WORK] });
  await page.open();
  await page.capture();
  assert.match(page.status(), /could not be read/);
  assert.equal(page.el('captureBtn').disabled, false);
  assert.equal(page.uploads.length, 0);
  page.hangs = false;
  await page.capture();
  assert.equal(page.uploads.length, 1);
});

test('before the details are loaded the page says so and does not ask for the camera', async () => {
  let answer;
  const page = await scanPage({ details: () => new Promise(resolve => { answer = resolve; }) });
  assert.equal(page.el('cameraBtn').disabled, true);
  assert.match(page.status(), /Loading the details/);
  await page.open(); // a tap that gets through all the same
  assert.match(page.status(), /Loading the details/);
  assert.doesNotMatch(page.status(), /not available/);
  assert.equal(page.asked, undefined);
  answer({ ok: true, json: async () => ({ fullName: 'Ravi', bloodGroup: 'B+', governmentHelplines: [], emergencyContacts: [] }) });
  await flush();
  assert.equal(page.el('cameraBtn').disabled, false);
  assert.equal(page.status(), '');
  await page.open();
  assert.equal(page.live(), 1);
});

test('loading never says "loading" for ever', async () => {
  // A server that does not answer: the request is ended, and tried again
  let tries = 0;
  const silent = ({ signal }) => new Promise((resolve, reject) => { tries += 1; signal.addEventListener('abort', () => reject(new Error('aborted'))); });
  const page = await scanPage({ details: silent, retry: true, late: [LOADING] });
  for (let i = 0; i < 40; i += 1) await flush();
  assert.equal(tries, 4);
  assert.match(page.el('loadError').textContent, /112/);
  assert.match(page.status(), /only after the details have loaded/);

  page.details = null;
  await page.goOnline();
  assert.equal(page.el('cameraBtn').disabled, false);
  assert.equal(page.status(), '');

  const unknown = await scanPage({ details: () => ({ ok: false, status: 404, json: async () => ({ error: 'User not found' }) }) });
  assert.match(unknown.status(), /only after the details have loaded/);
});

// Every request for the details waits until the test answers it
async function loadingPage(options = {}) {
  const requests = [];
  const page = await scanPage({
    ...options,
    details: ({ signal }) => new Promise((resolve, reject) => {
      requests.push({ fail: () => reject(new Error('offline')), answer: () => resolve({ ok: true, json: async () => ({
        fullName: 'Ravi', bloodGroup: 'B+', governmentHelplines: [], emergencyContacts: [{ name: 'Sunita', phoneEncoded: btoa('9876543210') }],
      }) }) });
      signal.addEventListener('abort', () => reject(new Error('aborted')));
    }),
  });
  const contacts = () => page.el('emergencyContactsList').children.length;
  return { page, requests, contacts };
}

test('coming back online while the details load starts no second request that could remove them', async () => {
  const { page, requests, contacts } = await loadingPage();
  await page.goOnline();
  await page.goOnline();
  requests[0].answer();
  await flush();
  requests.slice(1).forEach(request => request.fail()); // what emptied the page before
  await flush();
  assert.equal(contacts(), 1);
  assert.equal(page.el('personName').textContent, 'Ravi');
  assert.equal(page.status(), '');
  assert.equal(requests.length, 1);
  await page.goOnline(); // loaded: nothing to do any more
  assert.equal(requests.length, 1);
});

test('the next try after a failure does not overlap with the one after coming back online', async () => {
  const { page, requests, contacts } = await loadingPage({ retry: true });
  requests[0].fail();
  for (let i = 0; i < 10; i += 1) await null; // the failure is noticed, the next try is only planned
  await page.goOnline();
  await flush();
  assert.equal(requests.length, 2);
  requests[1].answer();
  await flush();
  assert.equal(contacts(), 1);
  assert.equal(page.status(), '');
});

test('Cancel turns the camera off, also if the connection came back while loading', async () => {
  const { page, requests, contacts } = await loadingPage();
  await page.goOnline();
  requests[0].answer();
  await flush();
  await page.open();
  assert.equal(page.live(), 1);
  requests.slice(1).forEach(request => request.answer()); // what replaced the camera before
  await page.goOnline();
  assert.match(page.status(), /Camera ready/);
  page.el('cancelCameraBtn').click();
  usable(page);
  assert.equal(contacts(), 1);
});

test('a request that got stuck before the connection came back is ended and tried again', async () => {
  const { page, requests, contacts } = await loadingPage({ retry: true, late: [4000] });
  await page.goOnline();
  await flush();
  await flush();
  assert.equal(requests.length, 2);
  requests[1].answer();
  await flush();
  assert.equal(contacts(), 1);
  assert.equal(page.el('cameraBtn').disabled, false);
  assert.equal(page.hidden('loadError'), true);
});
