import { h, show, api, act, sure, field, val, toast, rs, day, ist, addDays } from './lib.js';
import { locate } from './cook.js';

let home;
export default async function draw() {
  home = await api('GET', '/household');
  if (!home.members.length) return show(h('h1', null, 'Who is eating?'), person());
  if (!home.addresses.some(a => a.deliverable)) return show(h('h1', null, 'Where should lunch go?'), home.addresses.length ? h('p.bad', null, 'We do not deliver to that address yet. Try another.') : null, place());
  const s = await api('GET', '/subscriptions'), me = await api('GET', '/me');
  const today = ist(), next = s.meals.filter(m => m.date >= today), past = s.meals.filter(m => m.date < today || m.status === 'delivered').reverse();
  show(me.notices.length ? h('details.card', null, h('summary', null, me.notices[0].text), h('ul', null, me.notices.slice(1, 8).map(n => h('li', null, n.text)))) : null,
    next.length ? [h('h1', null, 'Your lunches'), plan(s, next)] : h('h1', null, 'Find your cook'), next.length ? null : await find(),
    past.length ? [h('h2', null, 'Past week'), past.slice(0, 12).map(done)] : null, house(s), next.length ? h('details.card', null, h('summary', null, 'Find another cook or renew'), act('Show cooks', async () => show(h('h1', null, 'Find your cook'), await find(), act('Back', draw, '.alt')), '.alt')) : null);
}

const LABEL = { planned: 'Booked', confirmed: 'Booked', ready: 'Cooked', picked_up: 'On the way', delivered: 'Delivered', skipped: 'Skipped, not charged', unfulfilled: 'No cook found, not charged', missing: 'Did not arrive, not charged', needs_backup: 'Finding another cook' };
function plan(s, meals) {
  const days = Object.groupBy ? Object.groupBy(meals, m => m.date) : meals.reduce((o, m) => ((o[m.date] ||= []).push(m), o), {});
  const rowsFor = Object.entries(days).map(([d, ms], i) => {
    const can = ms.filter(m => m.subscription_id && ['planned', 'confirmed'].includes(m.status)), sid = can[0]?.subscription_id, change = (b, msg) => async () => { const r = await api('POST', `/subscriptions/${sid}/changes`, b); toast(msg(r)); await draw(); };
    const to = h('select', { 'aria-label': 'Address' }, home.addresses.filter(a => a.deliverable).map(a => h('option', { value: a.id }, a.label)));
    const ticks = can.map(m => [m, h('input', { type: 'checkbox', checked: true })]);
    const body = [ms.map(m => h('p', null, `${m.member}: ${m.dish || 'menu to come'}, ${m.kitchen}. `, h('span' + (['unfulfilled', 'missing'].includes(m.status) ? '.bad' : '.soft'), null, LABEL[m.status], m.left_at ? ` (${m.left_at})` : `, ${m.address}`))),
      can.length ? [h('p', null, s.free_until[d] ? ['Free changes until ', h('b', null, `20:00 on ${day(addDays(d, -1))}`)] : `Your cook has shopped. You have ${s.late_skips_left} late skips left this month, until 08:00 that day.`),
        can.length > 1 ? h('div', null, ticks.map(([m, t]) => h('label.tick', null, t, m.member))) : null,
        h('div.row', null, act('Skip', () => change({ type: 'skip', date: d, member_ids: ticks.filter(([, t]) => t.checked).map(([m]) => m.member_id) }, r => `Skipped. ${rs(r.credit_paise)} added to your credit.`)()), home.addresses.length > 1 ? [to, act('Send here', () => change({ type: 'redirect', date: d, address_id: +to.value }, r => `${day(d)} will go to ${r.address}.`)(), '.alt')] : null)] : null];
    return i ? h('details.card', { 'data-date': d }, h('summary', null, `${day(d)}: ${[...new Set(ms.map(m => LABEL[m.status]))].join(', ')}`), body) : h('div.card', { 'data-date': d }, h('h3', null, day(d)), body);
  });
  const subs = s.subscriptions.filter(x => x.status === 'active').map(x => {
    const [a, f] = field('From', { type: 'date', value: addDays(ist(), 1) }), [b, t] = field('To', { type: 'date', value: addDays(ist(), 3) });
    return h('details.card', null, h('summary', null, `${x.kitchen}, until ${day(x.end_date)}`), h('h3', null, 'Pause'), h('div.row', null, a, b, act('Pause', async () => { const r = await api('POST', `/subscriptions/${x.id}/changes`, { type: 'pause', from: f.value, to: t.value }); toast(`${r.meals} meals paused. ${rs(r.credit_paise)} added to your credit.`); await draw(); })),
      h('h3', null, 'Cancel'), sure('Cancel subscription', 'Unused money goes back to the way you paid.', async () => { const r = await api('POST', `/subscriptions/${x.id}/cancel`); toast(`Cancelled. ${rs(r.refund_paise)} is being refunded.`); await draw(); }));
  });
  return [rowsFor, subs];
}

