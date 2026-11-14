"""HTMX a vypršané prihlásenie.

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
