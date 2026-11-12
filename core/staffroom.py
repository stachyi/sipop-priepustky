"""Zborovňa: spoločný účet, výber vychovávateľa, auto-zamknutie a akcie so záznamom v AuditLog."""

import time
from datetime import datetime
from functools import wraps

from django.conf import settings
from django.db import transaction
from django.shortcuts import redirect

from accounts.models import Student, User
from attendance.models import StatusEvent
from attendance.services import change_status, set_home
from passes.services import create_pass

from .audit import log_action
from .permissions import role_required

SESSION_EDUCATOR = "staffroom_educator_id"
SESSION_LAST_SEEN = "staffroom_last_seen"
STAFFROOM_ROLES = (User.Role.STAFFROOM, User.Role.ADMIN)


def is_staffroom_account(user) -> bool:
    return user.is_authenticated and user.role in STAFFROOM_ROLES


def select_educator(request, educator: User, pin: str) -> bool:
    """Vyberie vychovávateľa, ak sedí PIN (keď ho má nastavený)."""
    if educator.role != User.Role.EDUCATOR or not educator.check_staffroom_pin(pin):
        return False
    request.session[SESSION_EDUCATOR] = educator.pk
    request.session[SESSION_LAST_SEEN] = time.time()
    return True


def lock(request) -> None:
    request.session.pop(SESSION_EDUCATOR, None)
    request.session.pop(SESSION_LAST_SEEN, None)


def get_acting_educator(request) -> User | None:
    educator_id = request.session.get(SESSION_EDUCATOR)
    if not educator_id:
        return None
    return User.objects.filter(pk=educator_id, role=User.Role.EDUCATOR).first()


class StaffroomLockMiddleware:
    """Po nečinnosti dlhšej ako STAFFROOM_LOCK_MINUTES zruší výber vychovávateľa."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_staffroom_account(request.user) and SESSION_EDUCATOR in request.session:
            last_seen = request.session.get(SESSION_LAST_SEEN, 0)
            if time.time() - last_seen > settings.STAFFROOM_LOCK_MINUTES * 60:
                lock(request)
            else:
                request.session[SESSION_LAST_SEEN] = time.time()
        return self.get_response(request)


def staffroom_required(view):
    """Účet zborovne s vybraným vychovávateľom. Vybraný je v `request.acting_educator`."""

    @role_required(*STAFFROOM_ROLES)
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        educator = get_acting_educator(request)
        if educator is None:
            return redirect("staffroom:select")
        request.acting_educator = educator
        return view(request, *args, **kwargs)

    return wrapper


# ---------- akcie zborovne (vždy so záznamom v AuditLog) ----------


@transaction.atomic
def staffroom_set_home(
    student: Student, *, by: User, acting_educator: User, reason: str = ""
) -> StatusEvent:
    event = set_home(
        student, by=by, source="staffroom", reason=reason, acting_educator=acting_educator
    )
    log_action(
        by,
        "status_home",
        str(student),
        acting_educator=acting_educator,
        details={"student_id": student.pk, "reason": reason},
    )
    return event


@transaction.atomic
def staffroom_set_pass(
    student: Student,
    *,
    valid_from: datetime,
    valid_to: datetime,
    reason: str,
    by: User,
    acting_educator: User,
) -> StatusEvent:
    """Priepustka zadaná zborovňou (s časom „do kedy“ a dôvodom) – žiak je hneď na priepustke."""
    pass_obj = create_pass(
        student, valid_from=valid_from, valid_to=valid_to, destination=reason, created_by=by
    )
    event = change_status(
        student,
        StatusEvent.Status.ON_PASS,
        by=by,
        source="staffroom",
        reason=reason,
        pass_obj=pass_obj,
        acting_educator=acting_educator,
    )
    log_action(
        by,
        "status_pass",
        str(student),
        acting_educator=acting_educator,
        details={
            "student_id": student.pk,
            "pass_id": pass_obj.pk,
            "valid_to": valid_to.isoformat(),
            "reason": reason,
        },
    )
    return event
