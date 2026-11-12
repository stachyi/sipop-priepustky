"""Biznis logika priepustiek a odchodov domov."""

from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import Student, User

from .models import HomeDeparture, Pass

# Okná, kedy je priepustka potrebná. Mimo nich systém len upozorní, nikdy neblokuje.
PASS_WINDOWS = [(time(16, 0), time(18, 0)), (time(20, 0), time(23, 59, 59))]

# Kto vytvorením priepustky ju rovno aj schvaľuje
AUTO_APPROVE_ROLES = {User.Role.EDUCATOR, User.Role.STAFFROOM, User.Role.ADMIN}


def pass_end(day: date, time_from: time, time_to: time) -> datetime:
    """Koniec priepustky. Večerná priepustka (od 20:00) môže skončiť po polnoci,
    napr. 21:00–00:30 – vtedy „do" patrí na nasledujúci deň."""
    end_day = day
    if time_to <= time_from and time_from >= PASS_WINDOWS[1][0]:
        end_day = day + timedelta(days=1)
    return timezone.make_aware(datetime.combine(end_day, time_to))


def pass_outside_windows(valid_from: datetime, valid_to: datetime) -> bool:
    """True, ak sa interval priepustky neprekrýva so žiadnym oknom 16–18 / po 20:00."""
    start = timezone.localtime(valid_from)
    end = timezone.localtime(valid_to)
    day = start.date()
    while day <= end.date():
        for w_from, w_to in PASS_WINDOWS:
            w_start = timezone.make_aware(datetime.combine(day, w_from))
            w_end = timezone.make_aware(datetime.combine(day, w_to))
            if start < w_end and end > w_start:
                return False
        day += timedelta(days=1)
    return True


def _notify(func_name: str, *args) -> None:
    """Upozornenie sa pošle až po úspešnom uložení (on_commit). Import až tu kvôli cyklom."""
    from notifications import triggers

    transaction.on_commit(lambda: getattr(triggers, func_name)(*args))


@transaction.atomic
def create_pass(
    student: Student,
    *,
    valid_from: datetime,
    valid_to: datetime,
    destination: str,
    note: str = "",
    created_by: User,
) -> Pass:
    """Vytvorí priepustku. Od vychovávateľa/zborovne je rovno schválená."""
    if valid_to <= valid_from:
        raise ValidationError("Čas „do“ musí byť neskôr ako čas „od“.")
    pass_obj = Pass(
        student=student,
        valid_from=valid_from,
        valid_to=valid_to,
        destination=destination,
        note=note,
        created_by=created_by,
    )
    if created_by.role in AUTO_APPROVE_ROLES or created_by.is_superuser:
        pass_obj.status = Pass.State.APPROVED
        pass_obj.decided_by = created_by
        pass_obj.decided_at = timezone.now()
    pass_obj.save()
    if pass_obj.status == Pass.State.PENDING:
        _notify("pass_requested", pass_obj)
    return pass_obj


def _decide(pass_obj: Pass, status: str, by: User, reason: str) -> Pass:
    if pass_obj.status != Pass.State.PENDING:
        raise ValidationError("O tejto priepustke už bolo rozhodnuté.")
    pass_obj.status = status
    pass_obj.decided_by = by
    pass_obj.decided_at = timezone.now()
    pass_obj.decision_reason = reason[:255]
    pass_obj.save(update_fields=["status", "decided_by", "decided_at", "decision_reason"])
    _notify("pass_decided", pass_obj)
    return pass_obj


def approve_pass(pass_obj: Pass, *, by: User, reason: str = "") -> Pass:
    return _decide(pass_obj, Pass.State.APPROVED, by, reason)


def reject_pass(pass_obj: Pass, *, by: User, reason: str = "") -> Pass:
    return _decide(pass_obj, Pass.State.REJECTED, by, reason)


def report_home_departure(
    student: Student,
    *,
    leave_date: date,
    leave_time: time | None = None,
    return_date: date | None = None,
    return_time: time | None = None,
    note: str = "",
    created_by: User,
) -> HomeDeparture:
    """Žiak nahlási odchod domov. Neschvaľuje sa, vrátnik ho uvidí v prezenčke."""
    if return_date and return_date < leave_date:
        raise ValidationError("Dátum návratu nemôže byť pred dátumom odchodu.")
    return HomeDeparture.objects.create(
        student=student,
        leave_date=leave_date,
        leave_time=leave_time,
        return_date=return_date,
        return_time=return_time,
        note=note,
        created_by=created_by,
    )
