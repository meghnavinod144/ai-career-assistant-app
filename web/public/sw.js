// Lets the app install on a phone and open without internet. Personal data is never cached.
const CACHE = "career-v2";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return res;
  }).catch(() => caches.match(e.request).then((hit) => hit || caches.match("/"))));
});

self.addEventListener("push", (e) => {
  let note = {};
  try { note = e.data.json(); } catch { /* show the plain message below */ }
  e.waitUntil(self.registration.showNotification(note.title || "Your day is ready", {
    body: note.body || "Tap to see your day.", icon: "/icon-192.png", tag: "briefing" }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((all) =>
    (all[0] ? all[0].navigate("/").then((w) => w?.focus()).catch(() => self.clients.openWindow("/")) : self.clients.openWindow("/"))));
});
