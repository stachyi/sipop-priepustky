import time
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from attendance.models import AttendanceEntry, StatusEvent
from attendance.services import (
    daily_summary,
    submit_check,
)
from core.models import AuditLog
from core.staffroom import SESSION_EDUCATOR, SESSION_LAST_SEEN, staffroom_set_home
from passes.models import Pass
from tests.factories import make_educator, make_group, make_student, make_user, select_educator

pytestmark = pytest.mark.django_db
R = AttendanceEntry.Result


class TestSelection:
    def test_without_selection_redirects_toselect_educator(self, staffroom_client):
        response = staffroom_client.get(reverse("staffroom:summary"))
        assert response.status_code == 302
        assert response.url == reverse("staffroom:select")

    def test_select_page_lists_educators(self, staffroom_client):
        make_educator(first_name="Jana", last_name="Nováková")
        html = staffroom_client.get(reverse("staffroom:select")).content.decode()
        assert "Nováková Jana" in html

    def test_select_without_pin(self, staffroom_client):
        educator = make_educator()
        response = select_educator(staffroom_client, educator)
        assert response.url == reverse("staffroom:summary")
        assert staffroom_client.session[SESSION_EDUCATOR] == educator.pk

    def test_wrong_pin_is_rejected(self, staffroom_client):
        educator = make_educator()
        educator.set_staffroom_pin("1234")
        educator.save()
        response = select_educator(staffroom_client, educator, pin="0000")
        assert response.status_code == 200
        assert SESSION_EDUCATOR not in staffroom_client.session
        assert select_educator(staffroom_client, educator, pin="1234").status_code == 302

    def test_auto_lock_after_inactivity(self, staffroom_client, settings):
        select_educator(staffroom_client, make_educator())
        session = staffroom_client.session
        session[SESSION_LAST_SEEN] = time.time() - (settings.STAFFROOM_LOCK_MINUTES * 60 + 60)
        session.save()

        response = staffroom_client.get(reverse("staffroom:summary"))

        assert response.url == reverse("staffroom:select")
        assert SESSION_EDUCATOR not in staffroom_client.session

    def test_activity_keeps_session_unlocked(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        assert staffroom_client.get(reverse("staffroom:summary")).status_code == 200

    def test_lock_button(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        staffroom_client.post(reverse("staffroom:lock"))
        assert SESSION_EDUCATOR not in staffroom_client.session

    def test_educator_cannot_open_staffroom(self, client):
        client.force_login(make_educator())
        assert client.get(reverse("staffroom:summary")).status_code == 403


class TestStatusChange:
    def test_set_home_writes_audit_with_educator_name(self, staffroom_client):
        educator = make_educator(first_name="Jana", last_name="Nováková")
        student = make_student()
        select_educator(staffroom_client, educator)

        response = staffroom_client.post(
            reverse("staffroom:change_status", args=[student.pk]),
            {"kind": "home", "reason": "volala mama"},
        )

        assert response.status_code == 302
        event = student.last_event
        assert event.status == StatusEvent.Status.HOME
        assert event.source == StatusEvent.Source.STAFFROOM
        assert event.acting_educator == educator
        log = AuditLog.objects.get()
        assert log.acting_educator == educator
        assert log.action == "status_home"
        assert "Nováková" in str(log)

    def test_pass_with_time_and_reason(self, staffroom_client):
        educator = make_educator()
        student = make_student()
        select_educator(staffroom_client, educator)
        day = timezone.localdate().isoformat()

        staffroom_client.post(
            reverse("staffroom:change_status", args=[student.pk]),
            {
                "kind": "pass",
                "day": day,
                "time_from": "16:00",
                "time_to": "19:00",
                "reason": "Lekár",
            },
        )

        p = Pass.objects.get()
        assert p.status == Pass.State.APPROVED
        assert p.destination == "Lekár"
        assert student.current_status == StatusEvent.Status.ON_PASS
        assert AuditLog.objects.get().action == "status_pass"

    def test_pass_without_reason_is_rejected(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        student = make_student()
        response = staffroom_client.post(
            reverse("staffroom:change_status", args=[student.pk]),
            {
                "kind": "pass",
                "day": timezone.localdate().isoformat(),
                "time_from": "16:00",
                "time_to": "17:00",
            },
        )
        assert response.status_code == 200
        assert not Pass.objects.exists()


class TestSummary:
    def test_daily_summary_counts(self):
        educator = make_educator()
        g1 = make_group(name="A", educator=educator)
        make_group(name="B")
        s1, s2, s3 = (make_student(group=g1) for _ in range(3))
        submit_check(
            g1,
            timezone.localdate(),
            {s1.pk: R.PRESENT, s2.pk: R.PRESENT, s3.pk: R.ABSENT},
            by=educator,
        )

        summary = daily_summary(timezone.localdate())

        a, b = summary["rows"]
        assert a["group"].name == "A"
        assert a["submitted"] is True
        assert (a["total"], a["present"], a["absent"], a["home"], a["on_pass"]) == (3, 2, 1, 0, 0)
        assert b["submitted"] is False
        assert summary["total"]["present"] == 2

    def test_summary_page_shows_groups_and_passes(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        group = make_group(name="Skupina Z")
        html = staffroom_client.get(reverse("staffroom:summary")).content.decode()
        assert group.name in html
        assert "čaká" in html


def test_staffroom_change_is_atomic():
    student = make_student()
    with (
        mock.patch("core.staffroom.log_action", side_effect=RuntimeError("db")),
        pytest.raises(RuntimeError),
    ):
        staffroom_set_home(student, by=make_user(User.Role.STAFFROOM),
                           acting_educator=make_educator())  # fmt: skip
    assert not StatusEvent.objects.exists()
    assert not AuditLog.objects.exists()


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
