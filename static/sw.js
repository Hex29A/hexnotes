const CACHE = 'hexnotes-v11';
const STATIC = [
  '/', '/index.html', '/manifest.json', '/icon-192.png', '/icon-512.png',
  '/vendor/marked-15.0.12.min.js', '/vendor/purify-3.4.15.min.js',
  '/vendor/codemirror-6.36.8.0147d937.min.js',
  '/vendor/JetBrainsMono-2.304-Regular.woff2', '/vendor/JetBrainsMono-2.304-Bold.woff2',
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(STATIC)));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith('/api') || url.pathname.startsWith('/admin') || url.pathname === '/health') {
    e.respondWith(fetch(e.request));
    return;
  }
  // App shell: network-first so deploys show up without a cache-name bump,
  // falling back to cache when offline
  if (e.request.mode === 'navigate' || url.pathname === '/' || url.pathname === '/index.html') {
    e.respondWith(
      fetch(e.request).then(res => {
        // An error page must not replace the cached app shell
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(e.request, copy));
        }
        return res;
      }).catch(() =>
        caches.match(e.request).then(cached => cached || caches.match('/index.html'))
      )
    );
    return;
  }
  // Icons/manifest: cache-first
  e.respondWith(
    caches.match(e.request).then(cached => cached || fetch(e.request))
  );
});
