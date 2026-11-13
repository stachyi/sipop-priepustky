"""Regresné testy z kontroly kvality (2026-11-13): chyby, navigácia, výkon zoznamov."""

from datetime import timedelta

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Coverage, User
from accounts.services import cancel_coverage, create_coverage
from attendance.models import AttendanceCheck
from events.models import Event
from notifications.models import Notification
from notifications.services import notify
from passes.forms import HomeDepartureForm, PassForm
from passes.models import Pass
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def staffroom_client(client):
    client.force_login(make_user(User.Role.STAFFROOM))
    return client


def _select(client, educator):
    return client.post(reverse("staffroom:select"), {"educator": educator.pk, "pin": ""})


def _query_count(client, url) -> int:
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx)


class TestCoverageCancel:
    def test_ended_coverage_is_not_extended(self):
        """Zrušenie už skončeného suplovania mu nesmie spätne predĺžiť platnosť."""
        group = make_group()
        now = timezone.now()
        coverage = create_coverage(
            group, make_educator(), now - timedelta(days=3), now - timedelta(days=2),
            by=group.educator, source="manual",
        )  # fmt: skip
        ended_at = coverage.valid_to
        with pytest.raises(ValidationError):
            cancel_coverage(coverage, by=group.educator)
        coverage.refresh_from_db()
        assert coverage.valid_to == ended_at

    def test_view_shows_message_instead_of_error(self, client):
        group = make_group()
        now = timezone.now()
        coverage = create_coverage(
            group, make_educator(), now - timedelta(days=3), now - timedelta(days=2),
            by=group.educator, source="manual",
        )  # fmt: skip
        client.force_login(group.educator)
        response = client.post(reverse("educator:coverage_cancel", args=[coverage.pk]), follow=True)
        assert response.status_code == 200
        assert "už skončilo" in response.content.decode()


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


class TestBadInputNever500:
    def test_staffroom_select_with_garbage_id(self, staffroom_client):
        response = staffroom_client.post(reverse("staffroom:select"), {"educator": "abc"})
        assert response.status_code == 200
        assert "Vyberte svoje meno" in response.content.decode()

    def test_staffroom_reassign_with_garbage_id(self, staffroom_client):
        educator = make_educator()
        _select(staffroom_client, educator)
        response = staffroom_client.post(
            reverse("staffroom:coverages"), {"coverage": "abc", "grantee": educator.pk}
        )
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "name", ["educator:overview", "educator:check", "educator:passes", "educator:new_pass"]
    )
    @pytest.mark.parametrize("value", ["²", "abc", "99999999999999999999999"])
    def test_group_parameter(self, client, name, value):
        group = make_group()
        client.force_login(group.educator)
        assert client.get(reverse(name), {"group": value}).status_code in (200, 404)

    def test_pass_form_rejects_absurd_year(self):
        form = PassForm(
            {"day": "9999-12-31", "time_from": "21:00", "time_to": "00:30", "destination": "x"}
        )
        assert not form.is_valid()
        assert "day" in form.errors

    def test_home_departure_same_day_return_before_leave(self):
        today = timezone.localdate().isoformat()
        form = HomeDepartureForm(
            {"leave_date": today, "leave_time": "15:00", "return_date": today,
             "return_time": "14:00"}
        )  # fmt: skip
        assert not form.is_valid()
        assert "return_time" in form.errors


class TestWindowsWarning:
    def test_educator_pass_outside_windows_warns_but_saves(self, client):
        student = make_student()
        client.force_login(student.group.educator)
        response = client.post(
            reverse("educator:create_pass", args=[student.pk]),
            {"day": timezone.localdate().isoformat(), "time_from": "10:00", "time_to": "11:00",
             "destination": "Lekár", "note": ""},
            follow=True,
        )  # fmt: skip
        assert Pass.objects.filter(student=student, status=Pass.State.APPROVED).count() == 1
        assert "nie je priepustka potrebná" in response.content.decode()


