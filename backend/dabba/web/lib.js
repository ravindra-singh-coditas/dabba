// Small shared helpers. Text is always set as text, never as HTML.
export const $ = s => document.querySelector(s);
export function h(tag, props, ...kids) {
  const [t, ...cls] = tag.split('.'), e = document.createElement(t || 'div');
  if (cls.length) e.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'value') e.value = v; else if (k === 'checked') e.checked = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat(9).filter(k => k != null && k !== false).map(k => k instanceof Node ? k : String(k)));
  return e;
}
export const show = (...k) => $('#main').replaceChildren(...k.flat(9).filter(Boolean));
export const rs = p => 'Rs ' + (p / 100).toLocaleString('en-IN', { minimumFractionDigits: p % 100 ? 2 : 0 });
export const day = d => new Date(d + 'T12:00:00+05:30').toLocaleDateString(lang() === 'hi' ? 'hi-IN' : 'en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' });
export const hm = d => new Date(d).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
export const ist = (d = serverNow()) => new Date(d.getTime() + 330 * 6e4).toISOString().slice(0, 10);
export const addDays = (iso, n) => new Date(Date.parse(iso) + n * 864e5).toISOString().slice(0, 10);
let timer;
export function toast(msg, bad) { const t = $('#toast'); t.textContent = msg; t.className = bad ? 'on bad' : 'on'; clearTimeout(timer); timer = setTimeout(() => t.className = '', 5000); }

// The server decides the time; we remember how far this device's clock is off.
export const offset = () => +(localStorage.offset || 0);
export const serverNow = () => new Date(Date.now() + offset());
export const sawServerTime = iso => localStorage.offset = Date.parse(iso) - Date.now();

export class ApiError extends Error { constructor(status, body) { super(body.message || 'Something went wrong. Try again.'); this.status = status; this.body = body; } }
export class Offline extends Error { constructor() { super('No connection. Check your signal and try again.'); } }
export async function api(method, path, body, raw) {
  const key = method === 'GET' ? null : crypto.randomUUID();
  const opts = { method, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + (localStorage.token || ''), ...(key && { 'Idempotency-Key': key }) }, body: body ? JSON.stringify(body) : undefined };
  let r;
  for (let i = 0; ; i++) {  // the same key is reused, so a retry can never do the work twice
    try { r = await fetch(path, opts); break; } catch { if (i) throw new Offline(); await new Promise(f => setTimeout(f, 400)); }
  }
  if (raw && r.ok) return r;
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && localStorage.token) { localStorage.removeItem('token'); location.reload(); }
  if (!r.ok) throw new ApiError(r.status, data);
  return data;
}
// A button that shows it is working and reports what happened.
export function act(text, fn, cls = '') {
  const b = h('button' + cls, { type: 'button', onclick: async () => { b.disabled = true; try { await fn(); } catch (e) { toast(e.message, true); } finally { b.disabled = false; } } }, text);
  return b;
}
// Asks once more in place, instead of a pop-up.
export function sure(text, question, fn, cls = '.warn') {
  const box = h('span.row'), first = () => box.replaceChildren(h('button' + cls, { type: 'button', onclick: () => box.replaceChildren(h('span', null, question), act(text, fn, '.warn'), h('button.alt', { type: 'button', onclick: first }, T('Go back'))) }, text));
  first(); return box;
}
export const field = (label, props = {}) => { const i = h('input', props); return [h('label', null, label, i), i]; };
export const val = i => i.value.trim();

// ---- English and Hindi
export const lang = () => localStorage.lang || 'en';
const HI = {
  'Go back': 'वापस', 'Today': 'आज', 'meals': 'खाने', 'Sign out': 'साइन आउट', "Yes, I'm cooking": 'हाँ, मैं खाना बना रही/रहा हूँ', "Can't cook today": 'आज खाना नहीं बना सकते', "Can't cook that day": 'उस दिन खाना नहीं बना सकते',
  'Your meals will go to other cooks.': 'आपके खाने दूसरे रसोइयों को दिए जाएँगे।', 'Food is ready': 'खाना तैयार है', 'Cooking confirmed': 'खाना बनाने की पुष्टि हो गई', 'You are not cooking this day': 'इस दिन आप खाना नहीं बना रहे', 'Final number': 'अंतिम संख्या', 'This may still change until 20:05 the evening before.': 'पिछली शाम 20:05 तक यह बदल सकता है।',
  'Special diets': 'विशेष आहार', 'no': 'बिना', 'Jain': 'जैन', 'Daily limit': 'रोज़ की सीमा', 'Standby meals': 'अतिरिक्त खाने', 'Price per meal (Rs)': 'एक खाने की कीमत (रु)', 'Save': 'सेव करें', 'Saved': 'सेव हो गया', 'Menu': 'मेन्यू', 'Money': 'पैसे', 'Owed to you': 'आपको मिलने हैं', 'Charges': 'कटौती', 'Dispute': 'आपत्ति करें', 'What happened?': 'क्या हुआ?',
  'Arrived': 'पहुँच गए', 'Picked up': 'खाना ले लिया', 'Delivered': 'दे दिया', 'Left at reception': 'रिसेप्शन पर छोड़ा', 'Name at reception': 'रिसेप्शन पर नाम', 'Box numbers': 'डिब्बा नंबर', 'Box returned': 'डिब्बा वापस मिला', 'saved on phone': 'फ़ोन पर सेव', 'received': 'सर्वर को मिला', 'Saved on phone': 'फ़ोन पर सेव हुआ', 'Received': 'सर्वर को मिला', 'No signal. You can keep going.': 'सिग्नल नहीं है। आप काम जारी रखें।', 'Online': 'ऑनलाइन', 'Pick up': 'पिकअप', 'Drop': 'डिलीवरी', 'No route yet for today.': 'आज का रूट अभी नहीं बना।', 'boxes': 'डिब्बे', 'to collect': 'वापस लेने हैं', 'Needs attention': 'ध्यान दें', 'Refresh route': 'रूट ताज़ा करें',
};
export const T = s => lang() === 'hi' && HI[s] || s;
