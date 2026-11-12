import pytest
from django.core.management import call_command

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
