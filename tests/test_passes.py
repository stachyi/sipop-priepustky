from datetime import time, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from passes.models import HomeDeparture, Pass
from passes.services import (
    approve_pass,
    create_pass,
    pass_outside_windows,
    reject_pass,
    report_home_departure,
)
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


class TestWindows:
    @pytest.mark.parametrize(
        ("start", "end", "outside"),
        [
            ((16, 30), (17, 30), False),
            ((15, 0), (16, 30), False),  # zasahuje do okna 16-18
            ((20, 30), (22, 0), False),
            ((10, 0), (11, 0), True),
            ((18, 0), (20, 0), True),
        ],
    )
    def test_pass_outside_windows(self, start, end, outside):
        assert pass_outside_windows(at(*start), at(*end)) is outside


class TestCreatePass:
    def test_student_pass_is_pending(self):
        student = make_student()
        p = create_pass(
            student,
            valid_from=at(16),
            valid_to=at(17),
            destination="Obchod",
            created_by=student.user,
        )
        assert p.status == Pass.State.PENDING

    def test_educator_pass_is_approved_immediately(self):
        educator = make_educator()
        student = make_student(group=make_group(educator=educator))
        p = create_pass(
            student, valid_from=at(16), valid_to=at(17), destination="Lekár", created_by=educator
        )
        assert p.status == Pass.State.APPROVED
        assert p.decided_by == educator

    def test_end_before_start_is_rejected(self):
        student = make_student()
        with pytest.raises(ValidationError):
            create_pass(
                student,
                valid_from=at(17),
                valid_to=at(16),
                destination="X",
                created_by=student.user,
            )


class TestDecisions:
    def test_approve_and_reject(self):
        educator = make_educator()
        student = make_student()
        p1 = create_pass(
            student, valid_from=at(16), valid_to=at(17), destination="A", created_by=student.user
        )
        p2 = create_pass(
            student, valid_from=at(20), valid_to=at(21), destination="B", created_by=student.user
        )

        approve_pass(p1, by=educator)
        reject_pass(p2, by=educator, reason="Zajtra písomka")

        p1.refresh_from_db()
        p2.refresh_from_db()
        assert p1.status == Pass.State.APPROVED
        assert p2.status == Pass.State.REJECTED
        assert p2.decision_reason == "Zajtra písomka"
        assert p2.decided_at is not None

    def test_cannot_decide_twice(self):
        student = make_student()
        p = create_pass(
            student, valid_from=at(16), valid_to=at(17), destination="A", created_by=student.user
        )
        approve_pass(p, by=make_educator())
        with pytest.raises(ValidationError):
            reject_pass(p, by=make_educator())


def test_report_home_departure():
    student = make_student()
    today = timezone.localdate()
    hd = report_home_departure(
        student, leave_date=today, return_date=today + timedelta(days=2), created_by=student.user
    )
    assert HomeDeparture.objects.get() == hd


class TestStudentViews:
    def test_home_shows_status(self, client):
        student = make_student()
        client.force_login(student.user)
        response = client.get(reverse("student:home"))
        assert response.status_code == 200
        assert "Na internáte" in response.content.decode()

    def test_new_pass_form_creates_pending_pass(self, client):
        student = make_student()
        client.force_login(student.user)
        day = timezone.localdate()
        response = client.post(
            reverse("student:new_pass"),
            {
                "day": day.isoformat(),
                "time_from": "16:15",
                "time_to": "17:30",
                "destination": "Obchod",
                "note": "",
            },
        )
        assert response.status_code == 302
        p = Pass.objects.get()
        assert p.student == student
        assert p.status == Pass.State.PENDING
        assert timezone.localtime(p.valid_from).hour == 16

    def test_new_pass_with_end_before_start_shows_error(self, client):
        student = make_student()
        client.force_login(student.user)
        response = client.post(
            reverse("student:new_pass"),
            {
                "day": timezone.localdate().isoformat(),
                "time_from": "17:00",
                "time_to": "16:00",
                "destination": "X",
            },
        )
        assert response.status_code == 200
        assert not Pass.objects.exists()
        assert "musí byť neskôr" in response.content.decode()

    def test_pass_outside_windows_is_saved_with_warning(self, client):
        student = make_student()
        client.force_login(student.user)
        response = client.post(
            reverse("student:new_pass"),
            {
                "day": timezone.localdate().isoformat(),
                "time_from": "10:00",
                "time_to": "11:00",
                "destination": "Pošta",
            },
            follow=True,
        )
        assert Pass.objects.count() == 1
        assert "nie je priepustka potrebná" in response.content.decode()

    def test_home_departure_form(self, client):
        student = make_student()
        client.force_login(student.user)
        response = client.post(
            reverse("student:home_departure"),
            {"leave_date": timezone.localdate().isoformat(), "return_date": "", "note": "víkend"},
        )
        assert response.status_code == 302
        assert HomeDeparture.objects.filter(student=student).exists()

    def test_my_passes_shows_only_own(self, client):
        student = make_student()
        other = make_student()
        create_pass(
            other,
            valid_from=at(16),
            valid_to=at(17),
            destination="Tajné miesto",
            created_by=other.user,
        )
        create_pass(
            student,
            valid_from=at(16),
            valid_to=at(17),
            destination="Moje miesto",
            created_by=student.user,
        )
        client.force_login(student.user)
        html = client.get(reverse("student:passes")).content.decode()
        assert "Moje miesto" in html
        assert "Tajné miesto" not in html

    def test_educator_cannot_use_student_pages(self, client):
        client.force_login(make_user(User.Role.EDUCATOR))
        assert client.get(reverse("student:home")).status_code == 403


def test_evening_pass_can_cross_midnight(client):
    student = make_student()
    client.force_login(student.user)
    client.post(
        reverse("student:new_pass"),
        {"day": timezone.localdate().isoformat(), "time_from": "21:00", "time_to": "00:30",
         "destination": "Koncert"},
    )  # fmt: skip
    p = Pass.objects.get()
    assert timezone.localtime(p.valid_to).date() == timezone.localdate() + timedelta(days=1)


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


def test_student_profile(client):
    student = make_student(first_name="Adam", last_name="Baláž")
    client.force_login(student.user)
    html = client.get(reverse("student:profile")).content.decode()
    assert "Baláž Adam" in html
    assert student.group.name in html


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