class TestNavigation:
    def test_educator_can_log_out_from_more_page(self, client):
        """Na mobile nie je bočné menu – odhlásenie musí byť aj na stránke Viac."""
        client.force_login(make_group().educator)
        html = client.get(reverse("educator:more")).content.decode()
        assert html.count(f'action="{reverse("logout")}"') >= 2  # bočné menu + zoznam Viac

    def test_staffroom_pages_have_logout_and_notifications(self, staffroom_client):
        _select(staffroom_client, make_educator())
        html = staffroom_client.get(reverse("staffroom:summary")).content.decode()
        assert f'action="{reverse("logout")}"' in html
        assert f'href="{reverse("notifications")}"' in html

    def test_admin_menu_has_no_forbidden_links(self, client):
        make_group()
        admin_user = make_user(User.Role.ADMIN, is_staff=True, is_superuser=True)
        client.force_login(admin_user)
        html = client.get(reverse("educator:overview")).content.decode()
        assert f'href="{reverse("educator:more")}"' not in html
        assert reverse("admin:index") in html
        assert reverse("gate:board") in html and reverse("staffroom:select") in html
        assert "Administrátor" in html

    def test_admin_site_links_back_to_app(self, client):
        client.force_login(make_user(User.Role.ADMIN, is_staff=True, is_superuser=True))
        html = client.get(reverse("admin:index")).content.decode()
        assert reverse("educator:overview") in html

    def test_wrong_role_gets_friendly_403(self, client):
        client.force_login(make_student().user)
        response = client.get(reverse("gate:board"))
        assert response.status_code == 403
        html = response.content.decode()
        assert "Sem nemáš prístup" in html and 'href="/"' in html

    def test_unknown_page_gets_friendly_404(self, client):
        response = client.get("/nic-take-tu-nie-je/")
        assert response.status_code == 404
        assert "Stránka sa nenašla" in response.content.decode()

    def test_staffroom_pass_list_shows_student_name(self, staffroom_client):
        student = make_student(first_name="Adam", last_name="Baláž")
        create_pass(student, valid_from=at(16), valid_to=at(18), destination="Kino",
                    created_by=student.group.educator)  # fmt: skip
        _select(staffroom_client, make_educator())
        html = staffroom_client.get(reverse("staffroom:summary")).content.decode()
        assert "Baláž Adam" in html.split("Priepustky s časom a dôvodom")[1].split("<form")[0]


class TestListQueries:
    """Počet SQL dotazov zoznamu nesmie rásť s počtom riadkov (N+1)."""

    def test_overview_pending_requests(self, client):
        group = make_group()
        client.force_login(group.educator)
        url = reverse("educator:overview")

        def add_pending():
            student = make_student(group=group)
            create_pass(student, valid_from=at(16, days=1), valid_to=at(18, days=1),
                        destination="Mesto", created_by=student.user)  # fmt: skip

        add_pending()
        before = _query_count(client, url)
        for _ in range(4):
            add_pending()
        assert _query_count(client, url) == before

    def test_educator_passes(self, client):
        group = make_group()
        client.force_login(group.educator)
        url = reverse("educator:passes")
        student = make_student(group=group)
        create_pass(student, valid_from=at(16), valid_to=at(18), destination="A",
                    created_by=student.user)  # fmt: skip
        before = _query_count(client, url)
        for _ in range(4):
            create_pass(make_student(group=group), valid_from=at(16), valid_to=at(18),
                        destination="B", created_by=group.educator)  # fmt: skip
        assert _query_count(client, url) == before

    def test_staffroom_coverages(self, staffroom_client):
        _select(staffroom_client, make_educator())
        url = reverse("staffroom:coverages")
        now = timezone.now()

        def add_coverage():
            group = make_group()
            create_coverage(group, make_educator(), now, now + timedelta(days=1),
                            by=group.educator, source=Coverage.Source.MANUAL)  # fmt: skip

        add_coverage()
        before = _query_count(staffroom_client, url)
        for _ in range(3):
            add_coverage()
        # pribudnú len vychovávatelia vo výbere, nie dotazy
        assert _query_count(staffroom_client, url) == before

    def test_staffroom_summary_groups(self, staffroom_client):
        _select(staffroom_client, make_educator())
        url = reverse("staffroom:summary")
        make_student()
        before = _query_count(staffroom_client, url)
        for _ in range(4):
            make_student()  # každý v novej skupine
        assert _query_count(staffroom_client, url) == before


def test_evening_check_is_read_only_in_admin(rf):
    """Snapshot večernej kontroly nesmie zmeniť ani administrátor."""
    request = rf.get("/")
    request.user = make_user(User.Role.ADMIN, is_staff=True, is_superuser=True)
    model_admin = admin.site._registry[AttendanceCheck]
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_delete_permission(request)


def test_gate_row_swap_asks_page_to_refresh_counters(client):
    """Po Odišiel (HTMX) server pošle udalosť, aby sa obnovili počty a upozornenia."""
    student = make_student()
    client.force_login(make_user(User.Role.GATEKEEPER))
    response = client.post(reverse("gate:depart", args=[student.pk]), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert response["HX-Trigger"] == "gate-changed"
    board = client.get(reverse("gate:board")).content.decode()
    assert 'id="gate-stats"' in board and 'id="gate-tabs"' in board and 'id="gate-alerts"' in board
