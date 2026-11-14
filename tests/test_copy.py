"""Rozhranie bez typických „AI“ prvkov: reklamné texty, krúžky s iniciálami pri žiakoch."""

import pytest
from django.urls import reverse

from accounts.models import User
from tests.factories import make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


def test_login_has_no_marketing_copy(client):
    html = client.get(reverse("login")).content.decode()

    assert "bez papiera" not in html
    assert "ťuknutím" not in html
    assert "Školský internát Poprad" in html


def test_gate_rows_have_no_avatar(client):
    make_student()
    client.force_login(make_user(User.Role.GATEKEEPER))

    html = client.get(reverse("gate:board")).content.decode()

    assert 'class="avatar' not in html


def test_educator_overview_keeps_only_own_avatar(client):
    educator = make_educator()
    make_student(group=make_group(educator=educator))
    client.force_login(educator)

    html = client.get(reverse("educator:overview")).content.decode()

    assert html.count('class="avatar') == 1  # len vychovávateľ v bočnom menu
