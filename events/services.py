"""Kolektívky a akcie."""

from datetime import date, time

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import Group, Student, User
from core.permissions import managed_groups

from .models import Event


@transaction.atomic
def create_event(
    *,
    by: User,
    kind: str,
    title: str,
    date: date,
    time: time | None,
    place: str,
    description: str,
    groups,
) -> Event:
    """Vytvorí kolektívku/akciu. Vychovávateľ len pre svoje alebo suplované skupiny."""
    allowed = managed_groups(by)
    group_list = list(groups)
    if not group_list or any(not allowed.filter(pk=g.pk).exists() for g in group_list):
        raise PermissionDenied("Kolektívku môžeš vytvoriť len pre svoje skupiny.")
    event = Event.objects.create(
        kind=kind,
        title=title,
        date=date,
        time=time,
        place=place,
        description=description,
        created_by=by,
    )
    event.groups.set(group_list)

    from notifications import triggers

    transaction.on_commit(lambda: triggers.event_created(event))
    return event


def upcoming_for_student(student: Student) -> QuerySet[Event]:
    return Event.objects.filter(groups=student.group, date__gte=timezone.localdate()).order_by(
        "date", "time"
    )


def upcoming_for_groups(groups: QuerySet[Group]) -> QuerySet[Event]:
    return (
        Event.objects.filter(groups__in=groups, date__gte=timezone.localdate())
        .distinct()
        .prefetch_related("groups")
        .order_by("date", "time")
    )
