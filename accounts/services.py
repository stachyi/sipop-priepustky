"""Suplovanie: manuálny zástup, neprítomnosť a automatické pridelenie zástupu."""

from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from core.audit import log_action

from .models import Absence, Coverage, Group, PreferredSubstitute, User


def _notify(func_name: str, *args) -> None:
    from notifications import triggers

    getattr(triggers, func_name)(*args)


def is_available(educator: User, start: datetime, end: datetime) -> bool:
    """Vychovávateľ môže suplovať, len ak v danom období sám nechýba."""
    return not Absence.objects.filter(educator=educator).overlapping(start, end).exists()


def _fmt(moment: datetime) -> str:
    return timezone.localtime(moment).strftime("%d.%m. %H:%M")


@transaction.atomic
def create_coverage(
    group: Group,
    grantee: User,
    valid_from: datetime,
    valid_to: datetime,
    *,
    by: User,
    source: str,
    absence: Absence | None = None,
    acting_educator: User | None = None,
) -> Coverage:
    """Pridelí zástup pre skupinu na obdobie od–do (zástup môže byť z ľubovoľnej skupiny)."""
    if grantee.role != User.Role.EDUCATOR:
        raise ValidationError("Zástupom môže byť len vychovávateľ.")
    if grantee.pk == group.educator_id:
        raise ValidationError("Vychovávateľ nemôže suplovať vlastnú skupinu.")
    if valid_to <= valid_from:
        raise ValidationError("Koniec suplovania musí byť po jeho začiatku.")
    if not is_available(grantee, valid_from, valid_to):
        raise ValidationError(f"{grantee} je v tom čase sám neprítomný.")

    coverage = Coverage.objects.create(
        group=group,
        grantee=grantee,
        valid_from=valid_from,
        valid_to=valid_to,
        source=source,
        absence=absence,
        created_by=by,
    )
    log_action(
        by,
        "coverage_create",
        str(coverage),
        acting_educator=acting_educator,
        details={
            "coverage_id": coverage.pk,
            "source": source,
            "from": _fmt(valid_from),
            "to": _fmt(valid_to),
        },
    )
    transaction.on_commit(lambda: _notify("coverage_assigned", coverage))
    return coverage


def pick_substitute(educator: User, start: datetime, end: datetime) -> User | None:
    """Vyberie zástup: prvý dostupný preferovaný, inak najmenej vyťažený (pri zhode abecedne)."""
    for pref in PreferredSubstitute.objects.filter(educator=educator).select_related("substitute"):
        candidate = pref.substitute
        if (
            candidate.is_active
            and candidate.role == User.Role.EDUCATOR
            and is_available(candidate, start, end)
        ):
            return candidate

    absent_ids = Absence.objects.overlapping(start, end).values("educator_id")
    return (
        User.objects.filter(role=User.Role.EDUCATOR, is_active=True)
        .exclude(pk=educator.pk)
        .exclude(pk__in=absent_ids)
        .annotate(
            load=Count(
                "coverages",
                filter=Q(coverages__valid_from__lt=end, coverages__valid_to__gt=start),
            )
        )
        .order_by("load", "last_name", "first_name")
        .first()
    )


def _fully_covered(group: Group, start: datetime, end: datetime) -> bool:
    """Má skupina zástup na CELÉ obdobie, ktorý v tom čase sám nechýba?

    Čiastočné suplovanie alebo zástup, ktorý je sám neprítomný, sa nepočíta.
    """
    spanning = Coverage.objects.filter(group=group, valid_from__lte=start, valid_to__gte=end)
    return any(is_available(c.grantee, start, end) for c in spanning.select_related("grantee"))


@transaction.atomic
def create_absence(
    educator: User,
    start: datetime,
    end: datetime,
    *,
    by: User,
    note: str = "",
    acting_educator: User | None = None,
) -> tuple[Absence, list[Coverage]]:
    """Zapíše neprítomnosť a skupinám bez zástupu automaticky pridelí zástup."""
    if end <= start:
        raise ValidationError("Koniec neprítomnosti musí byť po jej začiatku.")
    absence = Absence.objects.create(
        educator=educator, start=start, end=end, note=note, created_by=by
    )
    log_action(
        by,
        "absence_create",
        f"{educator} chýba",
        acting_educator=acting_educator,
        details={"absence_id": absence.pk, "from": _fmt(start), "to": _fmt(end)},
    )

    created: list[Coverage] = []
    for group in educator.own_groups.all():
        if _fully_covered(group, start, end):
            continue
        substitute = pick_substitute(educator, start, end)
        if substitute is None:
            continue  # nikto nie je voľný – zborovňa pridelí ručne
        created.append(
            create_coverage(
                group,
                substitute,
                start,
                end,
                by=by,
                source=Coverage.Source.AUTO,
                absence=absence,
                acting_educator=acting_educator,
            )
        )
    return absence, created


@transaction.atomic
def reassign_coverage(
    coverage: Coverage, grantee: User, *, by: User, acting_educator: User | None = None
) -> Coverage:
    """Zborovňa/admin zmení pridelený zástup."""
    if grantee.pk == coverage.group.educator_id or grantee.role != User.Role.EDUCATOR:
        raise ValidationError("Tento vychovávateľ nemôže suplovať túto skupinu.")
    if not is_available(grantee, coverage.valid_from, coverage.valid_to):
        raise ValidationError(f"{grantee} je v tom čase sám neprítomný.")
    old = coverage.grantee
    coverage.grantee = grantee
    coverage.source = Coverage.Source.STAFFROOM
    coverage.save(update_fields=["grantee", "source"])
    log_action(
        by,
        "coverage_reassign",
        str(coverage),
        acting_educator=acting_educator,
        details={"coverage_id": coverage.pk, "old": str(old), "new": str(grantee)},
    )
    transaction.on_commit(lambda: _notify("coverage_assigned", coverage))
    return coverage


def save_preferred(educator: User, substitutes: list[User]) -> None:
    """Uloží poradie preferovaných zástupov (prázdne a duplicitné vynechá)."""
    PreferredSubstitute.objects.filter(educator=educator).delete()
    seen: set[int] = set()
    order = 1
    for sub in substitutes:
        if sub is None or sub.pk in seen or sub.pk == educator.pk:
            continue
        seen.add(sub.pk)
        PreferredSubstitute.objects.create(educator=educator, substitute=sub, order=order)
        order += 1


@transaction.atomic
def cancel_coverage(
    coverage: Coverage, *, by: User, acting_educator: User | None = None
) -> Coverage | None:
    """Zruší suplovanie. Prebiehajúce skončí teraz, plánované sa zmaže."""
    now = timezone.now()
    if coverage.valid_to <= now:
        # skončené suplovanie je história – „zrušením“ by sa mu spätne predĺžila platnosť
        raise ValidationError("Toto suplovanie už skončilo.")
    target = str(coverage)
    if coverage.valid_from > now:
        coverage.delete()
        result = None
    else:
        # DB vyžaduje do > od, preto aspoň o sekundu po začiatku
        coverage.valid_to = max(now, coverage.valid_from + timedelta(seconds=1))
        coverage.save(update_fields=["valid_to"])
        result = coverage
    log_action(by, "coverage_cancel", target, acting_educator=acting_educator)
    return result
