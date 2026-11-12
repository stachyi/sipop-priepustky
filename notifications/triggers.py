"""Kedy a komu sa posiela upozornenie. Volá sa po uložení zmien (transaction.on_commit)."""

from django.urls import reverse
from django.utils import timezone

from accounts.models import Coverage, User

from .services import notify


def _when(pass_obj) -> str:
    start = timezone.localtime(pass_obj.valid_from)
    end = timezone.localtime(pass_obj.valid_to)
    return f"{start:%d.%m.} {start:%H:%M}–{end:%H:%M}"


def pass_requested(pass_obj) -> None:
    """Nová žiadosť o priepustku → vychovávateľ skupiny a aktuálne zástupy."""
    group = pass_obj.student.group
    grantee_ids = (
        Coverage.objects.active_at(timezone.now()).filter(group=group).values("grantee_id")
    )
    recipients = User.objects.filter(pk=group.educator_id) | User.objects.filter(pk__in=grantee_ids)
    url = f"{reverse('educator:overview')}?group={group.pk}"
    for user in recipients.distinct():
        notify(
            user,
            "Nová žiadosť o priepustku",
            f"{pass_obj.student}: {pass_obj.destination}, {_when(pass_obj)}",
            url,
        )


def pass_decided(pass_obj) -> None:
    """Schválená/zamietnutá priepustka → žiak."""
    approved = pass_obj.status == pass_obj.State.APPROVED
    title = "Priepustka schválená" if approved else "Priepustka zamietnutá"
    body = f"{pass_obj.destination}, {_when(pass_obj)}"
    if pass_obj.decision_reason:
        body += f". Dôvod: {pass_obj.decision_reason}"
    notify(pass_obj.student.user, title, body, reverse("student:passes"))


def coverage_assigned(coverage) -> None:
    """Pridelený zástup → zástup aj vychovávateľ skupiny (chýbajúci)."""
    until = timezone.localtime(coverage.valid_to).strftime("%d.%m. %H:%M")
    notify(
        coverage.grantee,
        f"Supluješ skupinu {coverage.group}",
        f"Za {coverage.group.educator} do {until}.",
        f"{reverse('educator:overview')}?group={coverage.group_id}",
    )
    notify(
        coverage.group.educator,
        f"Zástup pre {coverage.group}",
        f"Za teba supluje {coverage.grantee} do {until}.",
        reverse("educator:more"),
    )


def event_created(event) -> None:
    """Nová kolektívka/akcia → žiaci skupín."""
    when = event.date.strftime("%d.%m.")
    if event.time:
        when += f" o {event.time:%H:%M}"
    users = User.objects.filter(student__group__in=event.groups.all()).distinct()
    for user in users:
        notify(
            user,
            f"{event.get_kind_display()}: {event.title}",
            f"{when}{', ' + event.place if event.place else ''}",
            reverse("student:events"),
        )
