from django.conf import settings

from .staffroom import get_acting_educator, is_staffroom_account


def staffroom(request) -> dict:
    """V zborovni dá šablónam meno vybraného vychovávateľa a čas auto-zamknutia."""
    if not is_staffroom_account(request.user):
        return {}
    return {
        "acting_educator": get_acting_educator(request),
        "staffroom_lock_seconds": settings.STAFFROOM_LOCK_MINUTES * 60,
    }
