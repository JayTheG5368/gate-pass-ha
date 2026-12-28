import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../../frontend/src/gate-pass-card.js', import.meta.url), 'utf8');
const url = 'https://example.invalid/guest/demo';

function fixture({ writeText, fail = false, response = { guest_url: url } }) {
  const elements = new Map();
  const context = {
    LitElement: class {}, css: () => '', html: () => '', window: {},
    navigator: writeText ? { clipboard: { writeText } } : {},
    FormData: class { get() { return null; } },
    QRCode: { toDataURL: async () => 'qr' },
    document: { execCommand: () => false },
    setTimeout() {}, clearTimeout() {},
    customElements: { get: key=>elements.get(key), define: (k,v)=>elements.set(k,v) },
  };
  vm.runInNewContext(source.replace(/^import .*;\n/gm, ''), context);
  const card = new (elements.get('gate-pass-card'))();
  let requests = 0;
  card._hass = { language: 'en', callWS: async () => {
    requests++;
    if (fail) throw new Error('Rejected');
    return { response };
  }};
  card._refresh = async () => {};
  card._validFromForm = () => null;
  return { card, context, count: () => requests, create: () => card._createPass({ preventDefault() {} }) };
}

test('copy once on successful creation and confirm only after permission resolves', async () => {
  let finish;
  const writes = [];
  const f = fixture({writeText: value => new Promise(resolve => {writes.push(value);finish=resolve;})});
  await f.create();
  assert.deepEqual(writes, [url]);
  assert.equal(f.card._notice, '');
  assert.equal(f.card._qrDataUrl, 'qr');
  finish();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(f.card._notice, 'Link copied');
  f.card._renderResult(f.card._text);
  assert.deepEqual(writes, [url]);
});

for (const writeText of [undefined, async () => { throw new Error('denied'); }]) {
  test('clipboard unavailable or denied keeps URL, QR and manual copy', async () => {
    const f = fixture({writeText});
    await f.create();
    assert.equal(f.count(), 1);
    assert.equal(f.card._newPass.guest_url, url);
    assert.equal(f.card._qrDataUrl, 'qr');
    assert.match(f.card._notice, /Copy link/);
    f.card.renderRoot = {querySelector: () => ({value:url,select(){}})};
    await f.card._copy(url);
    assert.match(f.card._notice, /Copy link/);
    f.context.document.execCommand = () => true;
    await f.card._copy(url);
    assert.equal(f.card._notice, 'Link copied');
    assert.equal(f.count(), 1);
  });
}

test('no write on failure or missing URL', async () => {
  let writes = 0;
  for (const fail of [true,false]) {
    const f = fixture({fail,response:{},writeText: () => writes++});
    await f.create();
    assert.equal(f.count(),1);
  }
  assert.equal(writes,0);
});
