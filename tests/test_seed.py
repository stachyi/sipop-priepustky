import pytest
from django.core.management import CommandError, call_command

from accounts.models import Group, Student, User
from passes.models import Pass

pytestmark = pytest.mark.django_db


def _counts():
    return (
        User.objects.count(),
        Group.objects.count(),
        Student.objects.count(),
        Pass.objects.count(),
    )


def test_seed_demo_creates_expected_data():
    call_command("seed_demo", force=True, verbosity=0)

    assert Group.objects.count() == 3
    assert Student.objects.count() == 20
    assert User.objects.filter(role=User.Role.EDUCATOR).count() == 4
    assert User.objects.filter(role=User.Role.GATEKEEPER).count() == 1
    assert User.objects.filter(role=User.Role.STAFFROOM).count() == 1
    assert User.objects.filter(role=User.Role.ADMIN, is_superuser=True).count() == 1
    assert Pass.objects.filter(status=Pass.State.PENDING).exists()
    assert Pass.objects.filter(status=Pass.State.APPROVED).exists()
    # jeden vychovávateľ je bez skupiny (voľný zástup)
    assert User.objects.filter(role=User.Role.EDUCATOR, own_groups__isnull=True).count() == 1


def test_seed_demo_is_idempotent():
    call_command("seed_demo", force=True, verbosity=0)
    first = _counts()
    call_command("seed_demo", force=True, verbosity=0)
    assert _counts() == first


def test_seed_demo_users_can_log_in(client):
    call_command("seed_demo", force=True, verbosity=0)
    assert client.login(username="ziak01", password="demo1234")


def test_seed_demo_refuses_without_debug(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_demo", verbosity=0)
