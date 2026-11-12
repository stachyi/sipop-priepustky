import pytest


@pytest.fixture(autouse=True)
def _fast_passwords(settings):
    # Rýchle hashovanie hesiel v testoch
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
