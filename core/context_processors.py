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


def notifications(request) -> dict:
    """Počet neprečítaných upozornení a verejný VAPID kľúč pre Web Push."""
    if not request.user.is_authenticated:
        return {}
    return {
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
        "vapid_public_key": settings.VAPID_PUBLIC_KEY,
    }


ROLE_LAYOUTS = {
    "student": "layouts/student.html",
    "educator": "layouts/educator.html",
}


def role_layout(request) -> dict:
    """Rozloženie stránky podľa roly – pre spoločné stránky (napr. Upozornenia)."""
    role = getattr(request.user, "role", "")
    return {"role_layout": ROLE_LAYOUTS.get(role, "layouts/desk.html")}
