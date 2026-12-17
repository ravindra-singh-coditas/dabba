import { $, h, show, api, act, field, val, toast, T, lang, Offline, sawServerTime } from './lib.js';
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js');

const pages = { customer: 'customer.js', cook: 'cook.js', rider: 'rider.js', ops: 'ops.js', finance: 'finance.js' };

function bar() {
  const two = ['cook', 'rider'].includes(localStorage.role);
  $('#top').replaceChildren(h('b', null, 'Dabba'), localStorage.token ? h('span', null, localStorage.name) : '',
    two ? h('button', { type: 'button', onclick: () => { localStorage.lang = lang() === 'hi' ? 'en' : 'hi'; location.reload(); } }, lang() === 'hi' ? 'English' : 'हिन्दी') : '',
    localStorage.token ? h('button', { type: 'button', onclick: () => { for (const k of ['token', 'role', 'name']) localStorage.removeItem(k); location.reload(); } }, T('Sign out')) : '');
}

function signIn() {
  const [pl, phone] = field('Mobile number', { type: 'tel', autocomplete: 'tel', inputmode: 'numeric' });
  show(h('h1', null, 'Home-cooked lunch, every working day'), h('section', null, pl, act('Send code', async () => {
    const r = await api('POST', '/auth/otp', { phone: val(phone) });
    const [cl, code] = field('6-digit code', { inputmode: 'numeric', autocomplete: 'one-time-code', value: r.dev_code || '' });
    const [nl, name] = field('Your name (first time only)', { autocomplete: 'name' });
    const [rl, ref] = field('Referral code (optional)');
    const role = h('select', null, h('option', { value: 'customer' }, 'I want lunch'), h('option', { value: 'cook' }, 'I cook'));
    show(h('h1', null, 'Enter the code'), h('section', null, r.dev_code ? h('p.wait', null, 'Test mode: the code is filled in for you.') : '', cl, nl, h('label', null, 'First time here?', role), h('details', null, h('summary', null, 'I have a referral code'), rl),
      act('Sign in', async () => {
        const u = await api('POST', '/auth/verify', { phone: val(phone), code: val(code), name: val(name), role: role.value, referral: val(ref) });
        Object.assign(localStorage, { token: u.token, role: u.role, name: u.name });
        start();
      })));
    code.focus();
  })));
}

async function start() {
  bar(); document.documentElement.lang = lang();
  if (!localStorage.token) return signIn();
  if (localStorage.role !== 'rider') try { sawServerTime((await api('GET', '/me')).now); } catch (e) {
    return show(h('h1', null, e instanceof Offline ? 'You are offline' : 'Something went wrong'), h('p', null, e.message), act('Try again', start));
  }
  (await import('./' + pages[localStorage.role])).default();
}
start().catch(e => toast(e.message, true));
