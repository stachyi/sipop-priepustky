from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from attendance.models import AttendanceCheck, AttendanceEntry, StatusEvent
from attendance.services import (
    change_status,
    gate_arrival,
    gate_departure,
    prefill_check,
    submit_check,
)
from passes.services import approve_pass, create_pass
from tests.factories import make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db
R = AttendanceEntry.Result


@pytest.fixture
def group_setup():
    educator = make_educator()
    group = make_group(educator=educator)
    at_home = make_student(group=group, last_name="Domáci")
    on_pass = make_student(group=group, last_name="Vonku")
    present = make_student(group=group, last_name="Tu")
    missing = make_student(group=group, last_name="Nikde")
    now = timezone.now()
    change_status(at_home, StatusEvent.Status.HOME, by=educator, source="educator", reason="víkend")
    create_pass(
        on_pass,
        valid_from=now - timedelta(hours=1),
        valid_to=now + timedelta(hours=1),
        destination="Krúžok",
        created_by=educator,
    )
    return educator, group, at_home, on_pass, present, missing


class TestPrefill:
    def test_home_and_pass_are_prefilled(self, group_setup):
        _, group, at_home, on_pass, present, _ = group_setup
        rows = {r["student"].pk: r for r in prefill_check(group)}

        assert rows[at_home.pk]["result"] == R.HOME
        assert rows[at_home.pk]["locked"] is True
        assert rows[on_pass.pk]["result"] == R.ON_PASS
        assert rows[on_pass.pk]["reason"] == "Krúžok"
        assert rows[on_pass.pk]["pass_until"] is not None
        assert rows[present.pk]["locked"] is False


class TestSubmit:
    def test_submit_creates_snapshot(self, group_setup):
        educator, group, at_home, on_pass, present, missing = group_setup
        check = submit_check(
            group,
            timezone.localdate(),
            {present.pk: R.PRESENT, missing.pk: R.ABSENT},
            by=educator,
        )
        results = {e.student_id: e.result for e in check.entries.all()}
        assert results == {
            at_home.pk: R.HOME,
            on_pass.pk: R.ON_PASS,
            present.pk: R.PRESENT,
            missing.pk: R.ABSENT,
        }

    def test_snapshot_does_not_change_after_pass_edit(self, group_setup):
        educator, group, _, on_pass, present, missing = group_setup
        check = submit_check(
            group, timezone.localdate(), {present.pk: R.PRESENT, missing.pk: R.ABSENT}, by=educator
        )
        p = on_pass.passes.get()
        p.destination = "Zmenené"
        p.valid_to = p.valid_to + timedelta(hours=5)
        p.save()
        on_pass.user.last_name = "Premenovaný"
        on_pass.user.save()

        entry = check.entries.get(student=on_pass)
        assert entry.reason == "Krúžok"
        assert "Vonku" in entry.student_name
        assert entry.pass_until < p.valid_to

    def test_second_submit_same_day_is_rejected(self, group_setup):
        educator, group, _, _, present, missing = group_setup
        data = {present.pk: R.PRESENT, missing.pk: R.ABSENT}
        submit_check(group, timezone.localdate(), data, by=educator)
        with pytest.raises(ValidationError):
            submit_check(group, timezone.localdate(), data, by=educator)
        assert AttendanceCheck.objects.count() == 1

    def test_missing_answer_is_rejected(self, group_setup):
        educator, group, _, _, present, _ = group_setup
        with pytest.raises(ValidationError):
            submit_check(group, timezone.localdate(), {present.pk: R.PRESENT}, by=educator)
        assert not AttendanceCheck.objects.exists()


class TestCheckView:
    def test_educator_submits_via_form(self, client, group_setup):
        educator, group, _, _, present, missing = group_setup
        client.force_login(educator)
        url = reverse("educator:check")
        assert client.get(url).status_code == 200
        response = client.post(
            f"{url}?group={group.pk}",
            {f"s{present.pk}": R.PRESENT, f"s{missing.pk}": R.ABSENT},
        )
        assert response.status_code == 302
        assert AttendanceCheck.objects.filter(group=group).exists()

    def test_foreign_group_is_forbidden(self, client, group_setup):
        _, group, _, _, _, _ = group_setup
        client.force_login(make_educator())
        response = client.post(f"{reverse('educator:check')}?group={group.pk}", {})
        assert response.status_code == 403

    def test_gatekeeper_cannot_open(self, client):
        client.force_login(make_user(User.Role.GATEKEEPER))
        assert client.get(reverse("educator:check")).status_code == 403


def _approved(student, start, end):
    p = create_pass(student, valid_from=start, valid_to=end, destination="Mesto",
                    created_by=student.user)  # fmt: skip
    approve_pass(p, by=make_educator())
    return p


class TestPrefillUsesCurrentStatus:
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
