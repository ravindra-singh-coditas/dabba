// Keeps the app itself on the phone, so it opens with no signal. Data is handled by the app, not here.
const V = 'dabba-1', FILES = ['./', 'index.html', 'app.css', 'app.js', 'lib.js', 'rider.js', 'cook.js', 'customer.js', 'ops.js', 'finance.js', 'manifest.json', 'icon.svg'];
self.addEventListener('install', e => e.waitUntil(caches.open(V).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || !new URL(e.request.url).pathname.startsWith('/app/')) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});
