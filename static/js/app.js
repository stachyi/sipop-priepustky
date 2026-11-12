// SIPOP Priepustky – PWA a Web Push. Bez knižníc, aby sa to dalo vysvetliť riadok po riadku.
(function () {
  "use strict";

  if (!("serviceWorker" in navigator)) return;

  // 1) Service worker – cache statiky, offline stránka, príjem push správ
  navigator.serviceWorker.register("/sw.js").catch(function (err) {
    console.warn("Service worker sa nepodarilo zaregistrovať", err);
  });

  // 2) Web Push – tlačidlo na stránke Upozornenia
  var meta = document.querySelector('meta[name="vapid-key"]');
  var panel = document.getElementById("push-panel");
  var button = document.getElementById("push-enable");
  var status = document.getElementById("push-status");
  if (!meta || !panel || !button || !("PushManager" in window)) return;

  panel.hidden = false;

  // VAPID kľúč je v base64url, prehliadač chce bajty
  function keyToBytes(base64) {
    var padded = (base64 + "===".slice((base64.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/");
    var raw = atob(padded);
    return Uint8Array.from(raw, function (c) { return c.charCodeAt(0); });
  }

  function csrfToken() {
    var match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : "";
  }

  button.addEventListener("click", function () {
    button.disabled = true;
    status.textContent = "Zapínam…";
    Notification.requestPermission()
      .then(function (permission) {
        if (permission !== "granted") throw new Error("Upozornenia nie sú povolené v prehliadači.");
        return navigator.serviceWorker.ready;
      })
      .then(function (registration) {
        return registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: keyToBytes(meta.content),
        });
      })
      .then(function (subscription) {
        return fetch("/upozornenia/push/", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
          body: JSON.stringify(subscription.toJSON()),
        });
      })
      .then(function (response) {
        if (!response.ok) throw new Error("Server odber neuložil.");
        status.textContent = "Upozornenia sú zapnuté v tomto zariadení.";
      })
      .catch(function (err) {
        status.textContent = err.message;
        button.disabled = false;
      });
  });
})();
