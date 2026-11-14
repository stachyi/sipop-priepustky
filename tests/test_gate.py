from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from attendance.models import StatusEvent
from attendance.services import (
    change_status,
    detect_alerts,
    gate_arrival,
    gate_departure,
)
from passes.models import HomeDeparture
from passes.services import approve_pass, create_pass, report_home_departure
from tests.factories import make_educator, make_student, make_user

pytestmark = pytest.mark.django_db
S = StatusEvent.Status


def _approved_pass(student, start, end):
    p = create_pass(
        student, valid_from=start, valid_to=end, destination="Mesto", created_by=student.user
    )
    approve_pass(p, by=make_educator())
    return p


@pytest.fixture
def gatekeeper():
    return make_user(User.Role.GATEKEEPER)


class TestDeparture:
    def test_departure_with_valid_pass(self, gatekeeper):
        student = make_student()
        now = timezone.now()
        p = _approved_pass(student, now - timedelta(minutes=10), now + timedelta(hours=1))

        result = gate_departure(student, by=gatekeeper, now=now)

        assert student.current_status == S.ON_PASS
        assert result.event.pass_obj == p
        assert result.not_yet_valid is False

    def test_departure_before_start_warns_but_does_not_block(self, gatekeeper):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now + timedelta(minutes=30), now + timedelta(hours=2))

        result = gate_departure(student, by=gatekeeper, now=now)

        assert result.not_yet_valid is True
        assert student.current_status == S.ON_PASS

    def test_departure_with_reported_home_departure_sets_home(self, gatekeeper):
        student = make_student()
        hd = report_home_departure(
            student, leave_date=timezone.localdate(), created_by=student.user
        )

        result = gate_departure(student, by=gatekeeper)

        assert student.current_status == S.HOME
        assert result.event.home_departure == hd

    def test_departure_without_pass_is_recorded_with_note(self, gatekeeper):
        student = make_student()
        result = gate_departure(student, by=gatekeeper)
        assert student.current_status == S.ON_PASS
        assert result.without_pass is True

    def test_arrival(self, gatekeeper):
        student = make_student()
        gate_departure(student, by=gatekeeper)
        gate_arrival(student, by=gatekeeper)
        assert student.current_status == S.IN_DORM


class TestAlerts:
    def test_expired_pass_becomes_late(self, gatekeeper):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now - timedelta(hours=2), now - timedelta(hours=1, minutes=30))
        gate_departure(student, by=gatekeeper, now=now - timedelta(hours=2))

        created = detect_alerts(now)

        assert student.current_status == S.LATE
        assert len(created) == 1

    def test_valid_pass_but_in_dorm_is_mismatch(self):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now - timedelta(minutes=10), now + timedelta(hours=1))
        detect_alerts(now)
        assert student.current_status == S.MISMATCH

    def test_detect_alerts_is_idempotent(self):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now - timedelta(minutes=10), now + timedelta(hours=1))
        detect_alerts(now)
        assert detect_alerts(now) == []
        assert student.status_events.count() == 1

    def test_returned_early_is_not_mismatch(self, gatekeeper):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now - timedelta(minutes=30), now + timedelta(hours=1))
        gate_departure(student, by=gatekeeper, now=now - timedelta(minutes=20))
        gate_arrival(student, by=gatekeeper)
        detect_alerts(now)
        assert student.current_status == S.IN_DORM

    def test_home_student_is_never_late(self, gatekeeper):
        student = make_student()
        change_status(student, S.HOME, by=gatekeeper, source="gatekeeper")
        assert detect_alerts() == []


