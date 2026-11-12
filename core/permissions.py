"""Všetky pravidlá oprávnení na jednom mieste.

Views sa pýtajú len týchto funkcií, nikdy nekontrolujú roly samy.
"""

from collections.abc import Callable
from datetime import datetime
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import Absence, Coverage, Group, Student, User

# Role, ktoré smú meniť stav ľubovoľného žiaka (zborovňa so záznamom v AuditLog)
ALL_GROUPS_ROLES = {User.Role.STAFFROOM, User.Role.ADMIN}
# Role, ktoré vidia zoznam všetkých žiakov (aspoň na čítanie)
VIEW_ALL_ROLES = {User.Role.EDUCATOR, User.Role.GATEKEEPER, User.Role.STAFFROOM, User.Role.ADMIN}


def is_absent(user: User, at: datetime | None = None) -> bool:
    at = at or timezone.now()
    return Absence.objects.filter(educator=user, start__lte=at, end__gt=at).exists()


def managed_groups(user: User, at: datetime | None = None) -> QuerySet[Group]:
    """Skupiny, za ktoré smie používateľ konať v čase `at`.

    Vychovávateľ: vlastné skupiny + skupiny, ktoré práve supluje.
    Suplovanie neplatí, kým je zástup sám neprítomný (žiadne reťazenie).
    """
    at = at or timezone.now()
    if user.is_superuser or user.role in ALL_GROUPS_ROLES:
        return Group.objects.all()
    if user.role != User.Role.EDUCATOR:
        return Group.objects.none()

    condition = Q(educator=user)
    if not is_absent(user, at):
        covered = Coverage.objects.active_at(at).filter(grantee=user).values("group_id")
        condition |= Q(pk__in=covered)
    return Group.objects.filter(condition).distinct()


def can_manage_group(user: User, group: Group, at: datetime | None = None) -> bool:
    return managed_groups(user, at).filter(pk=group.pk).exists()


def can_manage_student(user: User, student: Student, at: datetime | None = None) -> bool:
    return managed_groups(user, at).filter(pk=student.group_id).exists()


def can_view_all_students(user: User) -> bool:
    return user.is_superuser or user.role in VIEW_ALL_ROLES


def role_required(*roles: str) -> Callable:
    """Dekorátor: prihlásený používateľ s jednou z rolí, inak 403."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