function done(m) {
  const stars = k => h('select', { 'aria-label': k }, h('option', { value: '' }, k), [5, 4, 3, 2, 1].map(n => h('option', { value: n }, `${n} star${n > 1 ? 's' : ''}`))), f = stars('Food'), d = stars('Delivery');
  return h('div.card', null, h('p', null, h('b', null, day(m.date)), ` ${m.dish || ''}, ${m.kitchen}. ${LABEL[m.status]}.`, m.credited_paise ? ` ${rs(m.credited_paise)} credited.` : ''),
    m.status === 'delivered' ? h('div.row', null, m.rated ? h('span.ok', null, 'Rated') : [f, d, act('Rate', async () => { await api('POST', `/meals/${m.id}/rating`, { food: f.value ? +f.value : null, delivery: d.value ? +d.value : null }); await draw(); }, '.alt')],
      m.credited_paise ? null : act('Wrong meal', async () => { const r = await api('POST', `/meals/${m.id}/incidents`, { kind: 'wrong' }); toast(`Sorry. ${rs(r.credit_paise)} added to your credit.`); await draw(); }, '.alt')) : null);
}

async function find() {
  const addr = h('select', null, home.addresses.filter(a => a.deliverable).map(a => h('option', { value: a.id }, a.label))), start = h('input', { type: 'date' }), list = h('div');
  const who = home.members.map(m => [m, h('input', { type: 'checkbox', checked: true, onchange: () => load() })]), ids = () => who.filter(([, i]) => i.checked).map(([m]) => m.id);
  const load = async () => {
    try {
      const r = await api('GET', `/cooks?address_id=${addr.value}&member_ids=${ids()}${start.value ? '&start=' + start.value : ''}`); start.value = r.start;
      list.replaceChildren(...(r.cooks.length ? r.cooks.map(c => h('div.card', { 'data-cook': c.cook_id }, h('h3', null, c.kitchen), h('p', null, `${rs(c.price_paise)} a meal, ${c.km} km away. `, c.ratings ? `${c.rating} stars from ${c.ratings}. ` : '', c.new ? h('span.ok', null, 'New cook') : ''), c.next_dish ? h('p.soft', null, `Next: ${c.next_dish}`) : null, act('Choose', () => review(c, +addr.value, start.value, ids())))) : [h('p', null, 'No cook nearby has room for everyone and suits every diet from that day. Try a later start, or fewer people.')]));
    } catch (e) { list.replaceChildren(h('p.bad', null, e.message)); }
  };
  addr.onchange = start.onchange = load; await load();
  return [h('section', null, h('label', null, 'Deliver to', addr), h('label', null, 'Start on', start), who.length > 1 ? who.map(([m, i]) => h('label.tick', null, i, m.name)) : null), list];
}

