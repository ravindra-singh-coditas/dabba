// Every action is written to the phone first, then sent. Sending again is always safe.
import { h, show, api, act, toast, T, hm, ist, offset, sawServerTime, Offline } from './lib.js';

const open = new Promise((ok, no) => {
  const r = indexedDB.open('dabba-rider', 1);
  r.onupgradeneeded = () => r.result.createObjectStore('events', { keyPath: 'event_id' });
  r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
});
const store = async (mode, fn) => { const db = await open; return new Promise((ok, no) => { const tx = db.transaction('events', mode, { durability: 'strict' }), q = fn(tx.objectStore('events')); tx.oncomplete = () => ok(q.result); tx.onerror = () => no(tx.error); }); };
const all = () => store('readonly', s => s.getAll());
const put = e => store('readwrite', s => s.put(e));

let route = JSON.parse(localStorage.route || 'null'), online = navigator.onLine, sending = false;

async function record(type, data) {
  const ev = { event_id: crypto.randomUUID(), type, device_time: new Date().toISOString(), clock_offset_ms: offset(), state: 'saved', rider: localStorage.name, ...data };
  await put(ev); await draw(); toast(T('Saved on phone')); sync();
}

async function sync() {
  if (sending) return; sending = true;
  try {
    for (;;) {
      const batch = (await all()).filter(e => e.state === 'saved').sort((a, b) => a.device_time < b.device_time ? -1 : 1).slice(0, 100);
      if (!batch.length) break;
      const r = await api('POST', '/delivery-events:batch', { events: batch.map(({ state, rider, message, label, ...e }) => e) });
      online = true; sawServerTime(r.server_time);
      for (const x of r.results) { const e = batch.find(b => b.event_id === x.event_id); if (e) await put({ ...e, state: x.status, message: x.message }); }
    }
    await refresh();
  } catch (e) { if (e instanceof Offline) online = false; else toast(e.message, true); }
  finally { sending = false; await draw(); }
}

async function refresh() {
  const r = await api('GET', '/riders/me/route'); online = true; sawServerTime(r.server_time);
  route = r; localStorage.route = JSON.stringify(r);
  const keep = Date.now() - 3 * 864e5;  // forget finished records after three days
  for (const e of await all()) if (e.state === 'received' && Date.parse(e.device_time) < keep) await store('readwrite', s => s.delete(e.event_id));
}

async function draw() {
  const evs = await all(), by = {};
  for (const e of evs) if (e.stop_id) (by[e.stop_id] ||= []).push(e);
  const saved = evs.filter(e => e.state === 'saved').length, got = evs.filter(e => e.state === 'received' && ist(new Date(e.device_time)) === ist(new Date())).length, bad = evs.filter(e => e.state === 'rejected');
  const stops = (route?.routes || []).flatMap(r => r.stops);
  const finished = s => s.done || (by[s.stop_id] || []).some(e => ['picked_up', 'dropped'].includes(e.type) && e.state !== 'rejected');
  const next = stops.find(s => !finished(s));
  const typed = document.activeElement?.tagName === 'INPUT' ? document.activeElement : null;
  if (typed && typed.value) return status(saved, got);  // do not wipe what the rider is typing
  show(h('h1', null, T('Today'), stops.length ? ` ${stops.filter(finished).length}/${stops.length}` : ''), h('div', { id: 'status' }),
    bad.length ? h('section', null, h('h3.bad', null, T('Needs attention')), bad.map(e => h('div.row', null, h('span.grow', null, `${e.label || e.type}: ${e.message}`), act('OK', async () => { await put({ ...e, state: 'seen' }); draw(); }, '.alt')))) : null,
    stops.length ? stops.map(s => card(s, finished(s), s === next, by[s.stop_id] || [])) : h('p', null, T('No route yet for today.')),
    boxBack(), act(T('Refresh route'), sync, '.alt'));
  status(saved, got);
}
function status(saved, got) {
  document.querySelector('#status')?.replaceChildren(h('p' + (saved ? '.wait' : '.soft'), { id: 'saved' }, `${saved} ${T('saved on phone')}`), h('p.ok', { id: 'received' }, `${got} ${T('received')}`), h('p' + (online ? '.soft' : '.bad'), { id: 'net' }, online ? T('Online') : T('No signal. You can keep going.')));
}

function card(s, done, isNext, evs) {
  const last = evs.at(-1), head = [h('h3', null, `${T(s.kind === 'pickup' ? 'Pick up' : 'Drop')}: ${s.title}`), s.address ? h('p', null, s.address) : null,
    h('p.soft', null, `${hm(s.planned_at)}, ${s.boxes} ${T('boxes')}`, s.to_collect.length ? `, ${s.to_collect.length} ${T('to collect')}: ${s.to_collect.join(', ')}` : '')];
  if (done) return h('div.card.done', { 'data-stop': s.stop_id }, head, h('p.ok', null, last?.state === 'saved' ? T('Saved on phone') : T('Received')));
  if (!isNext) return h('details.card', { 'data-stop': s.stop_id }, h('summary', null, `${T(s.kind === 'pickup' ? 'Pick up' : 'Drop')}: ${s.title}, ${hm(s.planned_at)}`), actions(s, evs));
  return h('div.card', { 'data-stop': s.stop_id }, head, actions(s, evs));
}
function actions(s, evs) {
  const boxes = h('input', { inputmode: 'text', autocapitalize: 'characters', placeholder: '118, 119' }), codes = () => boxes.value.split(/[\s,]+/).filter(Boolean);
  const boxField = h('label', null, T('Box numbers'), boxes), clear = () => { document.activeElement.blur(); };
  if (s.kind === 'pickup') return [evs.some(e => e.type === 'arrived') ? null : act(T('Arrived'), () => record('arrived', { stop_id: s.stop_id, label: s.title }), '.alt.big'), boxField,
    act(T('Picked up'), () => { const c = codes(); clear(); boxes.value = ''; return record('picked_up', { stop_id: s.stop_id, box_codes: c, label: s.title }); }, '.big')];
  const who = h('input', {});
  const drop = (place, recipient) => { const c = codes(); clear(); return record('dropped', { stop_id: s.stop_id, place, recipient, box_codes: c, label: s.title }); };
  return [boxField, act(T('Delivered'), () => drop('customer'), '.big'), h('label', null, T('Name at reception'), who),
    act(T('Left at reception'), () => { const n = who.value.trim(); if (!n) { who.focus(); throw new Error(T('Name at reception')); } return drop('reception', n); }, '.alt.big')];
}
function boxBack() {
  const i = h('input', { autocapitalize: 'characters' });
  return h('section', null, h('label', null, T('Box returned'), i), act(T('Save'), async () => { const c = i.value.trim(); if (!c) return; i.value = ''; i.blur(); await record('box_returned', { box_code: c, label: 'Box ' + c }); }, '.alt'));
}

export default async function () {
  navigator.storage?.persist?.();
  await draw(); await sync();
  addEventListener('online', sync); addEventListener('offline', () => { online = false; draw(); });
  setInterval(sync, 15000);
  document.addEventListener('visibilitychange', () => document.visibilityState === 'visible' && sync());
}
