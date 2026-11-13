"""Biznis logika prítomnosti. Jediné miesto, kde vzniká StatusEvent."""

from dataclasses import dataclass
from datetime import datetime, time

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef, Q, QuerySet, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import Group, Student, User
from passes.models import HomeDeparture, Pass

from .models import AttendanceCheck, AttendanceEntry, StatusEvent

S = StatusEvent.Status


def change_status(
    student: Student,
    status: str,
    *,
    by: User | None,
    source: str,
    reason: str = "",
    pass_obj: Pass | None = None,
    home_departure: HomeDeparture | None = None,
    acting_educator: User | None = None,
) -> StatusEvent:
    """Zmení stav žiaka zapísaním nového StatusEvent (stav sa nikdy neprepisuje)."""
    if status not in S.values:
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


def set_home(
    student: Student,
    *,
    by: User,
    source: str,
    reason: str = "",
    acting_educator: User | None = None,
) -> StatusEvent:
    """Vychovávateľ alebo zborovňa nastaví žiakovi stav „doma"."""
    return change_status(
        student, S.HOME, by=by, source=source, reason=reason, acting_educator=acting_educator
    )


# ---------- dotazy ----------


def students_with_status() -> QuerySet[Student]:
    """Žiaci s pripojeným aktuálnym stavom (jeden SQL dotaz namiesto dotazu na každého žiaka)."""
    last = StatusEvent.objects.filter(student=OuterRef("pk")).order_by("-created_at", "-id")
    return Student.objects.select_related("user", "group", "room").annotate(
        status_value=Coalesce(Subquery(last.values("status")[:1]), Value(S.IN_DORM)),
        status_since=Subquery(last.values("created_at")[:1]),
        last_pass_id=Subquery(last.values("pass_obj")[:1]),
        status_reason=Subquery(last.values("reason")[:1]),
    )


def status_counts(students) -> dict[str, int]:
    """Počty žiakov podľa stavu; `students` musí byť z students_with_status()."""
    counts = {value: 0 for value in S.values}
    for student in students:
        counts[student.status_value] += 1
    return counts


def relevant_pass(student: Student, now: datetime | None = None) -> Pass | None:
    """Najbližšia schválená priepustka, ktorá ešte neskončila a začína najneskôr dnes."""
    now = now or timezone.now()
    end_of_day = timezone.make_aware(datetime.combine(timezone.localdate(now), time.max))
    return (
        Pass.objects.approved()
        .filter(student=student, valid_to__gte=now, valid_from__lte=end_of_day)
        .order_by("valid_from")
        .first()
    )


def open_home_departures(today) -> QuerySet[HomeDeparture]:
    """Nespracované odchody domov platné dnes.

    Bez dátumu návratu platí len v deň odchodu – starý zabudnutý odchod
    tak nikdy neprebije platnú priepustku.
    """
    return HomeDeparture.objects.filter(
        Q(return_date__isnull=True, leave_date=today)
        | Q(return_date__isnull=False, leave_date__lte=today, return_date__gte=today),
        status_events__isnull=True,
    )


def pending_home_departure(student: Student, now: datetime | None = None) -> HomeDeparture | None:
    """Nahlásený odchod domov na dnes, ktorý vrátnica ešte nespracovala."""
    today = timezone.localdate(now or timezone.now())
    return open_home_departures(today).filter(student=student).order_by("-leave_date").first()


# ---------- vrátnica ----------


@dataclass
class DepartureResult:
    event: StatusEvent
    not_yet_valid: bool = False  # priepustka ešte nezačala – len varovanie
    without_pass: bool = False  # odchod bez priepustky – len poznámka


