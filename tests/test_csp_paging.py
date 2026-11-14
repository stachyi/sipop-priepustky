"""Content-Security-Policy bez inline skriptov a stránkovanie dlhých zoznamov."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from notifications.models import Notification
from passes.models import Pass
from tests.factories import at, make_student, make_user

pytestmark = pytest.mark.django_db

TEMPLATES = Path(settings.BASE_DIR) / "templates"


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
        # CSP by inline skripty a onchange="…" zablokovala – patria do static/js/app.js
        html = path.read_text(encoding="utf-8")

        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)
        assert not re.search(r"\son[a-z]+=", html)


def _notify(user, count):
    Notification.objects.bulk_create(
        Notification(user=user, title=f"Upozornenie {i}") for i in range(count)
    )


class TestNotificationPaging:
    def test_first_page_links_to_older(self, client):
        user = make_user()
        _notify(user, 35)
        client.force_login(user)

        html = client.get(reverse("notifications")).content.decode()

        assert html.count('class="card event"') == 30
        assert "?strana=2" in html

    def test_second_page_shows_the_rest(self, client):
        user = make_user()
        _notify(user, 35)
        client.force_login(user)

        html = client.get(reverse("notifications"), {"strana": 2}).content.decode()

        assert html.count('class="card event"') == 5
        assert "?strana=1" in html

    def test_short_list_has_no_pager(self, client):
        user = make_user()
        _notify(user, 3)
        client.force_login(user)

        html = client.get(reverse("notifications")).content.decode()

        assert 'class="pager"' not in html

    def test_nonsense_page_falls_back_to_last(self, client):
        user = make_user()
        _notify(user, 3)
        client.force_login(user)

        response = client.get(reverse("notifications"), {"strana": "999"})

        assert response.status_code == 200


def test_student_passes_are_paged(client):
    student = make_student()
    Pass.objects.bulk_create(
        Pass(
            student=student,
            valid_from=at(16, days=-i),
            valid_to=at(16, days=-i) + timedelta(hours=1),
            destination=f"Miesto {i}",
        )
        for i in range(35)
    )
    client.force_login(student.user)

    first = client.get(reverse("student:passes")).content.decode()
    second = client.get(reverse("student:passes"), {"strana": 2}).content.decode()

    assert "Miesto 0<" in first and "Miesto 34<" not in first
    assert "Miesto 34<" in second
