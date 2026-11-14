// SIPOP Priepustky – formuláre, chyby siete, PWA a Web Push. Bez knižníc, aby sa to dalo
// vysvetliť riadok po riadku.

// Formuláre: potvrdenie nevratných akcií a ochrana pred dvojitým odoslaním
(function () {
  "use strict";

  document.addEventListener("submit", function (event) {
    var form = event.target;
    // <form data-confirm="Naozaj…?"> – nevratná akcia sa spýta pred odoslaním
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
      event.preventDefault();
      return;
    }
    // HTMX formuláre si tlačidlá vypínajú samy (hx-disabled-elt)
    if (form.hasAttribute("hx-post") || form.hasAttribute("hx-get")) return;
    // vypnúť až po odoslaní, inak by sa stratila hodnota stlačeného tlačidla
    setTimeout(function () {
      form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (b) { b.disabled = true; });
    }, 0);
  });

  // Návrat tlačidlom Späť ukáže stránku z pamäte prehliadača – tlačidlá musia znova fungovať
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form button[disabled]").forEach(function (b) {
      if (!b.hasAttribute("data-keep-disabled")) b.disabled = false;
    });
  });
})();

// Drobnosti, ktoré boli predtým priamo v šablónach (CSP inline skripty nepovolí)
(function () {
  "use strict";

  // <select data-autosubmit> – výber skupiny alebo dňa hneď odošle formulár
  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-autosubmit]")) event.target.form.submit();
  });

  // Zborovňa: po nečinnosti stránku obnovíme, server ju už zobrazí zamknutú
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

  // Večerná kontrola: koľko žiakov je označených, prítomní / chýba, zvýraznenie chýbajúcich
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

// HTMX: keď akcia zlyhá (výpadok siete, chyba servera), povedať to – inak by sa nestalo nič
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
