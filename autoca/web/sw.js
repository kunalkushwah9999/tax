/** Minimal static-shell Service Worker for ReduceTaxPe PWA (zero API/PII caching). */
const CACHE_NAME = "reducetaxpe-shell-v9";
const SHELL_URLS = [
  "/",
  "/styles/app.css",
  "/src/app.js",
  "/src/format.js",
  "/src/i18n.js",
  "/src/render.js",
  "/src/render_v3.js",
  "/src/render_v8.js",
  "/icon.svg",
  "/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_URLS)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  // NEVER cache API responses, health/ready/metrics probes, or authenticated data.
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname === "/health" ||
    url.pathname === "/ready" ||
    url.pathname === "/metrics"
  ) {
    return;
  }
  event.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp && resp.ok && resp.type === "basic") {
          const copy = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
        }
        return resp;
      })
      .catch(() => caches.match(req)),
  );
});
