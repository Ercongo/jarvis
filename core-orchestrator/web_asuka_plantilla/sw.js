// Web de Asuka: se puede instalar como app y abre sin conexión (la música necesita internet).
const CACHE = "asuka-v1";
const BASE = ["./", "index.html", "manifest.webmanifest", "icono-192.png", "icono-512.png",
              "fuentes/bebas.woff2", "fuentes/inter-400.woff2", "fuentes/inter-600.woff2", "fuentes/inter-800.woff2"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(BASE)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.endsWith(".mp3")) return;
  // lo que cambia (datos y la página) primero de internet; si no hay, de la caché
  e.respondWith(fetch(e.request).then(r => { if (r.ok && !u.pathname.endsWith(".mp3")) { const copia = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copia)); } return r; })
    .catch(() => caches.match(e.request, {ignoreSearch: true})));
});
