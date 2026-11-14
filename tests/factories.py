"""Pomocne funkcie na testovacie data (namiesto Factory Boy)."""

from datetime import datetime, timedelta
from itertools import count

from django.urls import reverse
from django.utils import timezone

from accounts.models import Group, Room, Student, User

_seq = count(1)


def make_user(role: str = User.Role.STUDENT, **kwargs) -> User:
    n = next(_seq)
    kwargs.setdefault("username", f"{role}{n}")
    kwargs.setdefault("first_name", f"Meno{n}")
    kwargs.setdefault("last_name", f"Priezvisko{n}")
    kwargs.setdefault("email", f"{kwargs['username']}@example.com")
    user = User(role=role, **kwargs)
    user.set_password("heslo-123")
    user.save()
    return user


def make_educator(**kwargs) -> User:
    return make_user(User.Role.EDUCATOR, **kwargs)


def make_group(name: str | None = None, educator: User | None = None) -> Group:
    return Group.objects.create(
        name=name or f"Skupina {next(_seq)}",
        educator=educator or make_educator(),
    )


def make_student(group: Group | None = None, room: Room | None = None, **user_kwargs) -> Student:
    user = make_user(User.Role.STUDENT, **user_kwargs)
    return Student.objects.create(user=user, group=group or make_group(), room=room)


def at(hour: int, minute: int = 0, days: int = 0) -> datetime:
    """Dnesny datum posunuty o `days` dni, s danou hodinou."""
    today = timezone.localdate() + timedelta(days=days)
    return timezone.make_aware(datetime(today.year, today.month, today.day, hour, minute))


def select_educator(client, educator: User, pin: str = ""):
    return client.post(reverse("staffroom:select"), {"educator": educator.pk, "pin": pin})
