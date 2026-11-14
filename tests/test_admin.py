import pytest
from django.contrib import admin
from django.core.management import call_command
from django.urls import reverse

from accounts.models import User
from attendance.models import AttendanceCheck, StatusEvent
from tests.factories import make_student, make_user

pytestmark = pytest.mark.django_db

ADMIN_PAGES = [
    "accounts/user",
    "accounts/group",
    "accounts/room",
    "accounts/student",
    "accounts/coverage",
    "accounts/absence",
    "accounts/preferredsubstitute",
    "passes/pass",
    "passes/homedeparture",
    "attendance/statusevent",
    "attendance/attendancecheck",
    "events/event",
    "notifications/notification",
    "notifications/pushsubscription",
    "core/auditlog",
]


@pytest.mark.parametrize("page", ADMIN_PAGES)
def test_admin_changelist_loads(admin_client, page):
    response = admin_client.get(f"/admin/{page}/")
    assert response.status_code == 200


def test_no_missing_migrations():
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


def test_admin_set_home_source_is_staffroom_like(client):
    admin = make_user(User.Role.ADMIN)
    student = make_student()
    client.force_login(admin)
    client.post(reverse("educator:set_home", args=[student.pk]), {"reason": ""})
    assert student.last_event.source == StatusEvent.Source.STAFFROOM


def test_evening_check_is_read_only_in_admin(rf):
    request = rf.get("/")
    request.user = make_user(User.Role.ADMIN, is_staff=True, is_superuser=True)
    model_admin = admin.site._registry[AttendanceCheck]
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_delete_permission(request)
