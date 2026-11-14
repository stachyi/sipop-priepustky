// formulare: potvrdenie a ochrana pred dvojitym odoslanim
(function () {
  "use strict";

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
      event.preventDefault();
      return;
    }
    // HTMX formulare maju hx-disabled-elt
    if (form.hasAttribute("hx-post") || form.hasAttribute("hx-get")) return;
    // az po odoslani, inak by sa stratila hodnota stlaceneho tlacidla
    setTimeout(function () {
      form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (b) { b.disabled = true; });
    }, 0);
  });

  // tlacidlo Spat vrati stranku z pamate prehliadaca aj s vypnutymi tlacidlami
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form button[disabled]").forEach(function (b) {
      if (!b.hasAttribute("data-keep-disabled")) b.disabled = false;
    });
  });
})();

// skripty k sablonam (CSP nepovoli inline skripty)
(function () {
  "use strict";

  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-autosubmit]")) event.target.form.submit();
  });

  // zborovna: po necinnosti obnovit, server ju zobrazi zamknutu
  var idle = document.querySelector("[data-idle-reload]");
  if (idle) {
    var limit = parseInt(idle.dataset.idleReload, 10) * 1000 + 2000, timer;
    var reset = function () {
      clearTimeout(timer);
      timer = setTimeout(function () { location.reload(); }, limit);
    };
    ["click", "keydown", "touchstart"].forEach(function (e) { document.addEventListener(e, reset); });
    reset();
  }

  // vecerna kontrola: pocitadla a zvyraznenie chybajucich
  var form = document.getElementById("check-form");
  if (form) {
    var set = function (name, value) {
      var el = document.querySelector('[data-count="' + name + '"]');
      if (el) el.textContent = value;
    };
    var update = function () {
      var present = form.querySelectorAll('input[value="present"]:checked').length;
      var absent = form.querySelectorAll('input[value="absent"]:checked').length;
      var open = parseInt(document.querySelector('[data-count="open"]').textContent, 10) || 0;
      set("present", present); set("absent", absent); set("marked", present + absent);
      document.querySelector("[data-progress]").style.width = (open ? (present + absent) / open * 100 : 100) + "%";
      form.querySelectorAll(".person").forEach(function (row) {
        row.classList.toggle("flagged", !!row.querySelector('input[value="absent"]:checked'));
      });
    };
    form.addEventListener("change", update);
    update();
  }
})();

// HTMX: pri chybe siete alebo servera by sa inak nestalo nic
(function () {
  "use strict";

  var box;
  function show(text) {
    if (!box) {
      box = document.createElement("div");
      box.className = "net-error";
      box.setAttribute("role", "alert");
      document.body.appendChild(box);
    }
    box.textContent = text;
    box.hidden = false;
    clearTimeout(box.timer);
    box.timer = setTimeout(function () { box.hidden = true; }, 6000);
  }

  document.addEventListener("htmx:sendError", function () {
    show("Zmena sa neuložila – chýba pripojenie na internet.");
  });
  document.addEventListener("htmx:responseError", function (event) {
    var code = event.detail.xhr.status;
    show(code === 403
      ? "Zmena sa neuložila – na túto akciu chýba oprávnenie."
      : "Zmena sa neuložila (chyba servera " + code + "). Pomôže obnoviť stránku.");
  });
})();

// PWA a Web Push
(function () {
  "use strict";

  if (!("serviceWorker" in navigator)) return;

  navigator.serviceWorker.register("/sw.js").catch(function (err) {
    console.warn("Service worker sa nepodarilo zaregistrovať", err);
  });

  // tlacidlo na stranke Upozornenia
  var meta = document.querySelector('meta[name="vapid-key"]');
  var panel = document.getElementById("push-panel");
  var button = document.getElementById("push-enable");
  var status = document.getElementById("push-status");
  if (!meta || !panel || !button || !("PushManager" in window)) return;

  panel.hidden = false;

  // VAPID kluc je v base64url, prehliadac chce bajty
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
