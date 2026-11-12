"""Biznis logika prítomnosti. Jediné miesto, kde vzniká StatusEvent."""

from accounts.models import Student, User

from .models import StatusEvent


def change_status(
    student: Student,
    status: str,
    *,
    by: User | None,
    source: str,
    reason: str = "",
    pass_obj=None,
    home_departure=None,
    acting_educator: User | None = None,
) -> StatusEvent:
    """Zmení stav žiaka zapísaním nového StatusEvent (stav sa nikdy neprepisuje)."""
    if status not in StatusEvent.Status.values:
        raise ValueError(f"Neznámy stav: {status}")
    if source not in StatusEvent.Source.values:
        raise ValueError(f"Neznámy zdroj: {source}")
    return StatusEvent.objects.create(
        student=student,
        status=status,
        source=source,
        reason=reason[:255],
        pass_obj=pass_obj,
        home_departure=home_departure,
        created_by=by,
        acting_educator=acting_educator,
    )
