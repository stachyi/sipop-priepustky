"""Kazda adresa x kazda rola: cudzia rola dostane 403 alebo presmerovanie, nikdy 500."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import create_coverage
from core import urls as role_urls
from passes.forms import HomeDepartureForm, PassForm
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user, select_educator

pytestmark = pytest.mark.django_db

# ktore roly smu otvorit obrazovky daneho namespace
ALLOWED = {
    "student": {User.Role.STUDENT},
    "educator": {User.Role.EDUCATOR, User.Role.ADMIN},
    "gate": {User.Role.GATEKEEPER, User.Role.ADMIN},
    "staffroom": {User.Role.STAFFROOM, User.Role.ADMIN},
}
# suplovanie je osobne, ma ho len vychovavatel
EDUCATOR_ONLY = {"more", "coverage_new", "absence_new", "preferred", "coverage_cancel"}
OK = {200, 302, 405}  # 405 = adresa prijima len POST


@pytest.fixture
def world():
    group = make_group()
    student = make_student(group=group)
    pass_obj = create_pass(
        student, valid_from=at(16), valid_to=at(18), destination="Mesto", created_by=student.user
    )
    coverage = create_coverage(
        group, make_educator(), at(8), at(22), by=group.educator, source="manual"
    )
    users = {
        User.Role.STUDENT: student.user,
        User.Role.EDUCATOR: group.educator,
        User.Role.GATEKEEPER: make_user(User.Role.GATEKEEPER),
        User.Role.STAFFROOM: make_user(User.Role.STAFFROOM),
        User.Role.ADMIN: make_user(User.Role.ADMIN, is_staff=True, is_superuser=True),
    }
    pks = {"create_pass": student.pk, "set_home": student.pk, "depart": student.pk,
           "arrive": student.pk, "change_status": student.pk, "approve": pass_obj.pk,
           "reject": pass_obj.pk, "coverage_cancel": coverage.pk}  # fmt: skip
    return users, pks


def _routes():
    for namespace, patterns in (
        ("student", role_urls.student_patterns),
        ("educator", role_urls.educator_patterns),
        ("gate", role_urls.gate_patterns),
        ("staffroom", role_urls.staffroom_patterns),
    ):
        for pattern in patterns[0]:
            yield namespace, pattern.name


@pytest.mark.parametrize(("namespace", "name"), list(_routes()))
def test_get_as_every_role(client, world, namespace, name):
    users, pks = world
    url = reverse(f"{namespace}:{name}", args=[pks[name]] if name in pks else [])
    for role, user in users.items():
        client.force_login(user)
        status = client.get(url).status_code
        personal = namespace == "educator" and name in EDUCATOR_ONLY
        allowed = role in ALLOWED[namespace] and not (personal and role != User.Role.EDUCATOR)
        if allowed:
            assert status in OK, f"{role} GET {url} -> {status}"
        else:
            # adresy len pre POST odmietnu GET este pred kontrolou roly
            assert status in (403, 405), f"{role} GET {url} -> {status} (čakal som 403)"


@pytest.mark.parametrize(("namespace", "name"), list(_routes()))
def test_empty_post_as_every_role_never_crashes(client, world, namespace, name):
    users, pks = world
    url = reverse(f"{namespace}:{name}", args=[pks[name]] if name in pks else [])
    for role, user in users.items():
        client.force_login(user)
        status = client.post(url).status_code
        assert status in OK | {403, 404}, f"{role} POST {url} -> {status}"
        if role not in ALLOWED[namespace]:
            assert status == 403, f"{role} POST {url} -> {status} (čakal som 403)"


@pytest.mark.parametrize("path", ["/ziak/", "/vychovavatel/", "/vratnica/", "/zborovna/suhrn/"])
def test_anonymous_is_sent_to_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


class TestBadInputNever500:
    def test_staffroom_select_with_garbage_id(self, staffroom_client):
        response = staffroom_client.post(reverse("staffroom:select"), {"educator": "abc"})
        assert response.status_code == 200
        assert "Vyberte svoje meno" in response.content.decode()

    def test_staffroom_reassign_with_garbage_id(self, staffroom_client):
        educator = make_educator()
        select_educator(staffroom_client, educator)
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
