import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../../custom_components/gate_pass/server.py', import.meta.url), 'utf8');
const script = source.match(/<script>([\s\S]*?)<\/script>/)[1];

async function page(remaining, scheduled = false, options = {}) {
  const elements = new Map();
  const timers = [];
  let statusCalls = 0;
  let openCalls = 0;
  let pollCalls = 0;
  const result = {
    success: true, outcome: 'motion_confirmed', confirmed: true, completed: true,
    consumed: true, message: 'Torbewegung bestätigt.', remaining_uses: remaining,
    ...options.result,
  };
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, {
      textContent: '', disabled: true, handlers: {},
      addEventListener(type, fn) { this.handlers[type] = fn; },
      setAttribute() {}, close() {}, showModal() {},
    });
    return elements.get(id);
  };
  vm.runInNewContext(script, {
    document: { getElementById: element, documentElement: { dataset: {} } },
    window: { matchMedia: () => ({ matches: false, addEventListener() {} }) },
    location: { pathname: '/gate-pass/guest/one/pass/secret' },
    setTimeout: (fn) => timers.push(fn),
    fetch: async (url) => {
      if (url.endsWith('/open')) {
        openCalls++;
        if (options.networkError) throw new Error('Verbindung verloren; bitte Tor prüfen.');
        return options.pending
          ? { ok: true, status: 202, json: async () => ({ pending: true, operation_id: 'operation' }) }
          : { ok: true, status: 200, json: async () => result };
      }
      if (url.includes('/result/')) {
        pollCalls++;
        const pending = pollCalls === 1;
        return {
          ok: true, status: pending ? 202 : 200,
          json: async () => pending
            ? { pending: true, confirmed: true, message: 'Torbewegung bestätigt – warte auf Zielendlage.' }
            : result,
        };
      }
      statusCalls++;
      const future = scheduled && statusCalls === 1;
      return {
        ok: !future, status: future ? 425 : 200,
        json: async () => ({
          valid_from: new Date(Date.now() + 1000).toISOString(),
          expires_at: new Date(Date.now() + 3600000).toISOString(),
          action_label: 'Open', access_name: 'Garage', label: 'Guest', remaining_uses: remaining,
          feedback_enabled: options.feedbackEnabled !== false,
        }),
      };
    },
  });
  await new Promise(setImmediate);
  return { element, timers, opens: () => openCalls, polls: () => pollCalls };
}

for (const remaining of [1, null, 0]) {
  test(`successful use with ${remaining} remaining`, async () => {
    const browser = await page(remaining);
    const button = browser.element('openButton');
    assert.equal(button.disabled, false);
    await browser.element('confirmButton').handlers.click();
    assert.equal(button.disabled, remaining === 0);
    assert.match(browser.element('status').textContent, /Torbewegung bestätigt/);
    assert.equal(browser.element('status').className, 'status success');
    if (remaining !== 0) {
      await browser.element('confirmButton').handlers.click();
      assert.equal(browser.opens(), 2);
    }
  });
}

test('scheduled pass refreshes and enables itself once active', async () => {
  const browser = await page(1, true);
  assert.equal(browser.element('openButton').disabled, true);
  assert.equal(browser.timers.length, 1);
  await browser.timers[0]();
  assert.equal(browser.element('openButton').disabled, false);
});

test('unmonitored command stays neutral instead of claiming movement', async () => {
  const browser = await page(1, false, {
    feedbackEnabled: false,
    result: {
      outcome: 'command_sent', success: false, confirmed: false, completed: false,
      message: 'Befehl gesendet – Bewegung nicht überprüft.',
    },
  });
  await browser.element('confirmButton').handlers.click();
  assert.equal(browser.element('status').className, 'status');
  assert.match(browser.element('status').textContent, /nicht überprüft/);
  assert.equal(browser.element('openButton').disabled, false);
});

for (const [outcome, confirmed, message] of [
  ['movement_unconfirmed', false, 'Keine Torbewegung bestätigt. Bitte Tor prüfen.'],
  ['target_unconfirmed', true, 'Torbewegung bestätigt, Zielendlage nicht bestätigt. Bitte Tor prüfen.'],
  ['feedback_unavailable', false, 'Rückmeldung nicht verfügbar. Bitte Tor prüfen.'],
]) {
  test(`${outcome} disables another impulse and never displays green success`, async () => {
    const browser = await page(1, false, {
      result: { outcome, confirmed, message, success: false, completed: false },
    });
    await browser.element('confirmButton').handlers.click();
    assert.equal(browser.element('status').className, 'status error');
    assert.equal(browser.element('status').textContent, message);
    assert.equal(browser.element('openButton').disabled, true);
    await browser.element('confirmButton').handlers.click();
    assert.equal(browser.opens(), 1);
  });
}

test('a pre-dispatch failure preserves the remaining attempt', async () => {
  const browser = await page(1, false, {
    result: {
      outcome: 'actuator_unavailable', confirmed: false, completed: false,
      consumed: false, success: false, message: 'Torsteuerung nicht verfügbar.',
    },
  });
  await browser.element('confirmButton').handlers.click();
  assert.equal(browser.element('status').className, 'status error');
  assert.equal(browser.element('openButton').disabled, false);
  assert.equal(browser.element('uses').textContent, '1 Nutzung(en)');
});

test('network failure cannot submit another physical command automatically or by double-click', async () => {
  const browser = await page(1, false, { networkError: true });
  await browser.element('confirmButton').handlers.click();
  assert.equal(browser.element('openButton').disabled, true);
  await browser.element('confirmButton').handlers.click();
  assert.equal(browser.opens(), 1);
  assert.equal(browser.timers.length, 0);
});

test('background result polling shows movement before final target confirmation', async () => {
  const browser = await page(0, false, {
    pending: true,
    result: { outcome: 'opened', message: 'Tor vollständig geöffnet.' },
  });
  const submission = browser.element('confirmButton').handlers.click();
  await new Promise(setImmediate);
  assert.equal(browser.element('openButton').disabled, true);
  await browser.element('confirmButton').handlers.click();
  assert.equal(browser.opens(), 1);
  browser.timers.shift()();
  await new Promise(setImmediate);
  assert.match(browser.element('status').textContent, /warte auf Zielendlage/);
  assert.equal(browser.element('status').className, 'status');
  browser.timers.shift()();
  await submission;
  assert.equal(browser.polls(), 2);
  assert.equal(browser.opens(), 1);
  assert.equal(browser.element('status').textContent, 'Tor vollständig geöffnet.');
  assert.equal(browser.element('status').className, 'status success');
  assert.equal(browser.element('openButton').disabled, true);
  assert.equal(browser.element('uses').textContent, '0 Nutzung(en)');
});
