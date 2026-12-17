import { $, h, show, api, act, sure, field, val, toast, day, hm, ist, addDays, rs } from './lib.js';

let d, busy;
export default async function draw() {
  $('#main').className = 'wide'; d ||= ist();
  const [o, dis, conf] = await Promise.all([api('GET', `/ops/today?date=${d}`), api('GET', '/ops/disputes'), api('GET', '/ops/settings')]);
  const st = o.by_status, reason = () => h('input', { placeholder: 'Reason', 'aria-label': 'Reason' }), approved = o.cooks.filter(c => c.status === 'approved');
  const cookSel = () => h('select', { 'aria-label': 'Cook' }, approved.filter(c => !c.out).map(c => h('option', { value: c.id }, `${c.kitchen} (${(c.standby ?? 0) + (c.freed ?? 0)} free)`)));
  const post = (p, b, m) => async () => { await api('POST', p, b()); toast(m); await draw(); };
  const date = h('input', { type: 'date', value: d, 'aria-label': 'Day', onchange: e => { d = e.target.value; draw(); } });
  show(h('div.row', null, h('h1.grow', null, `${day(o.date)}, ${hm(o.now)}`), h('span', null, date)),
    h('section', null, h('div.row', null, [['meals', o.meals], ['delivered', st.delivered || 0], ['on the way', st.picked_up || 0], ['need a cook', (st.needs_backup || 0) + (st.unfulfilled || 0)], ['skipped', st.skipped || 0]].map(([l, n]) => h('p.grow', null, h('b', null, n), ' ', l)))),
    h('h2', null, 'Needs attention'), o.alerts.length ? h('section.scroll', null, h('table', { id: 'alerts' }, h('thead', null, h('tr', null, ['Act by', 'Problem', 'Meals', 'What you did'].map(x => h('th', null, x)))), h('tbody', null, o.alerts.map(a => { const r = reason(); return h('tr', null, h('td' + (a.act_by && Date.parse(a.act_by) - Date.parse(o.now) < 36e5 ? '.bad' : ''), null, a.act_by ? hm(a.act_by) : ''), h('td', null, a.title, a.details.customers ? h('p.soft', null, a.details.customers.join(', ')) : null), h('td', null, a.meals || ''),
      h('td', null, a.kind === 'trial_review' ? h('div.row', null, r, act('Approve', post(`/ops/trials/${a.details.claim_id}/review`, () => ({ approve: true, reason: val(r) }), 'Trial approved')), act('Refuse', post(`/ops/trials/${a.details.claim_id}/review`, () => ({ approve: false, reason: val(r) }), 'Trial refused'), '.alt')) : h('div.row', null, r, act('Mark done', post(`/ops/alerts/${a.id}/resolve`, () => ({ reason: val(r) }), 'Done'), '.alt')))); })))) : h('p.ok', null, 'Nothing needs you right now.'),
    o.unplaced.length ? [h('h2', null, 'People without a cook'), h('section', null, o.unplaced.map(m => { const c = cookSel(), r = reason(); return h('div.row', null, h('span.grow', null, `${m.name}, was with ${m.from_cook}`), c, r, act('Reassign', post(`/ops/meals/${m.id}/reassign`, () => ({ cook_id: +c.value, reason: val(r) }), 'Moved'))); }))] : null,
    dis.disputes.length ? [h('h2', null, 'Disputes'), h('section', null, dis.disputes.map(x => { const r = reason(); return h('div', null, h('p', null, `${x.kitchen}, ${day(x.date)}, ${rs(x.cook_share_paise)}: "${x.reason}" ${x.explanation}`), h('div.row', null, r, act('Return the money', post(`/ops/disputes/${x.id}/decide`, () => ({ uphold: true, reason: val(r) }), 'Returned')), act('Keep the charge', post(`/ops/disputes/${x.id}/decide`, () => ({ uphold: false, reason: val(r) }), 'Kept'), '.alt'))); }))] : null,
    h('h2', null, 'Cooks'), h('section.scroll', null, h('table', null, h('thead', null, h('tr', null, ['Kitchen', 'Booked', 'Limit', 'Standby', 'Status', ''].map(x => h('th', null, x)))), h('tbody', null, o.cooks.map(c => { const r = reason(); return h('tr', null, h('td', null, c.kitchen), h('td', null, c.reserved ?? ''), h('td', null, c.limit ?? ''), h('td', null, (c.standby ?? 0) + (c.freed ?? 0)), h('td', null, c.status !== 'approved' ? h('span.bad', null, c.status) : c.out ? h('span.bad', null, 'Not cooking') : c.ready_at ? h('span.ok', null, 'Ready') : c.confirmed_at ? h('span.ok', null, 'Confirmed') : 'Not confirmed'),
      h('td', null, h('details', null, h('summary', null, 'Change'), r, c.status === 'approved' ? [!c.out ? act("Can't cook this day", post(`/ops/cooks/${c.id}/cannot-cook`, () => ({ date: d, reason: val(r) }), 'Meals moved'), '.warn') : null, act('Pause cook', post(`/ops/cooks/${c.id}/review`, () => ({ approve: false, reason: val(r) }), 'Paused'), '.alt')] : act('Approve', post(`/ops/cooks/${c.id}/review`, () => ({ approve: true, reason: val(r) }), 'Approved'))))); })))),
    h('h2', null, 'Routes'), h('section', null, o.routes.map(r => h('p', null, `${r.rider}: ${r.done} of ${r.stops} stops`, h('span.soft', null, r.last_seen_at ? `, last heard from at ${hm(r.last_seen_at)}` : ', not opened yet'))), newRoute(o, post)),
    h('h2', null, 'Set up'), setup(post, conf));
  clearInterval(busy); busy = setInterval(() => { if (!['INPUT', 'SELECT'].includes(document.activeElement?.tagName) && !document.querySelector('#main details[open]') && ![...document.querySelectorAll('#main input[placeholder=Reason]')].some(i => i.value)) draw().catch(() => {}); }, 20000);
}

