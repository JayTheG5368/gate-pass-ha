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
  result._config = { default_duration: 1, default_max_uses: 1 };
  return result;
}

for (const language of ['de', 'en']) {
  for (const restricted of [true, false]) {
    test(`creation form shows scoped active/scheduled link capacity (${language}, restricted=${restricted})`, () => {
      const view = card(language);
      view._creationLimits = { max_active_passes: 20, restricted };
      const future = new Date(Date.now() + 3600000).toISOString();
      const past = new Date(Date.now() - 3600000).toISOString();
      const valid = { active: true, expires_at: future, max_uses: 1, use_count: 0 };
      view._passes = [
        valid,
        { ...valid, valid_from: future },
        { ...valid, expires_at: past },
        { ...valid, active: false },
        { ...valid, use_count: 1 },
      ];
      const hint = view._renderForm(view._text).match(/<p class="capacity-hint">([^<]*)<\/p>/)?.[1];
      assert.equal(typeof hint, 'string');
      assert.match(hint, /2 \/ 20/);
      assert.match(hint, restricted ? (language === 'de' ? /Deine aktiven/ : /Your active/)
        : (language === 'de' ? /an diesem Zugangspunkt/ : /at this access point/));
    });
  }

  test(`server quota errors explain the relevant cap (${language})`, () => {
    const view = card(language);
    const error = {
      translation_domain: 'gate_pass',
      translation_key: 'creator_limit',
      translation_placeholders: { limit: '7' },
      message: 'fallback',
    };
    const creator = view._creationError(error);
    assert.match(creator, /7/);
    assert.match(creator, language === 'de' ? /eigenen aktiven oder geplanten/ : /own active or scheduled/);
    assert.match(creator, language === 'de' ? /Widerrufe/ : /Revoke/);
    const global = view._creationError({ ...error, translation_key: 'access_point_limit' });
    assert.match(global, language === 'de' ? /Zugangspunkt/ : /access point/);
    assert.match(global, language === 'de' ? /Administrator/ : /administrator/);
    assert.equal(view._creationError({ ...error, translation_key: '__proto__' }), 'fallback');
    assert.equal(view._creationError({ ...error, translation_domain: 'other' }), 'fallback');
  });
}

test('older servers without active-pass metadata do not show an invented cap', () => {
  const view = card();
  view._creationLimits = { max_duration_hours: 720, max_uses: 1000 };
  assert.doesNotMatch(view._renderForm(view._text), /class="capacity-hint"/);
});

test('refresh adopts changed server-side limits without reloading the card', async () => {
  const view = card();
  view._selectedAccessPoint = 'one';
  view._creationLimits = { max_active_passes: 20, restricted: true };
  view._hass.callWS = async ({ service }) => ({ response: service === 'list_passes'
    ? { passes: [], creation_limits: { max_active_passes: 7, restricted: true } }
    : { activity: [] } });
  await view._refresh();
  assert.equal(view._creationLimits.max_active_passes, 7);
});