def gate_departure(student: Student, *, by: User, now: datetime | None = None) -> DepartureResult:
    """Vrátnik stlačil „Odišiel". Nič sa neblokuje, len sa vráti varovanie."""
    now = now or timezone.now()

    last = student.last_event
    if last and last.status in (S.ON_PASS, S.HOME, S.LATE):
        # už je vonku (dvojklik, druhý počítač) – nezapisujeme duplicitu
        return DepartureResult(last)

    home = pending_home_departure(student, now)
    if home:
        event = change_status(
            student, S.HOME, by=by, source="gatekeeper", reason="Odchod domov", home_departure=home
        )
        return DepartureResult(event)

    pass_obj = relevant_pass(student, now)
    if pass_obj:
        not_yet_valid = pass_obj.valid_from > now
        reason = "Odišiel pred začiatkom platnosti" if not_yet_valid else pass_obj.destination
        event = change_status(
            student, S.ON_PASS, by=by, source="gatekeeper", reason=reason, pass_obj=pass_obj
        )
        return DepartureResult(event, not_yet_valid=not_yet_valid)

    event = change_status(student, S.ON_PASS, by=by, source="gatekeeper", reason="Bez priepustky")
    return DepartureResult(event, without_pass=True)


def gate_arrival(student: Student, *, by: User) -> StatusEvent | None:
    """Vrátnik stlačil „Prišiel". Návrat sa naviaže na priepustku, ktorej sa týkal."""
    last = student.last_event
    if last is None or last.status == S.IN_DORM:
        return last  # už je na internáte – nezapisujeme duplicitu
    return change_status(
        student,
        S.IN_DORM,
        by=by,
        source="gatekeeper",
        reason="Návrat",
        pass_obj=last.pass_obj if last else None,
    )


def detect_alerts(now: datetime | None = None) -> list[StatusEvent]:
    """Zapíše stavy `late` a `mismatch`. Spúšťa sa pri načítaní prezenčky.

    - late: žiak je na priepustke a jej čas „do" už uplynul,
    - mismatch: platná schválená priepustka, ktorú vrátnica ešte nezaznamenala,
      ale žiak je evidovaný na internáte,
    - mismatch sa zruší (späť na internát), keď priepustka vyprší nevyužitá.
    Funkcia je idempotentná: event zapíše len pri skutočnej zmene stavu.
    """
    now = now or timezone.now()
    created: list[StatusEvent] = []

    # priepustka, ktorú už spracoval človek (vrátnik, vychovávateľ...)
    handled = StatusEvent.objects.filter(pass_obj=OuterRef("pk")).exclude(source="system")
    unused_active = (
        Pass.objects.active_at(now).annotate(handled=Exists(handled)).filter(handled=False)
    )
    active_by_student = {p.student_id: p for p in unused_active}

    candidates = list(
        students_with_status().filter(status_value__in=[S.ON_PASS, S.IN_DORM, S.MISMATCH])
    )
    last_pass_ids = {s.last_pass_id for s in candidates if s.last_pass_id}
    expired_ids = set(
        Pass.objects.filter(pk__in=last_pass_ids, valid_to__lt=now).values_list("pk", flat=True)
    )

    for student in candidates:
        status = student.status_value
        if status == S.ON_PASS and student.last_pass_id in expired_ids:
            created.append(
                change_status(
                    student,
                    S.LATE,
                    by=None,
                    source="system",
                    reason="Priepustka vypršala",
                    pass_obj=Pass.objects.get(pk=student.last_pass_id),
                )
            )
        elif status == S.IN_DORM and student.pk in active_by_student:
            created.append(
                change_status(
                    student,
                    S.MISMATCH,
                    by=None,
                    source="system",
                    reason="Má platnú priepustku, ale je evidovaný na internáte",
                    pass_obj=active_by_student[student.pk],
                )
            )
        elif status == S.MISMATCH and student.last_pass_id in expired_ids:
            created.append(
                change_status(
                    student,
                    S.IN_DORM,
                    by=None,
                    source="system",
                    reason="Priepustka vypršala nevyužitá",
                )
            )
    return created


# ---------- večerná kontrola ----------


