import json
from datetime import timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone
from pywebpush import WebPushException

from accounts.services import create_absence, create_coverage
from events.models import Event
from events.services import create_event
from notifications.models import Notification, PushSubscription
from notifications.services import notify
from passes.services import approve_pass, create_pass, reject_pass
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def vapid(settings):
    settings.VAPID_PUBLIC_KEY = "pub"
    settings.VAPID_PRIVATE_KEY = "priv"


def _subscribe(user, endpoint="https://push.example.com/abc"):
    return PushSubscription.objects.create(user=user, endpoint=endpoint, p256dh="k", auth="a")


class TestNotify:
    def test_creates_notification_and_email(self, mailoutbox):
        user = make_student().user
        notify(user, "Ahoj", "Text", "/ziak/")
        assert Notification.objects.get(user=user).title == "Ahoj"
        assert len(mailoutbox) == 1
        assert mailoutbox[0].to == [user.email]
        assert "SIPOP" in mailoutbox[0].subject

    def test_sends_web_push_when_configured(self, vapid):
        user = make_student().user
        _subscribe(user)
        with mock.patch("notifications.services.webpush") as webpush:
            notify(user, "Ahoj", "Text", "/ziak/")
        payload = json.loads(webpush.call_args.kwargs["data"])
        assert payload == {"title": "Ahoj", "body": "Text", "url": "/ziak/"}

    def test_no_push_without_vapid_keys(self, settings):
        settings.VAPID_PRIVATE_KEY = ""
        user = make_student().user
        _subscribe(user)
        with mock.patch("notifications.services.webpush") as webpush:
            notify(user, "Ahoj")
        webpush.assert_not_called()

    def test_expired_subscription_is_deleted(self, vapid):
        user = make_student().user
        _subscribe(user)
        gone = WebPushException("gone", response=mock.Mock(status_code=410))
        with mock.patch("notifications.services.webpush", side_effect=gone):
            notify(user, "Ahoj")
        assert not PushSubscription.objects.exists()


class TestTriggers:
    def test_new_request_notifies_educator_and_substitute(self, django_capture_on_commit_callbacks):
        educator = make_educator()
        group = make_group(educator=educator)
        substitute = make_educator()
        now = timezone.now()
        create_coverage(
            group, substitute, now - timedelta(hours=1), now + timedelta(hours=1),
            by=educator, source="manual",
        )  # fmt: skip
        student = make_student(group=group)
        Notification.objects.all().delete()

        with django_capture_on_commit_callbacks(execute=True):
            create_pass(student, valid_from=at(16), valid_to=at(17), destination="X",
                        created_by=student.user)  # fmt: skip

        notified = set(Notification.objects.values_list("user", flat=True))
        assert notified == {educator.pk, substitute.pk}

    def test_decision_notifies_student(self, django_capture_on_commit_callbacks):
        student = make_student()
        p1 = create_pass(student, valid_from=at(16), valid_to=at(17), destination="A",
                         created_by=student.user)  # fmt: skip
        p2 = create_pass(student, valid_from=at(20), valid_to=at(21), destination="B",
                         created_by=student.user)  # fmt: skip
        with django_capture_on_commit_callbacks(execute=True):
            approve_pass(p1, by=make_educator())
            reject_pass(p2, by=make_educator(), reason="Nie")
        titles = list(
            Notification.objects.filter(user=student.user).values_list("title", flat=True)
        )
        assert "Priepustka schválená" in titles
        assert "Priepustka zamietnutá" in titles

    def test_event_notifies_students_of_groups(self, django_capture_on_commit_callbacks):
        educator = make_educator()
        group = make_group(educator=educator)
        s1, s2 = make_student(group=group), make_student(group=group)
        outsider = make_student()
        with django_capture_on_commit_callbacks(execute=True):
            create_event(by=educator, kind=Event.Kind.ACTION, title="Výlet",
                         date=timezone.localdate(), time=None, place="", description="",
                         groups=[group])  # fmt: skip
        notified = set(Notification.objects.values_list("user", flat=True))
        assert notified == {s1.user_id, s2.user_id}
        assert outsider.user_id not in notified

    def test_auto_coverage_notifies_both(self, django_capture_on_commit_callbacks):
        absent = make_educator()
        make_group(educator=absent)
        substitute = make_educator()
        now = timezone.now()
        with django_capture_on_commit_callbacks(execute=True):
            create_absence(absent, now, now + timedelta(hours=5), by=absent)
        assert Notification.objects.filter(user=substitute).exists()
        assert Notification.objects.filter(user=absent).exists()


class TestViews:
    def test_subscribe_endpoint(self, client):
        user = make_student().user
        client.force_login(user)
        body = {"endpoint": "https://push.example.com/x", "keys": {"p256dh": "p", "auth": "a"}}
        response = client.post(
            reverse("push_subscribe"), json.dumps(body), content_type="application/json"
        )
        assert response.status_code == 201
        assert PushSubscription.objects.get().user == user

    def test_subscribe_rejects_invalid_endpoint(self, client):
        client.force_login(make_student().user)
        response = client.post(
            reverse("push_subscribe"),
            json.dumps({"endpoint": "javascript:alert(1)", "keys": {}}),
            content_type="application/json",
        )
        assert response.status_code == 400

    def test_notifications_page_marks_read(self, client):
        user = make_student().user
        notify(user, "Prvé upozornenie")
        client.force_login(user)
        html = client.get(reverse("notifications")).content.decode()
        assert "Prvé upozornenie" in html
        assert Notification.objects.get().read_at is not None


def _notify(user, count):
    Notification.objects.bulk_create(
        Notification(user=user, title=f"Upozornenie {i}") for i in range(count)
    )


class TestNotificationLength:
    def test_long_title_and_body_are_truncated(self):
        n = notify(make_user(), "N" * 400, "B" * 900)
        n.refresh_from_db()
        assert len(n.title) <= 150 and len(n.body) <= 500

    def test_event_with_longest_title_still_notifies(
        self, client, django_capture_on_commit_callbacks
    ):
        group = make_group()
        student = make_student(group=group)
        client.force_login(group.educator)
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(
                reverse("educator:events"),
                {"kind": "collective", "title": "K" * 150, "date": timezone.localdate().isoformat(),
                 "time": "", "place": "", "description": "", "groups": [group.pk]},
            )  # fmt: skip
        assert response.status_code == 302
        assert Event.objects.count() == 1
        assert Notification.objects.filter(user=student.user).count() == 1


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
