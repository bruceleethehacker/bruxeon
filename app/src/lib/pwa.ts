// Register one service worker for installed web builds. Native apps are bundled and need none.
const SW = "/sw.js";
const ROUTES = ["/", "/decrypt", "/text", "/keys", "/about"];

export async function registerOfflineSupport() {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) return;
  if (!import.meta.env.PROD || window.location.protocol !== "https:") return;
  if (["localhost", "127.0.0.1"].includes(window.location.hostname)) return;
  try { if (window.self !== window.top) return; } catch { return; }
  if (new URLSearchParams(window.location.search).get("sw") === "off") return;
  try {
    const reg = await navigator.serviceWorker.register(SW, { scope: "/" });
    await navigator.serviceWorker.ready;
    const cache = await caches.open(`workbox-runtime-${reg.scope}`);
    for (const path of ROUTES) {
      if (!(await cache.match(path))) {
        try { await cache.add(path); } catch { /* offline already */ }
      }
    }
  } catch { /* offline support is best-effort */ }
}
