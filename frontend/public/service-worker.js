/* DocSoins, service worker : l'application s'ouvre sans réseau (interface, logo, styles, pages déjà chargées). */
const VERSION = "docsoins-v4";
const STATIC_CACHE = `${VERSION}-static`;
const PAGES_CACHE = `${VERSION}-pages`;
const PRECACHE = [
  "/",
  "/index.html",
  "/manifest.json",
  "/favicon.svg",
  "/favicon.ico",
  "/favicon.png",
  "/apple-touch-icon.png",
  "/icon-192.png",
  "/icon-512.png",
  "/icon-maskable-512.png",
];
const STATIC_DEST = ["script", "style", "image", "font", "manifest"];
const HASHED = /\.[0-9a-f]{8,}\.(chunk\.)?(js|css)$/;

// Build de production : toutes les pages (fichiers JS/CSS découpés) sont mises en cache dès l'installation.
const buildFiles = async () => {
  try {
    const r = await fetch("/asset-manifest.json", { cache: "no-store" });
    if (!r.ok) return [];
    const m = await r.json();
    return Object.values(m.files || {}).filter((f) => /\.(js|css)$/.test(f));
  } catch { return []; }
};

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const c = await caches.open(STATIC_CACHE);
    // Fichier par fichier : un fichier manquant ne doit jamais bloquer la mise à jour du service worker.
    await Promise.all([...PRECACHE, ...(await buildFiles())].map((f) => c.add(f).catch(() => null)));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

const putInCache = async (cacheName, request, response) => {
  const type = (response && response.headers.get("content-type")) || "";
  // Jamais de page HTML enregistrée à la place d'une image (fichier absent → index.html).
  const wrongType = request.destination === "image" && !type.startsWith("image/");
  if (response && response.ok && !wrongType && (response.type === "basic" || response.type === "cors")) {
    const cache = await caches.open(cacheName);
    await cache.put(request, response.clone());
  }
  return response;
};

// Fichiers versionnés (nom avec empreinte), polices, images : cache d'abord.
const cacheFirst = async (request) => {
  const cached = await caches.match(request);
  if (cached && !(request.destination === "image" && !(cached.headers.get("content-type") || "").startsWith("image/"))) return cached;
  const response = await fetch(request);
  return putInCache(STATIC_CACHE, request, response);
};

// Fichiers non versionnés : réseau d'abord, copie en cache en cas de coupure.
const networkFirst = async (request) => {
  try {
    return await putInCache(STATIC_CACHE, request, await fetch(request));
  } catch (e) {
    return (await caches.match(request)) || Response.error();
  }
};

const pageWithOfflineShell = async (request) => {
  try {
    const response = await fetch(request);
    return putInCache(PAGES_CACHE, "/index.html", response);
  } catch (e) {
    return (await caches.match("/index.html", { ignoreSearch: true })) || (await caches.match("/")) || Response.error();
  }
};

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/sockjs-node") || url.pathname.startsWith("/ws")
    || url.pathname.includes("hot-update")) return;

  if (request.mode === "navigate") {
    event.respondWith(pageWithOfflineShell(request));
    return;
  }
  const sameOrigin = url.origin === self.location.origin;
  const isFont = url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com";
  if (isFont || (sameOrigin && (HASHED.test(url.pathname) || ["image", "font"].includes(request.destination)))) {
    event.respondWith(cacheFirst(request));
  } else if (sameOrigin && (STATIC_DEST.includes(request.destination) || url.pathname.startsWith("/static/"))) {
    event.respondWith(networkFirst(request));
  }
});
