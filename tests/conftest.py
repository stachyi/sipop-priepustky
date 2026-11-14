import pytest

from accounts.models import User
from tests.factories import make_user


@pytest.fixture(autouse=True)
def _fast_passwords(settings):
    # rychle hashovanie hesiel v testoch
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _memory_cache(settings):
    # v testoch staci cache v pamati, vycistena pred kazdym testom (zamky po zlych heslach)
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    from django.core.cache import cache

    cache.clear()


@pytest.fixture
def staffroom_client(client):
    client.force_login(make_user(User.Role.STAFFROOM))
    return client
