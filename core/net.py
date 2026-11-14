"""Skutocna IP navstevnika.

Za nginx a tunelom je REMOTE_ADDR vzdy 127.0.0.1. CF-Connecting-IP sa veri len pri
BEHIND_PROXY, inak by sa dala podvrhnut.
"""

from django.conf import settings


def client_ip(request) -> str:
    if getattr(settings, "BEHIND_PROXY", False):
        forwarded = request.META.get("HTTP_CF_CONNECTING_IP", "").strip()
        if forwarded:
            return forwarded
    return request.META.get("REMOTE_ADDR", "")