async function review(c, address_id, start, member_ids) {
  const q = await api('GET', `/subscriptions/quote?cook_id=${c.cook_id}&address_id=${address_id}&start=${start}&member_ids=${member_ids}`), body = { cook_id: c.cook_id, address_id, start, member_ids, exclude_conflicts: q.conflicts.length > 0 };
  const [ml, method] = field('UPI ID for the free trial check', { placeholder: 'name@bank' });
  show(h('h1', null, q.cook), h('section', null, h('p', null, `${q.meals} meals, ${day(q.start)} to ${day(q.end)}, at ${rs(q.price_paise)} each.`), q.credit_paise ? h('p.ok', null, `Your credit covers ${rs(q.credit_paise)}.`) : null, h('p', null, 'To pay now: ', h('b', null, rs(q.to_pay_paise))),
    q.conflicts.length ? h('p.wait', null, `Left out because the dish is not safe: ${q.conflicts.map(x => `${x.name} on ${day(x.date)}`).join('; ')}.`) : null, h('p.soft', null, 'Home kitchens may contain traces of allergens. Skip for free until 20:00 the evening before.'),
    act(q.to_pay_paise ? 'Pay and subscribe' : 'Subscribe', async () => {
      const s = await api('POST', '/subscriptions', body);
      if (!s.payment) { toast('You are subscribed.'); return draw(); }
      show(h('h1', null, 'Pay'), h('section', null, h('p', null, `${rs(s.payment.amount_paise)}. We hold your place for 10 minutes.`), h('p.wait', null, 'Test mode: no real money moves. A payment provider has not been chosen yet.'),
        act('Pay (test)', async () => { await api('POST', '/dev/pay', { provider_ref: s.payment.provider_ref }); toast('You are subscribed.'); await draw(); })));
    })), h('details.card', null, h('summary', null, 'Try one lunch free first'), h('p', null, 'One meal for one person, once. You will not be charged.'), ml, act('Book free lunch', async () => { const r = await api('POST', '/trials', { member_id: member_ids[0], cook_id: c.cook_id, address_id, date: start, method: val(method) }); toast(r.message || 'Your free lunch is booked.'); await draw(); })), act('Back', draw, '.alt'));
}

function diet(d) {
  const none = h('input', { type: 'checkbox', checked: d && !d.allergies.length }), jain = h('input', { type: 'checkbox', checked: d?.jain }), al = home.allergens.map(a => [a, h('input', { type: 'checkbox', checked: d?.allergies.includes(a), onchange: e => { if (e.target.checked) none.checked = false; } })]);
  none.onchange = () => none.checked && al.forEach(([, i]) => i.checked = false);
  return [h('fieldset.card', null, h('legend', null, 'Allergies'), h('label.tick', null, none, h('b', null, 'None')), al.map(([a, i]) => h('label.tick', null, i, a.replace('_', ' ')))), h('label.tick', null, jain, 'Jain food only'),
    () => ({ jain: jain.checked, allergies: none.checked ? [] : al.some(([, i]) => i.checked) ? al.filter(([, i]) => i.checked).map(([a]) => a) : null })];
}
function person() {
  const [nl, name] = field('Name', { value: home.members.length ? '' : localStorage.name }), [a, j, read] = diet();
  return h('section', null, nl, a, j, h('p.soft', null, 'Each person has their own diet. One person pays.'), act('Add person', async () => { await api('POST', '/household/members', { name: val(name), diet: read() }); await draw(); }));
}
function place() {
  const [a, label] = field('Label', { placeholder: 'Office' }), [b, text] = field('Full address'), [c, la] = field('Latitude', { inputmode: 'decimal' }), [d, lo] = field('Longitude', { inputmode: 'decimal' });
  return h('section', null, a, b, act('Use my location', () => locate(la, lo), '.alt'), c, d, act('Save address', async () => { const r = await api('POST', '/household/addresses', { label: val(label), text: val(text), lat: val(la), lon: val(lo) }); if (!r.deliverable) toast('We do not deliver there yet.', true); await draw(); }));
}
function house(s) {
  return h('details.card', null, h('summary', null, `People, addresses and credit (${rs(home.credit_paise)})`), home.boxes.length ? h('p.wait', null, `Please return boxes: ${home.boxes.join(', ')}`) : null, home.referral_code ? h('p', null, `Your referral code: ${home.referral_code}`) : null,
    home.members.map(m => { const [a, j, read] = diet(m.diet); return h('details', null, h('summary', null, `${m.name}: ${[m.diet.jain && 'Jain', ...m.diet.allergies.map(x => 'no ' + x.replace('_', ' '))].filter(Boolean).join(', ') || 'no restrictions'}`), a, j, act('Save diet', async () => { const r = await api('PUT', `/household/members/${m.id}/diet`, { diet: read() }); toast(r.moved + r.unplaced ? `Saved. ${r.moved} meals changed cook, ${r.unplaced} cancelled and credited.` : 'Saved'); await draw(); })); }),
    h('ul', null, home.addresses.map(a => h('li', null, `${a.label}: ${a.text}${a.deliverable ? '' : ' (not served yet)'}`))), h('details', null, h('summary', null, 'Add a person'), person()), h('details', null, h('summary', null, 'Add an address'), place()));
}
