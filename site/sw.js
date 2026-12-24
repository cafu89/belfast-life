// Offline support: the app shell is cached; event data is fetched fresh, falling back to the last copy.
const CACHE = 'bl-v3';
const SHELL = ['./', 'index.html', 'styles.css', 'firebase-config.js', 'js/app.js', 'js/util.js', 'js/store.js', 'js/fit.js', 'js/weekend.js', 'js/picks.js',
  'js/detail.js', 'js/map.js', 'js/onsale.js', 'js/together.js', 'js/news.js', 'js/settings.js', 'js/icons.js', 'manifest.webmanifest', 'icons/icon-192.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  // Network first for everything on our site (so updates show at once), cache as a fallback offline.
  e.respondWith(fetch(e.request).then((r) => {
    if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(url.pathname.includes('/data/') ? url.pathname : e.request, copy)); }
    return r;
  }).catch(() => caches.match(url.pathname.includes('/data/') ? url.pathname : e.request)));
});