function newRoute(o, post) {
  if (!o.waiting_for_rider.length) return h('p.soft', null, 'No meals are waiting for a rider.');
  if (!o.riders.length) return h('p', null, 'Add a rider below first.');
  const who = h('select', { 'aria-label': 'Rider' }, o.riders.map(r => h('option', { value: r.id }, r.name))), ks = o.waiting_for_rider.map(k => [k, h('input', { type: 'checkbox' })]);
  return h('div', null, h('p', null, 'Choose kitchens for one rider:'), ks.map(([k, i]) => h('label.tick', null, i, `${k.kitchen} (${k.meals})`)), h('div.row', null, who, act('Create route', post('/ops/routes', () => ({ rider_id: +who.value, date: o.date, cook_ids: ks.filter(([, i]) => i.checked).map(([k]) => k.cook_id) }), 'Route created'))));
}

function setup(post, conf) {
  const [a, n] = field('Name'), [b, p] = field('Mobile number', { type: 'tel' }), role = h('select', { 'aria-label': 'Role' }, ['rider', 'ops', 'finance'].map(r => h('option', { value: r }, r)));
  const [c, hd] = field('Holiday', { type: 'date', value: addDays(ist(), 7) }), [e, hn] = field('Name of the holiday'), [f, hid] = field('Household number', { type: 'number' }), [g, amt] = field('Amount (Rs)', { type: 'number' }), [i, why] = field('Reason');
  const key = h('select', { 'aria-label': 'Setting' }, Object.keys(conf).map(k => h('option', { value: k }, k.replaceAll('_', ' ')))), v = h('input', { 'aria-label': 'Value' }), r = h('input', { placeholder: 'Reason', 'aria-label': 'Reason' }), fill = () => v.value = JSON.stringify(conf[key.value]); key.onchange = fill; fill();
  return [h('details.card', null, h('summary', null, 'Add staff'), a, b, role, act('Add', post('/ops/staff', () => ({ name: val(n), phone: val(p), role: role.value }), 'Added'))),
    h('details.card', null, h('summary', null, 'Add a holiday'), c, e, act('Add', post('/ops/holidays', () => ({ date: hd.value, name: val(hn) }), 'Holiday added. Meals that day are credited.'))),
    h('details.card', null, h('summary', null, 'Give credit'), f, g, i, act('Give credit', post('/ops/credits', () => ({ household_id: +hid.value, amount_paise: Math.round(amt.value * 100), reason: val(why) }), 'Credit given'))),
    h('details.card', null, h('summary', null, 'Settings'), h('p.soft', null, 'Money is in paise. Percentages are in hundredths: 1500 means 15%.'), key, v, r, act('Save', async () => { let x; try { x = JSON.parse(v.value); } catch { throw new Error('Check the value. Times need quotes, such as "20:00".'); } await api('PUT', `/ops/settings/${key.value}`, { value: x, reason: val(r) }); toast('Saved'); await draw(); }))];
}
