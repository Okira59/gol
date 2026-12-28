const C = "gunluk-v3", A = ["./", "index.html", "privacy.html", "icon.svg", "manifest.webmanifest"];
self.addEventListener("install", e => { e.waitUntil(caches.open(C).then(c => c.addAll(A))); self.skipWaiting(); });
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  if (e.request.mode === "navigate" || e.request.url.includes("data/") || e.request.url.endsWith(".html") || e.request.url.endsWith(".apk")) {
    e.respondWith(fetch(e.request).then(r => {
      if (r && r.ok) { const cl = r.clone(); caches.open(C).then(c => c.put(e.request, cl)); }
      return r;
    }).catch(() => caches.match(e.request)));
    return;
  }
  e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
});
