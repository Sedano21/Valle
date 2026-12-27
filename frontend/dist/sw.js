// Guarda la pantalla para que abra rápido con mala señal. Los datos (/api) siempre van a la red.
const CACHE = 'valle-2'

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) =>
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  ),
)
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api')) return
  const guardar = (r) => {
    if (r.ok) {
      const copia = r.clone()
      caches.open(CACHE).then((c) => c.put(e.request.mode === 'navigate' ? '/' : e.request, copia))
    }
    return r
  }
  if (e.request.mode === 'navigate') {
    e.respondWith(fetch(e.request).then(guardar).catch(() => caches.match('/').then((r) => r || Response.error())))
  } else if (!url.pathname.startsWith('/assets/')) {
    e.respondWith(fetch(e.request).then(guardar).catch(() => caches.match(e.request).then((r) => r || Response.error())))
  } else {
    e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request).then(guardar)))
  }
})
