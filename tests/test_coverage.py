from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Absence, Coverage, PreferredSubstitute, User
from accounts.services import create_absence, create_coverage, pick_substitute, reassign_coverage
from core.models import AuditLog
from core.permissions import managed_groups
from tests.factories import make_educator, make_group, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def period():
    start = timezone.now() - timedelta(minutes=5)
    return start, start + timedelta(days=1)


class TestManualCoverage:
    def test_substitute_from_foreign_group(self, period):
        absent = make_educator()
        group = make_group(educator=absent)
        foreign = make_educator()
        make_group(educator=foreign)  # zástup má vlastnú skupinu

        coverage = create_coverage(
            group, foreign, *period, by=absent, source=Coverage.Source.MANUAL
        )

        assert coverage.grantee == foreign
        assert group in managed_groups(foreign)
        assert AuditLog.objects.filter(action="coverage_create").exists()

    def test_cannot_substitute_while_absent(self, period):
        group = make_group()
        substitute = make_educator()
        Absence.objects.create(educator=substitute, start=period[0], end=period[1])
        with pytest.raises(ValidationError):
            create_coverage(group, substitute, *period, by=group.educator, source="manual")

    def test_access_ends_after_period(self, period):
        group = make_group()
        substitute = make_educator()
        create_coverage(group, substitute, *period, by=group.educator, source="manual")
        assert group not in managed_groups(substitute, at=period[1] + timedelta(minutes=1))


class TestAutoAssignment:
    def test_preferred_order_is_used(self, period):
        absent = make_educator()
        make_group(educator=absent)
        first = make_educator(last_name="Zeta")
        second = make_educator(last_name="Alfa")
        PreferredSubstitute.objects.create(educator=absent, substitute=first, order=1)
        PreferredSubstitute.objects.create(educator=absent, substitute=second, order=2)
        assert pick_substitute(absent, *period) == first

    def test_unavailable_preferred_is_skipped(self, period):
        absent = make_educator()
        first = make_educator()
        second = make_educator()
        PreferredSubstitute.objects.create(educator=absent, substitute=first, order=1)
        PreferredSubstitute.objects.create(educator=absent, substitute=second, order=2)
        Absence.objects.create(educator=first, start=period[0], end=period[1])
        assert pick_substitute(absent, *period) == second

    def test_least_loaded_then_alphabetical(self, period):
        absent = make_educator(last_name="Chýbajúci")
        busy = make_educator(last_name="Aaa")  # abecedne prvý, ale už supluje
        free_b = make_educator(last_name="Bbb")
        make_educator(last_name="Ccc")
        create_coverage(make_group(), busy, *period, by=busy, source="manual")
        assert pick_substitute(absent, *period) == free_b

    def test_create_absence_assigns_each_group_evenly(self, period):
        absent = make_educator()
        g1 = make_group(educator=absent)
        g2 = make_group(educator=absent)
        a = make_educator(last_name="Adam")
        b = make_educator(last_name="Beta")

        absence, coverages = create_absence(absent, *period, by=absent)

        assert {c.group for c in coverages} == {g1, g2}
        assert {c.grantee for c in coverages} == {a, b}  # rovnomerne, nie obe jednému
        assert all(c.source == Coverage.Source.AUTO and c.absence == absence for c in coverages)
        assert AuditLog.objects.filter(action="absence_create").exists()

    def test_existing_coverage_is_respected(self, period):
        absent = make_educator()
        group = make_group(educator=absent)
        chosen = make_educator()
        make_educator()
        create_coverage(group, chosen, *period, by=absent, source="manual")
        _, coverages = create_absence(absent, *period, by=absent)
        assert coverages == []

    def test_no_chaining_absent_educator_is_never_picked(self, period):
        absent = make_educator()
        make_group(educator=absent)
        other_absent = make_educator()
        Absence.objects.create(educator=other_absent, start=period[0], end=period[1])
        free = make_educator()
        _, coverages = create_absence(absent, *period, by=absent)
        assert [c.grantee for c in coverages] == [free]

    def test_reassign_by_staffroom(self, period):
        absent = make_educator()
        make_group(educator=absent)
        make_educator()
        new = make_educator()
        _, (coverage,) = create_absence(absent, *period, by=absent)
        staff = make_user(User.Role.STAFFROOM)
        reassign_coverage(coverage, new, by=staff, acting_educator=make_educator())
        coverage.refresh_from_db()
        assert coverage.grantee == new
        assert AuditLog.objects.filter(action="coverage_reassign").exists()


