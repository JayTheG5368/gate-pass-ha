import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../../frontend/src/gate-pass-card.js', import.meta.url), 'utf8');
function card() {
  const elements = new Map();
  vm.runInNewContext(source.replace(/^import .*;\n/gm, ''), {
    LitElement: class {}, css: () => '', html: () => '', window: {},
    customElements: { get: key=>elements.get(key), define: (k,v)=>elements.set(k,v) },
  });
  const result = new (elements.get('gate-pass-arrival-card'))();
  result.setConfig({});
  return result;
}

test('arrival form sends only personal choices and selected access point', async () => {
  const view = card();
  let payload;
  view._hass = { language:'de', callWS:async msg => {
    payload = msg;
    return {response:{points:[{config_entry_id:'a',rule:{attempt:10,phone:'old',enabled:true}}]}};
  }};
  await view.request();
  assert.equal(view.draft.phone,'old');
  view.draft.phone='new';
  await view.save({preventDefault(){}});
  assert.equal(payload.service,'resident_settings');
  assert.equal(payload.service_data.phone,'new');
  assert.equal(payload.service_data.config_entry_id,'a');
  assert.equal(payload.service_data.cooldown,10);
  assert.equal('attempt' in payload.service_data,false);
  assert.equal('user_id' in payload.service_data,false);
  assert.equal(view.message,'Gespeichert');
});

test('late response cannot restore previous user settings',async () => {
  const view = card();
  let finish;
  view._hass={user:{id:'a'},callWS:()=>new Promise(resolve=>{finish=resolve;})};
  const pending=view.request();
  view.hass={user:{id:'b'},callWS:async()=>({response:{points:[]}})};
  finish({response:{points:[{config_entry_id:'private'}]}});
  await pending;
  assert.equal(view.points.length,0);
  assert.equal(view.point,undefined);
});

test('one phone is suggested without enabling, several require a choice', () => {
  const view=card();
  const point={config_entry_id:'a',devices:[{id:'one',auto:true,notify:true}]};
  view.points=[point];
  view.select('a');
  assert.equal(view.draft.phone,'one');
  assert.equal(view.draft.enabled,false);
  point.devices.push({id:'two'});
  view.select('a');
  assert.equal(view.draft.phone,'');
  point.rule={phone:'lost',enabled:true};
  view.select('a');
  assert.equal(view.draft.enabled,false);
});

test('save only explicitly selected and permitted covers',async () => {
  const view=card();
  view.points=[{config_entry_id:'a',devices:[],targets:{primary:'Gate','cover.side':'Side'}}];
  view.select('a');
  const sent=[];
  view.request=async msg=>sent.push(msg);
  for(const targets of [[],['unknown'],['primary','cover.side']]){
    view.draft.targets=targets;
    await view.save({preventDefault(){}});
  }
  assert.equal(sent.length,1);
  assert.deepEqual(sent[0].targets,['primary','cover.side']);
});
