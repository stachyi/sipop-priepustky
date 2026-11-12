{% load static %}// SIPOP Priepustky – service worker
// Statika: najprv z cache. Stránky: najprv zo siete, bez siete offline stránka.
// Osobné údaje (stránky aplikácie) sa do cache neukladajú.
const CACHE = "sipop-v1";
const OFFLINE_URL = "/offline/";
const ASSETS = [
  OFFLINE_URL,
  "{% static 'css/app.css' %}",
  "{% static 'js/htmx.min.js' %}",
  "{% static 'js/app.js' %}",
  "{% static 'icons/icon-192.png' %}",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }

  const url = new URL(request.url);
  if (url.origin === location.origin && url.pathname.startsWith("{% get_static_prefix %}")) {
    event.respondWith(
      caches.match(request).then(
        (cached) =>
          cached ||
          fetch(request).then((response) => {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(request, copy));
            return response;
          })
      )
    );
  }
});

// Web Push: zobrazenie upozornenia a otvorenie odkazu po kliknutí
self.addEventListener("push", (event) => {
  let data = { title: "SIPOP Priepustky", body: "", url: "/" };
  try {
    data = Object.assign(data, event.data.json());
  } catch (e) {
    /* prázdna alebo neplatná správa – zobrazí sa všeobecný text */
  }
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "{% static 'icons/icon-192.png' %}",
      badge: "{% static 'icons/favicon.png' %}",
      data: { url: data.url || "/" },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow(event.notification.data.url));
});
