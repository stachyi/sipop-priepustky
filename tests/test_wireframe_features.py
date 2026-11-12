"""Funkcie doplnené podľa wireframov."""

from datetime import time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Coverage, User
from accounts.services import cancel_coverage, create_coverage
from attendance.models import StatusEvent
from core.models import AuditLog
from passes.models import HomeDeparture, Pass
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


def test_home_departure_with_times(client):
    student = make_student()
    client.force_login(student.user)
    today = timezone.localdate().isoformat()
    client.post(
        reverse("student:home_departure"),
        {"leave_date": today, "leave_time": "15:30", "return_date": "", "return_time": "",
         "note": ""},
    )  # fmt: skip
    assert HomeDeparture.objects.get().leave_time == time(15, 30)


class TestCancelCoverage:
    def test_running_coverage_ends_now(self):
        group = make_group()
        sub = make_educator()
        now = timezone.now()
        c = create_coverage(group, sub, now - timedelta(hours=1), now + timedelta(days=1),
                            by=group.educator, source="manual")  # fmt: skip
        cancel_coverage(c, by=group.educator)
        c.refresh_from_db()
        assert c.valid_to <= timezone.now()
        assert AuditLog.objects.filter(action="coverage_cancel").exists()

    def test_planned_coverage_is_deleted(self):
        group = make_group()
        now = timezone.now()
        start, end = now + timedelta(days=1), now + timedelta(days=2)
        c = create_coverage(group, make_educator(), start, end, by=group.educator, source="manual")
        cancel_coverage(c, by=group.educator)
        assert not Coverage.objects.filter(pk=c.pk).exists()

    def test_view_only_for_owner_or_grantee(self, client):
        group = make_group()
        sub = make_educator()
        now = timezone.now()
        c = create_coverage(group, sub, now, now + timedelta(days=1), by=group.educator,
                            source="manual")  # fmt: skip
        client.force_login(make_educator())
        assert client.post(reverse("educator:coverage_cancel", args=[c.pk])).status_code == 403
        client.force_login(sub)
        assert client.post(reverse("educator:coverage_cancel", args=[c.pk])).status_code == 302


def test_educator_passes_page_lists_group_passes(client):
    educator = make_educator()
    group = make_group(educator=educator)
    student = make_student(group=group)
    create_pass(student, valid_from=at(16), valid_to=at(17), destination="Kino",
                created_by=educator)  # fmt: skip
    client.force_login(educator)
    html = client.get(reverse("educator:passes")).content.decode()
    assert "Kino" in html


class TestNewPassWithStudentPicker:
    def test_creates_pass_for_chosen_student(self, client):
        educator = make_educator()
        student = make_student(group=make_group(educator=educator))
        client.force_login(educator)
        response = client.post(
            reverse("educator:new_pass"),
            {"student": student.pk, "day": at(16).date().isoformat(), "time_from": "16:00",
             "time_to": "17:00", "destination": "Lekár"},
        )  # fmt: skip
        assert response.status_code == 302
        assert Pass.objects.get().student == student

    def test_foreign_student_not_offered(self, client):
        educator = make_educator()
        make_group(educator=educator)
        foreign = make_student()
        client.force_login(educator)
        response = client.post(
            reverse("educator:new_pass"),
            {"student": foreign.pk, "day": at(16).date().isoformat(), "time_from": "16:00",
             "time_to": "17:00", "destination": "X"},
        )  # fmt: skip
        assert response.status_code == 200
        assert not Pass.objects.exists()


def test_student_profile(client):
    student = make_student(first_name="Adam", last_name="Baláž")
    client.force_login(student.user)
    html = client.get(reverse("student:profile")).content.decode()
    assert "Baláž Adam" in html
    assert student.group.name in html


def test_staffroom_summary_inline_status_change(client):
    client.force_login(make_user(User.Role.STAFFROOM))
    educator = make_educator()
    session = client.session
    session["staffroom_educator_id"] = educator.pk
    session["staffroom_last_seen"] = 9e12
    session.save()
    student = make_student()
    response = client.post(
        reverse("staffroom:summary"),
        {"student": student.pk, "kind": "home", "reason": "telefonát"},
    )
    assert response.status_code == 302
    assert student.last_event.status == StatusEvent.Status.HOME
    assert AuditLog.objects.get().acting_educator == educator
