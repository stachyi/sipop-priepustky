import pytest
from django.urls import reverse

from attendance.models import StatusEvent
from passes.models import Pass
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup():
    educator = make_educator()
    group = make_group(educator=educator)
    student = make_student(group=group, first_name="Ján", last_name="Môj")
    foreign = make_student(first_name="Cudzí", last_name="Žiak")
    return educator, group, student, foreign


def _pending(student):
    return create_pass(
        student, valid_from=at(16), valid_to=at(17), destination="Obchod", created_by=student.user
    )


class TestOverview:
    def test_shows_own_group_with_requests(self, client, setup):
        educator, group, student, _ = setup
        _pending(student)
        client.force_login(educator)
        html = client.get(reverse("educator:overview")).content.decode()
        assert group.name in html
        assert "Môj Ján" in html
        assert "Schváliť" in html

    def test_foreign_group_is_read_only(self, client, setup):
        educator, _, _, foreign = setup
        _pending(foreign)
        client.force_login(educator)
        html = client.get(
            reverse("educator:overview"), {"group": foreign.group_id}
        ).content.decode()
        assert "Žiak Cudzí" in html
        assert "Schváliť" not in html
        assert "len na čítanie" in html


class TestDecisions:
    def test_approve_own_group_via_htmx(self, client, setup):
        educator, _, student, _ = setup
        p = _pending(student)
        client.force_login(educator)
        response = client.post(
            reverse("educator:approve", args=[p.pk]), {"reason": ""}, HTTP_HX_REQUEST="true"
        )
        assert response.status_code == 200
        assert "educator/_request.html" in [t.name for t in response.templates]
        p.refresh_from_db()
        assert p.status == Pass.State.APPROVED

    def test_reject_saves_reason(self, client, setup):
        educator, _, student, _ = setup
        p = _pending(student)
        client.force_login(educator)
        client.post(reverse("educator:reject", args=[p.pk]), {"reason": "Nie dnes"})
        p.refresh_from_db()
        assert p.status == Pass.State.REJECTED
        assert p.decision_reason == "Nie dnes"

    def test_cannot_approve_foreign_group(self, client, setup):
        educator, _, _, foreign = setup
        p = _pending(foreign)
        client.force_login(educator)
        response = client.post(reverse("educator:approve", args=[p.pk]))
        assert response.status_code == 403
        p.refresh_from_db()
        assert p.status == Pass.State.PENDING

    def test_approve_requires_post(self, client, setup):
        educator, _, student, _ = setup
        p = _pending(student)
        client.force_login(educator)
        assert client.get(reverse("educator:approve", args=[p.pk])).status_code == 405


class TestStudentActions:
    def test_create_pass_for_student_is_approved(self, client, setup):
        educator, _, student, _ = setup
        client.force_login(educator)
        response = client.post(
            reverse("educator:create_pass", args=[student.pk]),
            {
                "day": at(16).date().isoformat(),
                "time_from": "16:00",
                "time_to": "17:00",
                "destination": "Lekár",
            },
        )
        assert response.status_code == 302
        assert Pass.objects.get().status == Pass.State.APPROVED

    def test_set_home_creates_status_event(self, client, setup):
        educator, _, student, _ = setup
        client.force_login(educator)
        client.post(reverse("educator:set_home", args=[student.pk]), {"reason": "choroba"})
        assert student.current_status == StatusEvent.Status.HOME
        event = student.last_event
        assert event.created_by == educator
        assert event.source == StatusEvent.Source.EDUCATOR

    def test_cannot_set_home_for_foreign_student(self, client, setup):
        educator, _, _, foreign = setup
        client.force_login(educator)
        response = client.post(reverse("educator:set_home", args=[foreign.pk]))
        assert response.status_code == 403
        assert foreign.current_status == StatusEvent.Status.IN_DORM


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
