"""Regresné testy pre nálezy z finálneho code review."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from accounts.models import Absence, PreferredSubstitute, User
from accounts.services import create_absence, create_coverage
from attendance.models import AttendanceEntry, StatusEvent
from attendance.services import gate_arrival, gate_departure, prefill_check
from core.models import AuditLog
from core.staffroom import staffroom_set_home
from passes.models import HomeDeparture, Pass
from passes.services import approve_pass, create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db
S = StatusEvent.Status


def _approved(student, start, end):
    p = create_pass(student, valid_from=start, valid_to=end, destination="Mesto",
                    created_by=student.user)  # fmt: skip
    approve_pass(p, by=make_educator())
    return p


class TestStaffroomCannotUseEducatorActions:
    """#1: zdieľaný účet nesmie obísť výber vychovávateľa a AuditLog."""

    @pytest.mark.parametrize("name", ["approve", "reject"])
    def test_pass_decisions_forbidden(self, client, name):
        student = make_student()
        p = create_pass(student, valid_from=at(16), valid_to=at(17), destination="X",
                        created_by=student.user)  # fmt: skip
        client.force_login(make_user(User.Role.STAFFROOM))
        assert client.post(reverse(f"educator:{name}", args=[p.pk])).status_code == 403
        p.refresh_from_db()
        assert p.status == Pass.State.PENDING

    @pytest.mark.parametrize("name", ["set_home", "create_pass"])
    def test_student_actions_forbidden(self, client, name):
        student = make_student()
        client.force_login(make_user(User.Role.STAFFROOM))
        assert client.post(reverse(f"educator:{name}", args=[student.pk])).status_code == 403
        assert not StatusEvent.objects.exists()

    def test_overview_forbidden(self, client):
        client.force_login(make_user(User.Role.STAFFROOM))
        assert client.get(reverse("educator:overview")).status_code == 403


class TestStaleHomeDeparture:
    """#2: starý nespracovaný odchod domov nesmie prebiť platnú priepustku."""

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


class TestPrefillUsesCurrentStatus:
    """#3: kto sa už vrátil, nesmie byť v kontrole zamknutý ako „na priepustke"."""

    def test_returned_student_is_not_locked(self):
        educator = make_educator()
        group = make_group(educator=educator)
        student = make_student(group=group)
        gate = make_user(User.Role.GATEKEEPER)
        now = timezone.now()
        _approved(student, now - timedelta(minutes=30), now + timedelta(hours=1))
        gate_departure(student, by=gate, now=now - timedelta(minutes=20))
        gate_arrival(student, by=gate)

        (row,) = prefill_check(group, now)

        assert row["locked"] is False

    def test_late_student_reason_says_late(self):
        group = make_group()
        student = make_student(group=group)
        gate = make_user(User.Role.GATEKEEPER)
        now = timezone.now()
        _approved(student, now - timedelta(hours=3), now - timedelta(hours=1))
        gate_departure(student, by=gate, now=now - timedelta(hours=3))
        from attendance.services import detect_alerts

        detect_alerts(now)
        (row,) = prefill_check(group, now)
        assert row["result"] == AttendanceEntry.Result.ON_PASS
        assert "mešká" in row["reason"]


class TestAutoAssignmentGaps:
    """#4: čiastočné alebo neplatné suplovanie nebráni auto-prideleniu."""

    def test_partial_coverage_does_not_block(self):
        absent = make_educator()
        group = make_group(educator=absent)
        short = make_educator(last_name="Krátky")
        make_educator(last_name="Druhý")
        start = timezone.now()
        create_coverage(group, short, start, start + timedelta(hours=1), by=absent,
                        source="manual")  # fmt: skip
        _, coverages = create_absence(absent, start, start + timedelta(days=2), by=absent)
        assert len(coverages) == 1

    def test_absent_substitute_does_not_block(self):
        absent = make_educator()
        group = make_group(educator=absent)
        sub = make_educator()
        make_educator()
        start = timezone.now()
        end = start + timedelta(days=1)
        create_coverage(group, sub, start, end, by=absent, source="manual")
        Absence.objects.create(educator=sub, start=start, end=end)
        _, coverages = create_absence(absent, start, end, by=absent)
        assert len(coverages) == 1
        assert coverages[0].grantee != sub

    def test_non_educator_preferred_is_skipped(self):
        absent = make_educator()
        make_group(educator=absent)
        former = make_educator()
        PreferredSubstitute.objects.create(educator=absent, substitute=former, order=1)
        former.role = User.Role.GATEKEEPER
        former.save()
        other = make_educator()
        start = timezone.now()
        _, (coverage,) = create_absence(absent, start, start + timedelta(hours=3), by=absent)
        assert coverage.grantee == other


def test_staffroom_change_is_atomic():
    """#5: ak zlyhá zápis do AuditLog, nezostane ani StatusEvent."""
    student = make_student()
    with (
        mock.patch("core.staffroom.log_action", side_effect=RuntimeError("db")),
        pytest.raises(RuntimeError),
    ):
        staffroom_set_home(student, by=make_user(User.Role.STAFFROOM),
                           acting_educator=make_educator())  # fmt: skip
    assert not StatusEvent.objects.exists()
    assert not AuditLog.objects.exists()


class TestGateIdempotent:
    """#6: dvojité stlačenie nevytvorí duplicitnú históriu."""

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


def test_evening_pass_can_cross_midnight(client):
    """#9: priepustka po 20:00 môže skončiť po polnoci."""
    student = make_student()
    client.force_login(student.user)
    client.post(
        reverse("student:new_pass"),
        {"day": timezone.localdate().isoformat(), "time_from": "21:00", "time_to": "00:30",
         "destination": "Koncert"},
    )  # fmt: skip
    p = Pass.objects.get()
    assert timezone.localtime(p.valid_to).date() == timezone.localdate() + timedelta(days=1)


def test_login_lockout_is_per_client_address(client):
    """#10: zlé heslá z jedného počítača nezamknú účet pre iný počítač."""
    cache.clear()
    user = make_user(User.Role.GATEKEEPER)
    for _ in range(5):
        client.post(reverse("login"), {"username": user.username, "password": "zle"},
                    REMOTE_ADDR="10.0.0.66")  # fmt: skip
    response = client.post(reverse("login"), {"username": user.username, "password": "heslo-123"},
                           REMOTE_ADDR="10.0.0.1")  # fmt: skip
    assert response.status_code == 302
    cache.clear()


def test_admin_set_home_source_is_staffroom_like(client):
    """#11: admin nie je „vychovávateľ" – zdroj eventu zodpovedá role."""
    admin = make_user(User.Role.ADMIN)
    student = make_student()
    client.force_login(admin)
    client.post(reverse("educator:set_home", args=[student.pk]), {"reason": ""})
    assert student.last_event.source == StatusEvent.Source.STAFFROOM