class TestBoardView:
    def test_board_lists_students_and_filters(self, client, gatekeeper):
        a = make_student(first_name="Anna", last_name="Doma")
        make_student(first_name="Boris", last_name="Tu")
        change_status(a, S.HOME, by=gatekeeper, source="gatekeeper")
        client.force_login(gatekeeper)

        html = client.get(reverse("gate:board")).content.decode()
        assert "Doma Anna" in html and "Tu Boris" in html

        html = client.get(reverse("gate:board"), {"status": "home"}).content.decode()
        assert "Doma Anna" in html and "Tu Boris" not in html

        html = client.get(reverse("gate:board"), {"q": "bor"}).content.decode()
        assert "Tu Boris" in html and "Doma Anna" not in html

    def test_departure_button_via_htmx_shows_not_yet_valid(self, client, gatekeeper):
        student = make_student()
        now = timezone.now()
        _approved_pass(student, now + timedelta(hours=1), now + timedelta(hours=2))
        client.force_login(gatekeeper)
        response = client.post(reverse("gate:depart", args=[student.pk]), HTTP_HX_REQUEST="true")
        assert response.status_code == 200
        assert "Ešte neplatí" in response.content.decode()
        assert student.current_status == S.ON_PASS

    def test_board_shows_alerts_panel(self, client, gatekeeper):
        student = make_student(first_name="Lenka", last_name="Neskoro")
        now = timezone.now()
        _approved_pass(student, now - timedelta(hours=3), now - timedelta(hours=1))
        gate_departure(student, by=gatekeeper, now=now - timedelta(hours=3))
        client.force_login(gatekeeper)
        html = client.get(reverse("gate:board")).content.decode()
        assert "Meškanie" in html
        assert "Neskoro Lenka" in html

    def test_educator_cannot_press_gate_buttons(self, client):
        student = make_student()
        client.force_login(make_educator())
        assert client.post(reverse("gate:arrive", args=[student.pk])).status_code == 403


def _approved(student, start, end):
    p = create_pass(student, valid_from=start, valid_to=end, destination="Mesto",
                    created_by=student.user)  # fmt: skip
    approve_pass(p, by=make_educator())
    return p


class TestStaleHomeDeparture:
    def test_old_report_without_return_date_is_ignored(self):
        student = make_student()
        HomeDeparture.objects.create(
            student=student, leave_date=timezone.localdate() - timedelta(days=7),
            created_by=student.user,
        )  # fmt: skip
        now = timezone.now()
        p = _approved(student, now - timedelta(minutes=5), now + timedelta(hours=1))

        result = gate_departure(student, by=make_user(User.Role.GATEKEEPER), now=now)

        assert result.event.status == S.ON_PASS
        assert result.event.pass_obj == p

    def test_multi_day_report_still_valid_within_range(self):
        student = make_student()
        today = timezone.localdate()
        HomeDeparture.objects.create(
            student=student, leave_date=today - timedelta(days=1),
            return_date=today + timedelta(days=1), created_by=student.user,
        )  # fmt: skip
        result = gate_departure(student, by=make_user(User.Role.GATEKEEPER))
        assert result.event.status == S.HOME


class TestGateIdempotent:
    def test_double_arrival_creates_one_event(self):
        student = make_student()
        gate = make_user(User.Role.GATEKEEPER)
        gate_departure(student, by=gate)
        gate_arrival(student, by=gate)
        gate_arrival(student, by=gate)
        assert list(student.status_events.values_list("status", flat=True)) == [
            S.IN_DORM, S.ON_PASS,
        ]  # fmt: skip

    def test_double_departure_creates_one_event(self):
        student = make_student()
        gate = make_user(User.Role.GATEKEEPER)
        gate_departure(student, by=gate)
        gate_departure(student, by=gate)
        assert student.status_events.count() == 1


def test_gate_row_swap_asks_page_to_refresh_counters(client):
    student = make_student()
    client.force_login(make_user(User.Role.GATEKEEPER))
    response = client.post(reverse("gate:depart", args=[student.pk]), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert response["HX-Trigger"] == "gate-changed"
    board = client.get(reverse("gate:board")).content.decode()
    assert 'id="gate-stats"' in board and 'id="gate-tabs"' in board and 'id="gate-alerts"' in board
