"""PWA: manifest, service worker a offline stránka.

Service worker musí byť na adrese /sw.js (nie /static/), aby mohol riadiť celú aplikáciu.
"""

import json

from django.http import HttpResponse
from django.shortcuts import render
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
        "background_color": "#f6f7f9",
        "theme_color": "#1f4e8c",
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


@cache_control(no_cache=True)
def service_worker(request):
    return render(request, "pwa/sw.js", content_type="application/javascript")


def offline(request):
    return render(request, "pwa/offline.html")
