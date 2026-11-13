"""PWA: manifest, service worker a offline stránka.

Service worker musí byť na adrese /sw.js (nie /static/), aby mohol riadiť celú aplikáciu.
"""

import hashlib
import json

from django.contrib.staticfiles import finders
from django.http import HttpResponse
from django.shortcuts import render
from django.template.loader import get_template
from django.templatetags.static import static
from django.views.decorators.cache import cache_control


@cache_control(max_age=86400)
def manifest(request):
    data = {
        "name": "SIPOP Priepustky",
        "short_name": "Priepustky",
        "description": "Priepustky a prítomnosť na internáte SIPOP.",
        "lang": "sk",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#f4f5f9",
        "theme_color": "#24315f",
        "icons": [
            {"src": static("icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": static("icons/maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return HttpResponse(
        json.dumps(data, ensure_ascii=False), content_type="application/manifest+json"
    )


# Súbory, ktoré service worker ukladá do cache (cesty v rámci static/)
CACHED_ASSETS = ["css/app.css", "js/htmx.min.js", "js/app.js", "icons/icon-192.png"]


def _cache_version():
    """Krátky hash obsahu cachovaných súborov.

    Pri každej zmene CSS/JS/offline stránky sa zmení sw.js, prehliadač nainštaluje
    nový service worker a ten zmaže starú cache – používateľ nikdy nevidí starý dizajn.
    """
    digest = hashlib.sha256()
    for path in CACHED_ASSETS:
        found = finders.find(path)
        if found:
            with open(found, "rb") as f:
                digest.update(f.read())
    for name in ("pwa/offline.html", "layouts/plain.html"):
        digest.update(get_template(name).template.source.encode())
    return digest.hexdigest()[:12]


@cache_control(no_cache=True)
def service_worker(request):
    context = {"cache_version": _cache_version(), "assets": CACHED_ASSETS}
    return render(request, "pwa/sw.js", context, content_type="application/javascript")


def offline(request):
    return render(request, "pwa/offline.html")
