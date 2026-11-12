import pytest
from django.core.cache import cache
from django.urls import reverse

from accounts.models import User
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

        assert response.status_code == 200  # ani správne heslo teraz nepustí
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