class TestViews:
    def test_educator_reports_absence(self, client):
        absent = make_educator()
        make_group(educator=absent)
        make_educator()
        client.force_login(absent)
        now = timezone.localtime()
        response = client.post(
            reverse("educator:absence_new"),
            {
                "start": now.strftime("%Y-%m-%dT%H:%M"),
                "end": (now + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M"),
                "note": "lekár",
            },
        )
        assert response.status_code == 302
        assert Coverage.objects.filter(source=Coverage.Source.AUTO).count() == 1

    def test_educator_picks_substitute_from_any_group(self, client):
        me = make_educator()
        group = make_group(educator=me)
        other = make_educator()
        make_group(educator=other)
        client.force_login(me)
        now = timezone.localtime()
        response = client.post(
            reverse("educator:coverage_new"),
            {
                "group": group.pk,
                "grantee": other.pk,
                "valid_from": now.strftime("%Y-%m-%dT%H:%M"),
                "valid_to": (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
            },
        )
        assert response.status_code == 302
        assert Coverage.objects.get().grantee == other

    def test_educator_cannot_assign_foreign_group(self, client):
        me = make_educator()
        foreign_group = make_group()
        client.force_login(me)
        now = timezone.localtime()
        response = client.post(
            reverse("educator:coverage_new"),
            {
                "group": foreign_group.pk,
                "grantee": make_educator().pk,
                "valid_from": now.strftime("%Y-%m-%dT%H:%M"),
                "valid_to": (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
            },
        )
        assert response.status_code == 200  # formulár ponúka len vlastné skupiny
        assert not Coverage.objects.exists()

    def test_preferred_substitutes_saved_in_order(self, client):
        me = make_educator()
        a, b = make_educator(), make_educator()
        client.force_login(me)
        client.post(reverse("educator:preferred"), {"pref1": b.pk, "pref2": a.pk, "pref3": ""})
        assert list(
            PreferredSubstitute.objects.filter(educator=me).values_list("substitute", flat=True)
        ) == [b.pk, a.pk]


class TestStaffroomViews:
    @pytest.fixture
    def staff_client(self, client):
        client.force_login(make_user(User.Role.STAFFROOM))
        session = client.session
        session["staffroom_educator_id"] = make_educator(last_name="Zborovňový").pk
        session["staffroom_last_seen"] = 9e12
        session.save()
        return client

    def test_staffroom_reports_absence_and_triggers_auto_assignment(self, staff_client):
        absent = make_educator()
        make_group(educator=absent)
        now = timezone.localtime()
        response = staff_client.post(
            reverse("staffroom:absence_new"),
            {
                "educator": absent.pk,
                "start": now.strftime("%Y-%m-%dT%H:%M"),
                "end": (now + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
                "note": "",
            },
        )
        assert response.status_code == 302
        coverage = Coverage.objects.get()
        assert coverage.source == Coverage.Source.AUTO
        log = AuditLog.objects.get(action="absence_create")
        assert "Zborovňový" in str(log.acting_educator)

    def test_staffroom_reassigns_coverage(self, staff_client, period):
        group = make_group()
        first = make_educator()
        second = make_educator()
        coverage = create_coverage(group, first, *period, by=group.educator, source="manual")
        assert staff_client.get(reverse("staffroom:coverages")).status_code == 200

        staff_client.post(
            reverse("staffroom:coverages"), {"coverage": coverage.pk, "grantee": second.pk}
        )

        coverage.refresh_from_db()
        assert coverage.grantee == second
        assert coverage.source == Coverage.Source.STAFFROOM

    def test_reassign_to_absent_educator_is_refused(self, staff_client, period):
        group = make_group()
        coverage = create_coverage(
            group, make_educator(), *period, by=group.educator, source="manual"
        )
        absent = make_educator()
        Absence.objects.create(educator=absent, start=period[0], end=period[1])
        staff_client.post(
            reverse("staffroom:coverages"), {"coverage": coverage.pk, "grantee": absent.pk}
        )
        coverage.refresh_from_db()
        assert coverage.grantee != absent
