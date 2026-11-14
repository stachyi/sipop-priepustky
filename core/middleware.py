"""HTMX a vypršané prihlásenie, hlavička Content-Security-Policy.

Keď HTMX požiadavku (napr. „Odišiel“ na vrátnici) presmeruje Django na prihlásenie, HTMX by
presmerovanie poslušne nasledoval a prihlasovaciu stránku vložil do riadku tabuľky. Namiesto
toho vrátime hlavičku HX-Redirect – HTMX potom presmeruje celú stránku.
"""

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import resolve_url


class HtmxLoginRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.headers.get("HX-Request") and response.status_code in (301, 302):
            location = response.get("Location", "")
            if location.startswith(resolve_url(settings.LOGIN_URL)):
                return HttpResponse(status=204, headers={"HX-Redirect": location})
        return response


# Prehliadač spustí len naše vlastné skripty zo /static/. Keby sa do stránky niekde dostal
# podstrčený <script> (napr. cez meno žiaka), nevykoná sa. Písmo ide z Google Fonts.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data:",
        "connect-src 'self'",
        "worker-src 'self'",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
