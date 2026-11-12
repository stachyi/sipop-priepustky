from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from events.services import create_event, upcoming_for_student
from tests.factories import make_educator, make_group, make_student

pytestmark = pytest.mark.django_db


def _event(by, groups, title="Kolektívka", days=1):
    return create_event(
        by=by,
        kind=Event.Kind.COLLECTIVE,
        title=title,
        date=timezone.localdate() + timedelta(days=days),
        time=None,
        place="Klubovňa",
        description="",
        groups=groups,
    )


def test_student_sees_only_own_group_events():
    educator = make_educator()
    mine = make_group(educator=educator)
    other = make_group()
    student = make_student(group=mine)
    _event(educator, [mine], title="Naša")
    _event(other.educator, [other], title="Cudzia")
    _event(educator, [mine], title="Stará", days=-2)

    titles = [e.title for e in upcoming_for_student(student)]

    assert titles == ["Naša"]


def test_educator_cannot_create_for_foreign_group():
    educator = make_educator()
    with pytest.raises(PermissionDenied):
        _event(educator, [make_group()])


def test_educator_creates_event_via_form(client):
    educator = make_educator()
    group = make_group(educator=educator)
    client.force_login(educator)
    response = client.post(
        reverse("educator:events"),
        {
            "kind": "action",
            "title": "Výlet",
            "date": (timezone.localdate() + timedelta(days=3)).isoformat(),
            "time": "14:00",
            "place": "Vrátnica",
            "description": "",
            "groups": [group.pk],
        },
    )
    assert response.status_code == 302
    assert Event.objects.get().groups.get() == group


def test_student_home_and_events_page_show_events(client):
    educator = make_educator()
    group = make_group(educator=educator)
    student = make_student(group=group)
    _event(educator, [group], title="Upratovanie izieb")
    client.force_login(student.user)
    assert "Upratovanie izieb" in client.get(reverse("student:home")).content.decode()
    assert "Upratovanie izieb" in client.get(reverse("student:events")).content.decode()