def prefill_check(group, now: datetime | None = None) -> list[dict]:
    """Riadky večernej kontroly. Doma a na priepustke sú predvyplnení a zamknutí.

    Ostatných vychovávateľ označí Prítomný / Chýba.
    """

    R = AttendanceEntry.Result
    now = now or timezone.now()
    students = list(
        students_with_status().filter(group=group).order_by("user__last_name", "user__first_name")
    )
    # platné priepustky, ktoré vrátnica ešte nespracovala (kto sa už vrátil, sem nepatrí)
    handled = StatusEvent.objects.filter(pass_obj=OuterRef("pk")).exclude(source="system")
    unused_active = {
        p.student_id: p
        for p in Pass.objects.active_at(now)
        .filter(student__group=group)
        .annotate(handled=Exists(handled))
        .filter(handled=False)
        .order_by("valid_from")
    }
    last_passes = Pass.objects.in_bulk([s.last_pass_id for s in students if s.last_pass_id])

    rows = []
    for s in students:
        row = {"student": s, "result": None, "pass_until": None, "reason": "", "locked": False}
        # odišiel bez priepustky – vychovávateľ ho označí a môže mu priepustku vytvoriť
        row["without_pass"] = s.status_value in (S.ON_PASS, S.LATE) and not s.last_pass_id
        pass_obj = None
        if s.status_value in (S.ON_PASS, S.LATE) and s.last_pass_id:
            pass_obj = last_passes.get(s.last_pass_id)
        elif s.status_value in (S.IN_DORM, S.MISMATCH):
            pass_obj = unused_active.get(s.pk)
        if s.status_value == S.HOME:
            row.update(result=R.HOME, reason=s.status_reason or "Doma", locked=True)
        elif pass_obj:
            reason = pass_obj.destination
            if s.status_value == S.LATE:
                reason += " – mešká"
            row.update(
                result=R.ON_PASS,
                pass_until=pass_obj.valid_to,
                reason=reason,
                locked=True,
            )
        rows.append(row)
    return rows


@transaction.atomic
def submit_check(group, day, results: dict[int, str], *, by: User, now: datetime | None = None):
    """Uloží snapshot večernej kontroly. Neskoršie zmeny priepustiek ho už neovplyvnia."""

    R = AttendanceEntry.Result
    if AttendanceCheck.objects.filter(group=group, date=day).exists():
        raise ValidationError("Večerná kontrola tejto skupiny už bola dnes odoslaná.")

    rows = prefill_check(group, now)
    entries = []
    for row in rows:
        student = row["student"]
        result = row["result"] if row["locked"] else results.get(student.pk)
        if result not in (R.values if row["locked"] else (R.PRESENT, R.ABSENT)):
            raise ValidationError(f"Označ, či je {student} prítomný alebo chýba.")
        entries.append(
            AttendanceEntry(
                student=student,
                student_name=str(student),
                result=result,
                pass_until=row["pass_until"],
                reason=row["reason"][:255],
            )
        )

    try:
        with transaction.atomic():
            check = AttendanceCheck.objects.create(group=group, date=day, submitted_by=by)
    except IntegrityError as exc:  # súbežné odoslanie z dvoch zariadení
        raise ValidationError("Večerná kontrola tejto skupiny už bola dnes odoslaná.") from exc
    for entry in entries:
        entry.check_obj = check
    AttendanceEntry.objects.bulk_create(entries)
    return check


def daily_summary(day) -> dict:
    """Súhrn večernej kontroly po skupinách pre zborovňu (zo snapshotov, nie zo živých dát)."""

    R = AttendanceEntry.Result
    checks = {
        c.group_id: c
        for c in AttendanceCheck.objects.filter(date=day)
        .select_related("submitted_by")
        .prefetch_related("entries")
    }
    keys = ("present", "home", "on_pass", "absent")
    total = {"total": 0, "submitted": 0, **{k: 0 for k in keys}}
    rows = []
    groups = Group.objects.select_related("educator").annotate(size=Count("students"))
    for group in groups.order_by("name"):
        check = checks.get(group.pk)
        row = {"group": group, "check": check, "submitted": check is not None}
        if check:
            results = [e.result for e in check.entries.all()]
            row["total"] = len(results)
            row.update({k: results.count(R(k)) for k in keys})
            total["submitted"] += 1
            for k in keys:
                total[k] += row[k]
        else:
            row["total"] = group.size
            row.update({k: None for k in keys})
        total["total"] += row["total"]
        rows.append(row)
    return {"rows": rows, "total": total}
