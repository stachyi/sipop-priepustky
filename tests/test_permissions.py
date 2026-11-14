from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Absence, Coverage, User
from attendance.models import StatusEvent
from core.permissions import can_manage_student, managed_groups
from passes.models import Pass
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db


class TestManagedGroups:
    def test_educator_manages_own_group_only(self):
        educator = make_educator()
        own = make_group(educator=educator)
        other = make_group()
        groups = managed_groups(educator)
        assert own in groups
        assert other not in groups

    def test_educator_manages_covered_group_during_coverage(self):
        educator = make_educator()
        other = make_group()
        now = timezone.now()
        Coverage.objects.create(
            grantee=educator,
            group=other,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=1),
            source=Coverage.Source.MANUAL,
        )
        assert other in managed_groups(educator)
        # po skonceni obdobia pristup zanikne
        assert other not in managed_groups(educator, at=now + timedelta(hours=2))

    def test_coverage_ignored_while_grantee_is_absent(self):
        educator = make_educator()
        other = make_group()
        now = timezone.now()
        Coverage.objects.create(
            grantee=educator,
            group=other,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=1),
            source=Coverage.Source.MANUAL,
        )
        Absence.objects.create(
            educator=educator, start=now - timedelta(hours=2), end=now + timedelta(hours=2)
        )
        assert other not in managed_groups(educator)

    @pytest.mark.parametrize("role", [User.Role.STAFFROOM, User.Role.ADMIN])
    def test_staffroom_and_admin_manage_everything(self, role):
        group = make_group()
        assert group in managed_groups(make_user(role))

    @pytest.mark.parametrize("role", [User.Role.STUDENT, User.Role.GATEKEEPER])
    def test_others_manage_nothing(self, role):
        make_group()
        assert not managed_groups(make_user(role)).exists()

    def test_can_manage_student(self):
        educator = make_educator()
        mine = make_student(group=make_group(educator=educator))
        foreign = make_student()
        assert can_manage_student(educator, mine)
        assert not can_manage_student(educator, foreign)


class TestHomeRedirect:
    @pytest.mark.parametrize(
        ("role", "url_name"),
        [
            (User.Role.EDUCATOR, "educator:overview"),
            (User.Role.GATEKEEPER, "gate:board"),
            (User.Role.STAFFROOM, "staffroom:select"),
        ],
    )
    def test_redirect_by_role(self, client, role, url_name):
        client.force_login(make_user(role))
        response = client.get(reverse("home"))
        assert response.status_code == 302
        assert response.url == reverse(url_name)

    def test_student_redirect(self, client):
        client.force_login(make_student().user)
        response = client.get(reverse("home"))
        assert response.url == reverse("student:home")

    def test_admin_redirects_to_admin_site(self, client):
        client.force_login(make_user(User.Role.ADMIN))
        assert client.get(reverse("home")).url == reverse("admin:index")

    def test_anonymous_goes_to_login(self, client):
        response = client.get(reverse("home"))
        assert response.status_code == 302
        assert reverse("login") in response.url

    def test_login_page_renders(self, client):
        response = client.get(reverse("login"))
        assert response.status_code == 200
        assert "Prihlásiť" in response.content.decode()

    def test_student_cannot_open_gate_board(self, client):
        client.force_login(make_student().user)
        assert client.get(reverse("gate:board")).status_code == 403


class TestStaffroomCannotUseEducatorActions:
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
