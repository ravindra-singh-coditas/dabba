import { h, show, api, act, sure, field, val, toast, T, rs, day, ist, addDays, ApiError } from './lib.js';

let picked;
export default async function draw() {
  let me;
  try { me = await api('GET', '/cooks/me'); } catch (e) { if (e instanceof ApiError && e.body.error === 'KITCHEN_NEEDED') return register(); throw e; }
  const today = ist(), days = [0, 1, 2, 3, 4, 5, 6, 7].map(n => addDays(today, n)).filter(d => ![0, 6].includes(new Date(d).getUTCDay()));
  picked = days.includes(picked) ? picked : days[0];
  const n = await api('GET', `/cooks/me/days/${picked}`), go = p => async () => { await api('POST', `/cooks/me/days/${picked}/${p}`); await draw(); };
  const sel = h('select', { 'aria-label': 'Day', onchange: e => { picked = e.target.value; draw(); } }, days.map(d => h('option', { value: d, selected: d === picked }, d === today ? T('Today') : day(d))));
  show(me.status !== 'approved' ? h('p.wait', null, me.status === 'pending' ? 'Dabba is reviewing your kitchen. Customers cannot see you yet. You can add your menu now.' : 'Your kitchen is paused. Please call Dabba.') : null,
    h('section', null, sel, h('p.num', { id: 'count' }, n.meals, ' ', h('small', null, T('meals'))), h('p.soft', null, n.final ? T('Final number') : T('This may still change until 20:05 the evening before.')),
      h('ul', null, Object.entries(n.by_dish).map(([d, c]) => h('li', null, `${c} × ${d}`))),
      n.special.length ? [h('h2', null, T('Special diets')), h('ul', null, n.special.map(s => h('li', null, `${s.name}: ${[s.jain && T('Jain'), ...s.allergies.map(a => `${T('no')} ${a.replace('_', ' ')}`)].filter(Boolean).join(', ')} (${s.dish || '?'})`)))] : null),
    n.out ? h('p.bad', null, T('You are not cooking this day')) : h('section', null,
      n.confirmed ? h('p.ok', null, T('Cooking confirmed')) : act(T("Yes, I'm cooking"), go('confirm'), '.big'),
      picked === today && n.meals && !n.ready ? act(T('Food is ready'), go('ready'), '.big') : null,
      sure(T(picked === today ? "Can't cook today" : "Can't cook that day"), T('Your meals will go to other cooks.'), async () => { const r = await api('POST', `/cooks/me/days/${picked}/cannot-cook`); toast(`${r.moved} moved, ${r.unplaced} with Dabba's team`); await draw(); })),
    dayLimit(n), await menu(me), settings(me), money(me));
}

function dayLimit(n) {
  const [a, lim] = field(T('Daily limit'), { type: 'number', min: 0, value: n.limit }), [b, st] = field(T('Standby meals'), { type: 'number', min: 0, value: n.standby });
  return n.out ? null : h('details.card', null, h('summary', null, `${T('Daily limit')}, ${day(picked)}: ${n.limit}`), a, b, act(T('Save'), async () => { const r = await api('PUT', `/cooks/me/days/${picked}`, { limit: +lim.value, standby: n.meals > +lim.value ? 0 : +st.value }); toast(r.moved ? `${r.moved} meals moved to other cooks` : T('Saved')); await draw(); }));
}

