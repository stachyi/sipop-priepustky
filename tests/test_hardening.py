"""Typické chyby webov: zámok prihlásenia, vypršané prihlásenie pri HTMX, favicon, potvrdenia."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import User
from core.net import client_ip
from tests.factories import make_user

pytestmark = pytest.mark.django_db


def test_production_cache_is_shared_between_processes():
    # gunicorn beží vo viacerých procesoch – zámok po zlých heslách musí byť v spoločnej cache
    from config import settings as project_settings

    backend = project_settings.CACHES["default"]["BACKEND"]
    assert backend == "django.core.cache.backends.db.DatabaseCache"


def test_wrong_password_message_is_plain_and_informal(client):
    make_user(User.Role.STUDENT, username="ziak")

    html = client.post(reverse("login"), {"username": "ziak", "password": "zle"}).content.decode()

    assert "Nesprávne meno alebo heslo." in html
    assert "Zadajte prosím" not in html


class TestClientIp:
    def test_behind_proxy_uses_cloudflare_header(self, settings):
        settings.BEHIND_PROXY = True
        request = RequestFactory().get(
            "/", REMOTE_ADDR="127.0.0.1", HTTP_CF_CONNECTING_IP="203.0.113.7"
        )

        assert client_ip(request) == "203.0.113.7"

    def test_without_proxy_ignores_forged_header(self, settings):
        settings.BEHIND_PROXY = False
        request = RequestFactory().get(
            "/", REMOTE_ADDR="10.0.0.5", HTTP_CF_CONNECTING_IP="203.0.113.7"
        )

        assert client_ip(request) == "10.0.0.5"


def test_lockout_is_per_visitor_not_per_account(client, settings):
    # päť zlých hesiel z jednej adresy nesmie zamknúť spoločný účet vrátnice pre všetkých
    settings.BEHIND_PROXY = True
    make_user(User.Role.GATEKEEPER, username="vratnik")
    for _ in range(5):
        client.post(
            reverse("login"),
            {"username": "vratnik", "password": "zle"},
            HTTP_CF_CONNECTING_IP="198.51.100.1",
        )

    response = client.post(
        reverse("login"),
        {"username": "vratnik", "password": "heslo-123"},
        HTTP_CF_CONNECTING_IP="198.51.100.2",
    )

    assert response.status_code == 302


def test_htmx_request_after_session_expiry_redirects_whole_page(client):
    response = client.post("/vratnica/ziak/1/odisiel/", HTTP_HX_REQUEST="true")

    assert response.status_code == 204
    assert response["HX-Redirect"].startswith(reverse("login"))


def test_favicon_ico_points_to_app_icon(client):
    response = client.get("/favicon.ico")

    assert response.status_code == 301
    assert response["Location"].endswith("icons/favicon.png")
