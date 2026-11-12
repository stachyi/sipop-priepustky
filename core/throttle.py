"""Jednoduché obmedzenie pokusov (heslo, PIN) cez cache Djanga – bez ďalšej knižnice."""

from django.core.cache import cache

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60


def _key(scope: str, ident: str) -> str:
    return f"throttle:{scope}:{ident.lower()}"


def is_locked(scope: str, ident: str) -> bool:
    return cache.get(_key(scope, ident), 0) >= MAX_FAILURES


def register_failure(scope: str, ident: str) -> None:
    key = _key(scope, ident)
    cache.add(key, 0, LOCK_SECONDS)
    try:
        cache.incr(key)
    except ValueError:  # kľúč medzitým vypršal
        cache.set(key, 1, LOCK_SECONDS)


def reset(scope: str, ident: str) -> None:
    cache.delete(_key(scope, ident))