async function menu(me) {
  const t = ist(), mon = addDays(t, -((new Date(t).getUTCDay() + 6) % 7)), out = [];
  for (const w of [mon, addDays(mon, 7)]) {
    const have = (await api('GET', `/cooks/me/menus/${w}`)).dishes, list = h('div');
    const add = (d = {}) => {
      const date = h('select', { 'aria-label': 'Day' }, [0, 1, 2, 3, 4].map(i => addDays(w, i)).map(x => h('option', { value: x, selected: x === d.date }, day(x)))), name = h('input', { 'aria-label': 'Dish', placeholder: 'Dish name', value: d.name || '' });
      const jain = h('input', { type: 'checkbox', checked: d.jain }), none = h('input', { type: 'checkbox', checked: d.allergens && !d.allergens.length });
      const al = me.allergens.map(a => [a, h('input', { type: 'checkbox', checked: d.allergens?.includes(a), onchange: e => { if (e.target.checked) none.checked = false; } })]);
      none.addEventListener('change', () => none.checked && al.forEach(([, i]) => i.checked = false));
      const row = h('div.card.dish', null, h('div.row', null, date, h('span.grow', null, name), act('Remove', () => row.remove(), '.alt')), h('div', null, h('label.tick', null, jain, T('Jain')), h('label.tick', null, none, 'No allergens'), al.map(([a, i]) => h('label.tick', null, i, a.replace('_', ' ')))));
      row.read = () => ({ date: date.value, name: val(name), jain: jain.checked, allergens: none.checked ? [] : al.some(([, i]) => i.checked) ? al.filter(([, i]) => i.checked).map(([a]) => a) : null });
      list.append(row);
    };
    have.forEach(add); if (!have.length) add();
    out.push(h('details.card', null, h('summary', null, `${T('Menu')}, ${day(w)}: ${have.length || 'empty'}`), list, h('div.row', null, act('Add dish', () => add({ date: addDays(w, Math.min(4, list.children.length)) }), '.alt'),
      act(T('Save'), async () => { const r = await api('PUT', `/cooks/me/menus/${w}`, { dishes: [...list.children].map(c => c.read()).filter(d => d.name) }); toast(r.moved + r.unplaced ? `${T('Saved')}. ${r.moved + r.unplaced} meals needed another cook.` : T('Saved')); }))));
  }
  return out;
}

function settings(me) {
  const [a, price] = field(T('Price per meal (Rs)'), { type: 'number', min: 1, step: '0.01', value: me.price_paise ? me.price_paise / 100 : '' }), [b, lim] = field(T('Daily limit'), { type: 'number', min: 0, value: me.default_limit }), [c, st] = field(T('Standby meals'), { type: 'number', min: 0, value: me.default_standby });
  return h('details.card', null, h('summary', null, T('Price per meal (Rs)') + ', ' + T('Daily limit')), a, h('p.soft', null, 'A new price starts with new customers now, and with current customers when they renew.'), b, c, h('p.soft', null, 'Standby is how many extra meals you agree to cook if another cook drops out. It is part of your limit.'),
    act(T('Save'), async () => { const p = Math.round(price.value * 100); if (p !== me.price_paise) await api('PUT', '/cooks/me/price', { price_paise: p }); await api('PUT', '/cooks/me/limits', { limit: +lim.value, standby: +st.value }); toast(T('Saved')); await draw(); }));
}

function money(me) {
  return h('section', null, h('h3', null, T('Money')), h('p', null, `${T('Owed to you')}: `, h('b', null, rs(me.owed_paise))), h('ul', null, me.payouts.map(p => h('li', null, `${day(p.week_end)}: ${rs(p.amount_paise)}`))),
    me.charges.length ? [h('h2', null, T('Charges')), me.charges.map(c => { const why = h('input', { 'aria-label': T('What happened?'), placeholder: T('What happened?') }); return h('div', null, h('p', null, `${day(c.date)}: ${rs(c.cook_share_paise)}. ${c.explanation}`), c.dispute ? h('p.soft', null, `Dispute: ${c.dispute}`) : h('div.row', null, h('span.grow', null, why), act(T('Dispute'), async () => { await api('POST', `/incidents/${c.id}/dispute`, { reason: val(why) }); await draw(); }, '.alt'))); })] : null);
}

function register() {
  const [a, k] = field('Kitchen name'), [b, l] = field('Food licence number (FSSAI)'), [c, x] = field('Licence valid until', { type: 'date' }), [d, la] = field('Latitude', { inputmode: 'decimal' }), [e, lo] = field('Longitude', { inputmode: 'decimal' });
  show(h('h1', null, 'Tell us about your kitchen'), h('section', null, a, b, c, act('Use my location', () => locate(la, lo), '.alt'), d, e, act('Send for approval', async () => { await api('PUT', '/cooks/me', { kitchen: val(k), licence_no: val(l), licence_expiry: x.value, lat: val(la), lon: val(lo) }); await draw(); })));
}
export const locate = (la, lo) => new Promise((ok, no) => navigator.geolocation.getCurrentPosition(p => { la.value = p.coords.latitude.toFixed(5); lo.value = p.coords.longitude.toFixed(5); ok(); }, () => no(new Error('Could not find your location. Type it instead.'))));
