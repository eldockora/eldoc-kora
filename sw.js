/* Mahmoud Sayed Kora — service worker
   القصد: التطبيق يفتح ولو النت وقع، والأخبار/النتايج تفضل جديدة لما النت موجود.
   - الصفحة نفسها: network-first (عشان كل زيارة تجيب آخر تحديث من GitHub Pages)
   - الملفات الثابتة (CSS/JS/أيقونات/manifest): cache-first + تحديث في الخلفية
*/
const VERSION = "mskora-v4";
const SHELL = "mskora-shell-" + VERSION;
const RUNTIME = "mskora-runtime-" + VERSION;

const SHELL_FILES = [
  "./",
  "./index.html",
  "./predict.html",
  "./privacy.html",
  "./assets/style.css",
  "./assets/app.js",
  "./assets/predict.js",
  "./assets/config.js",
  "./manifest.json",
  "./assets/icons/icon-192.png",
  "./assets/icons/icon-512.png",
  "./assets/icons/apple-touch-icon.png",
  "./feed.xml",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL).then((cache) =>
      // لو ملف واحد فشل منقفشش التنصيب كله
      Promise.all(SHELL_FILES.map((f) => cache.add(f).catch(() => null)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== SHELL && k !== RUNTIME)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const fresh = await fetch(request);
    if (fresh && fresh.ok) cache.put(request, fresh.clone());
    return fresh;
  } catch (err) {
    const hit = await cache.match(request);
    if (hit) return hit;
    if (request.mode === "navigate") {
      const shell = await caches.open(SHELL);
      const page = (await shell.match("./index.html")) || (await shell.match("./"));
      if (page) return page;
    }
    throw err;
  }
}

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(request);
  const fetching = fetch(request)
    .then((res) => {
      if (res && res.ok) cache.put(request, res.clone());
      return res;
    })
    .catch(() => null);
  return hit || (await fetching) || Response.error();
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // سيب أي حاجة برّه الموقع للشبكة

  // الصفحة والستايل والسكربتات: network-first — عشان أي تعديل في التصميم يوصل فورًا
  // ومحدش يعلق على نسخة قديمة متخزنة.
  if (
    req.mode === "navigate" ||
    url.pathname.endsWith("/feed.xml") ||
    url.pathname.endsWith(".css") ||
    url.pathname.endsWith(".js")
  ) {
    event.respondWith(networkFirst(req, RUNTIME));
    return;
  }
  event.respondWith(staleWhileRevalidate(req, SHELL));
});
