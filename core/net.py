"""Skutočná adresa návštevníka.

Za nginx a Cloudflare tunelom je REMOTE_ADDR vždy 127.0.0.1. Cloudflare posiela adresu
v hlavičke CF-Connecting-IP; veriť sa jej dá len vtedy, keď aplikácia beží za proxy
(BEHIND_PROXY) – nginx počúva len lokálne, takže inak než cez tunel sa k nej nedá dostať.
"""

from django.conf import settings


def client_ip(request) -> str:
    if getattr(settings, "BEHIND_PROXY", False):
        forwarded = request.META.get("HTTP_CF_CONNECTING_IP", "").strip()
        if forwarded:
            return forwarded
    return request.META.get("REMOTE_ADDR", "")
