import pytest


@pytest.fixture(autouse=True)
def _fast_passwords(settings):
    # Rýchle hashovanie hesiel v testoch
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _memory_cache(settings):
    # V produkcii je cache v databáze (spoločná pre procesy gunicornu); v testoch stačí pamäť,
    # vyčistená pred každým testom, aby si testy neprenášali zámky po zlých heslách.
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    from django.core.cache import cache

    cache.clear()
