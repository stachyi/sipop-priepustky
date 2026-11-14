import re
from pathlib import Path

import pytest
from django.conf import settings
from django.core.cache import cache
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import User
from core.net import client_ip
from core.throttle import MAX_FAILURES
from notifications.models import Notification
from notifications.services import notify
from tests.factories import make_educator, make_student, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


class TestLoginThrottle:
    def test_login_locked_after_too_many_failures(self, client):
        user = make_student().user
        for _ in range(MAX_FAILURES):
            client.post(reverse("login"), {"username": user.username, "password": "zle"})

        response = client.post(
            reverse("login"), {"username": user.username, "password": "heslo-123"}
        )

        assert response.status_code == 200  # ani spravne heslo teraz nepusti
        assert "Príliš veľa" in response.content.decode()
        assert "_auth_user_id" not in client.session

    def test_successful_login_still_works_normally(self, client):
        user = make_student().user
        client.post(reverse("login"), {"username": user.username, "password": "zle"})
        response = client.post(
            reverse("login"), {"username": user.username, "password": "heslo-123"}
        )
        assert response.status_code == 302


class TestPinThrottle:
    def test_pin_locked_after_too_many_failures(self, client):
        client.force_login(make_user(User.Role.STAFFROOM))
        educator = make_educator()
        educator.set_staffroom_pin("4321")
        educator.save()
        url = reverse("staffroom:select")
        for _ in range(MAX_FAILURES):
            client.post(url, {"educator": educator.pk, "pin": "0000"})

        response = client.post(url, {"educator": educator.pk, "pin": "4321"})

        assert response.status_code == 200
        assert "Príliš veľa" in response.content.decode()


def test_newline_in_title_does_not_break_email(mailoutbox):
    user = make_student().user
    notify(user, "Výlet\nBcc: utok@example.com", "telo")
    assert Notification.objects.count() == 1
    assert "\n" not in mailoutbox[0].subject


TEMPLATES = Path(settings.BASE_DIR) / "templates"


def test_login_lockout_is_per_client_address(client):
    cache.clear()
    user = make_user(User.Role.GATEKEEPER)
    for _ in range(5):
        client.post(reverse("login"), {"username": user.username, "password": "zle"},
                    REMOTE_ADDR="10.0.0.66")  # fmt: skip
    response = client.post(reverse("login"), {"username": user.username, "password": "heslo-123"},
                           REMOTE_ADDR="10.0.0.1")  # fmt: skip
    assert response.status_code == 302
    cache.clear()


def test_production_cache_is_shared_between_processes():
    # gunicorn bezi vo viacerych procesoch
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
    # 5 zlych hesiel z jednej IP nesmie zamknut spolocny ucet pre vsetkych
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


class TestCsp:
    def test_header_allows_only_own_scripts(self, client):
        csp = client.get(reverse("login"))["Content-Security-Policy"]

        assert "script-src 'self'" in csp
        assert "unsafe-inline" not in csp
        assert "frame-ancestors 'none'" in csp

    def test_header_is_also_on_error_pages(self, client):
        response = client.get("/neexistuje/")

        assert response.status_code == 404
        assert "Content-Security-Policy" in response

    @pytest.mark.parametrize("path", sorted(TEMPLATES.rglob("*.html")), ids=lambda p: p.name)
    def test_templates_have_no_inline_javascript(self, path):
        # inline skripty patria do static/js/app.js, CSP by ich zablokovala
        html = path.read_text(encoding="utf-8")

        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)
        assert not re.search(r"\son[a-z]+=", html)
