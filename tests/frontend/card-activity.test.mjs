import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../../frontend/src/gate-pass-card.js', import.meta.url), 'utf8');

function card(language = 'en') {
  const elements = new Map();
  vm.runInNewContext(source.replace(/^import .*;\n/gm, ''), {
    LitElement: class {},
    css: () => '',
    html: (parts, ...values) => parts.reduce((result, part, index) => result + part + (values[index] ?? ''), ''),
    window: {},
    customElements: { get: (name) => elements.get(name), define: (name, value) => elements.set(name, value) },
  });
  const result = new (elements.get('gate-pass-card'))();
  result._hass = { language };
  return result;
}

for (const language of ['de', 'en']) {
  test(`activity distinguishes commands, movement, and final position (${language})`, () => {
    const view = card(language);
    const label = (item) => view._activityLabel(item, view._text);
    assert.equal(label({ event_type: 'command_sent', outcome: 'command_sent', confirmed: false, completed: false }),
      language === 'de' ? 'Befehl gesendet, Bewegung nicht überprüft' : 'Command sent, movement not checked');
    assert.equal(label({ event_type: 'used', outcome: 'motion_confirmed', confirmed: true, completed: true }),
      language === 'de' ? 'Torbewegung bestätigt' : 'Gate movement confirmed');
    assert.equal(label({ event_type: 'used', outcome: 'opened', confirmed: true, completed: true }),
      language === 'de' ? 'Tor vollständig geöffnet' : 'Gate fully open');
    assert.equal(label({ event_type: 'used', outcome: 'closed', confirmed: true, completed: true }),
      language === 'de' ? 'Tor vollständig geschlossen' : 'Gate fully closed');
    assert.equal(label({ event_type: 'used' }), language === 'de' ? 'Zugang verwendet' : 'Pass used');
    assert.equal(label({ event_type: 'unconfirmed', outcome: 'opened', confirmed: false, completed: false }),
      language === 'de' ? 'Torreaktion unbestätigt' : 'Gate response unconfirmed');
    assert.equal(label({ event_type: 'unconfirmed', outcome: 'action_failed', confirmed: false, completed: false }),
      language === 'de' ? 'Aktion meldete Fehler, Abschluss unbestätigt' : 'Action reported an error, completion unconfirmed');
    assert.equal(label({ event_type: 'unconfirmed', outcome: 'service_timeout', confirmed: false, completed: false }),
      language === 'de' ? 'Aktion ohne rechtzeitige Antwort, Abschluss unbestätigt' : 'Action timed out, completion unconfirmed');
  });

  test(`partial activity retains movement confirmation (${language})`, () => {
    const view = card(language);
    for (const outcome of ['target_unconfirmed', 'feedback_unavailable', 'feedback_inconsistent', 'action_failed', 'service_timeout', 'cancelled']) {
      const label = view._activityLabel({ event_type: 'partial', outcome, confirmed: true, completed: false }, view._text);
      assert.ok(label.startsWith(language === 'de' ? 'Torbewegung bestätigt · ' : 'Gate movement confirmed · '));
      assert.match(label, language === 'de' ? /unbestätigt|nicht bestätigt/ : /unconfirmed|not confirmed/);
    }
  });
}

test('attempt notifications refresh the selected access point and unsubscribe cleanly', async () => {
  const view = card();
  const handlers = new Map();
  let refreshes = 0;
  view._selectedAccessPoint = 'one';
  view._refresh = () => { refreshes++; };
  view._hass.connection = {
    subscribeEvents: async (handler, event) => {
      handlers.set(event, handler);
      return () => handlers.delete(event);
    },
  };
  await view._subscribe();
  handlers.get('gate_pass_attempted')({ data: { config_entry_id: 'other' } });
  assert.equal(refreshes, 0);
  handlers.get('gate_pass_attempted')({ data: { config_entry_id: 'one' } });
  assert.equal(refreshes, 1);
  view._unsubscribe();
  assert.equal(handlers.size, 0);
});
