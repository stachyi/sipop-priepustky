"""Prehľad vychovávateľa a prezenčka vrátnika."""

from datetime import datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Coverage, Group, Student, User
from core.permissions import managed_groups, role_required
from core.utils import int_or_none
from passes.models import HomeDeparture, Pass

from . import services
from .models import AttendanceCheck, StatusEvent

S = StatusEvent.Status
# Zborovňa koná len cez svoje obrazovky (výber vychovávateľa + AuditLog), nie tu.
STAFF = (User.Role.EDUCATOR, User.Role.ADMIN)
GATE = (User.Role.GATEKEEPER, User.Role.ADMIN)


# ---------- vychovávateľ ----------


def _selected_group(request, managed) -> Group | None:
    """Skupina z ?group=…; bez parametra (alebo s neplatným) prvá vlastná, inak prvá vôbec."""
    groups = Group.objects.select_related("educator")
    group_id = int_or_none(request.GET.get("group"))
    chosen = groups.filter(pk=group_id).first() if group_id else None
    return chosen or managed.select_related("educator").first() or groups.first()


def _hm(moment: datetime) -> str:
    return timezone.localtime(moment).strftime("%H:%M")


def _pass_info(students, now: datetime) -> dict[int, str]:
    """Krátky text do stĺpca „Priepustka“: „do 18:00, mesto“, „vypršala 18:00“…"""
    ids = [s.pk for s in students]
    last = Pass.objects.in_bulk([s.last_pass_id for s in students if s.last_pass_id])
    upcoming: dict[int, Pass] = {}
    for p in (
        Pass.objects.approved()
        .filter(student_id__in=ids, valid_to__gte=now, valid_from__lte=_today_bounds(now))
        .order_by("valid_from")
    ):
        upcoming.setdefault(p.student_id, p)

    info: dict[int, str] = {}
    for s in students:
        p = last.get(s.last_pass_id) if s.last_pass_id else None
        if s.status_value == S.ON_PASS and p:
            info[s.pk] = f"do {_hm(p.valid_to)}, {p.destination}"
        elif s.status_value == S.LATE and p:
            info[s.pk] = f"vypršala {_hm(p.valid_to)}"
        elif s.status_value == S.HOME:
            info[s.pk] = s.status_reason or "doma"
        elif s.pk in upcoming:
            u = upcoming[s.pk]
            info[s.pk] = f"{_hm(u.valid_from)}–{_hm(u.valid_to)}, {u.destination} (schválená)"
    return info


@role_required(*STAFF)
def overview(request):
    """Prehľad skupiny. Cudzie skupiny vidí vychovávateľ len na čítanie."""
    now = timezone.now()
    managed = managed_groups(request.user, now)
    group = _selected_group(request, managed)
    context = {"groups": Group.objects.select_related("educator"), "group": group}
    if group is None:
        return render(request, "educator/overview.html", context)

    can_manage = managed.filter(pk=group.pk).exists()
    students = list(
        services.students_with_status()
        .filter(group=group)
        .order_by("user__last_name", "user__first_name")
    )
    counts = services.status_counts(students)
    my_coverage = Coverage.objects.active_at(now).filter(grantee=request.user, group=group).first()
    covered_by = (
        Coverage.objects.active_at(now)
        .filter(group=group)
        .exclude(grantee=request.user)
        .select_related("grantee")
        .first()
        if group.educator_id == request.user.pk
        else None
    )
    context.update(
        can_manage=can_manage,
        managed_ids=set(managed.values_list("pk", flat=True)),
        students=students,
        pass_info=_pass_info(students, now),
        counts=counts,
        alerts=counts[S.LATE] + counts[S.MISMATCH],
        pending=Pass.objects.pending()
        .filter(student__group=group)
        .select_related("student__user", "student__group")
        .order_by("valid_from"),
        my_coverage=my_coverage,
        covered_by=covered_by,
    )
    return render(request, "educator/overview.html", context)


# ---------- vrátnica ----------


def _today_bounds(now: datetime) -> datetime:
    return timezone.make_aware(datetime.combine(timezone.localdate(now), time.max))


def _gate_info(student_ids, now: datetime) -> tuple[dict, dict]:
    """Najbližšia schválená priepustka a nespracovaný odchod domov pre každého žiaka."""
    passes: dict[int, Pass] = {}
    for p in (
        Pass.objects.approved()
        .filter(student_id__in=student_ids, valid_to__gte=now, valid_from__lte=_today_bounds(now))
        .order_by("valid_from")
    ):
        passes.setdefault(p.student_id, p)

    today = timezone.localdate(now)
    homes: dict[int, HomeDeparture] = {}
    for hd in (
        services.open_home_departures(today)
        .filter(student_id__in=student_ids)
        .order_by("-leave_date")
    ):
        homes.setdefault(hd.student_id, hd)
    return passes, homes


def _row_context(student, now, passes, homes) -> dict:
    p = passes.get(student.pk)
    return {
        "s": student,
        "pass": p,
        "home": homes.get(student.pk),
        "not_yet_valid": bool(p and p.valid_from > now),
        "is_out": student.status_value in (S.ON_PASS, S.HOME, S.LATE),
    }


@role_required(*GATE)
def gate_board(request):
    now = timezone.now()
    services.detect_alerts(now)

    all_students = list(
        services.students_with_status().order_by("user__last_name", "user__first_name")
    )
    counts = services.status_counts(all_students)
    alert_students = [s for s in all_students if s.status_value in (S.LATE, S.MISMATCH)]
    alert_passes = Pass.objects.in_bulk([s.last_pass_id for s in alert_students if s.last_pass_id])
    alerts = [{"s": s, "pass": alert_passes.get(s.last_pass_id)} for s in alert_students]
    # priepustky schválené za posledné 2 hodiny, ktoré ešte neskončili
    recent_passes = (
        Pass.objects.approved()
        .filter(decided_at__gte=now - timedelta(hours=2), valid_to__gte=now)
        .select_related("student__user", "decided_by")
        .order_by("-decided_at")[:3]
    )

    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    shown = services.students_with_status().order_by("user__last_name", "user__first_name")
    if status in S.values:
        shown = shown.filter(status_value=status)
    if query:
        shown = shown.filter(
            Q(user__last_name__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(room__number__icontains=query)
        )
    shown = list(shown)
    passes, homes = _gate_info([s.pk for s in shown], now)
    rows = [_row_context(s, now, passes, homes) for s in shown]

    context = {
        "rows": rows,
        "counts": counts,
        "total": len(all_students),
        "alerts": alerts,
        "recent_passes": recent_passes,
        "status": status,
        "q": query,
        "statuses": S.choices,
    }
    template = (
        "gate/_rows.html" if request.headers.get("HX-Target") == "gate-rows" else "gate/board.html"
    )
    return render(request, template, context)


def _gate_row_response(request, student_pk: int, flash: str = "", flash_kind: str = ""):
    if not request.headers.get("HX-Request"):
        # bez JavaScriptu: klasický redirect so správou
        (messages.warning if flash_kind == "warn" else messages.success)(request, flash)
        return redirect("gate:board")
    now = timezone.now()
    student = services.students_with_status().get(pk=student_pk)
    passes, homes = _gate_info([student.pk], now)
    context = _row_context(student, now, passes, homes)
    context.update(flash=flash, flash_kind=flash_kind)
    response = render(request, "gate/_row.html", context)
    response["HX-Trigger"] = "gate-changed"  # stránka si obnoví počty a panel upozornení
    return response


@require_POST
@role_required(*GATE)
def gate_depart(request, pk: int):
    student = get_object_or_404(Student, pk=pk)
    result = services.gate_departure(student, by=request.user)
    if result.not_yet_valid:
        flash, kind = "Odchod zaznamenaný pred začiatkom priepustky.", "warn"
    elif result.without_pass:
        flash, kind = "Odchod bez priepustky zaznamenaný.", "warn"
    else:
        flash, kind = "Odchod zaznamenaný.", "ok"
    return _gate_row_response(request, pk, flash, kind)


@require_POST
@role_required(*GATE)
def gate_arrive(request, pk: int):
    student = get_object_or_404(Student, pk=pk)
    services.gate_arrival(student, by=request.user)
    return _gate_row_response(request, pk, "Príchod zaznamenaný.", "ok")


# ---------- večerná kontrola ----------


@role_required(User.Role.EDUCATOR, User.Role.ADMIN)
def evening_check(request):
    """Večerná kontrola za vlastnú alebo suplovanú skupinu. Odoslanie = snapshot."""
    now = timezone.now()
    today = timezone.localdate(now)
    managed = managed_groups(request.user, now)
    group_id = int_or_none(request.GET.get("group"))
    group = get_object_or_404(Group, pk=group_id) if group_id else managed.first()
    context = {"groups": managed, "group": group, "today": today}
    if group is None:
        return render(request, "educator/check.html", context)
    if not managed.filter(pk=group.pk).exists():
        raise PermissionDenied

    existing = (
        AttendanceCheck.objects.filter(group=group, date=today)
        .select_related("submitted_by")
        .prefetch_related("entries")
        .first()
    )
    if existing:
        context["check"] = existing
        return render(request, "educator/check.html", context)

    rows = services.prefill_check(group, now)
    if request.method == "POST":
        results = {
            row["student"].pk: request.POST.get(f"s{row['student'].pk}", "")
            for row in rows
            if not row["locked"]
        }
        try:
            services.submit_check(group, today, results, by=request.user, now=now)
        except ValidationError as exc:
            context["error"] = exc.messages[0]
            for row in rows:
                row["chosen"] = results.get(row["student"].pk, "")
        else:
            messages.success(request, f"Večerná kontrola skupiny {group} je odoslaná.")
            return redirect(f"{reverse('educator:check')}?group={group.pk}")

    counts = {r: sum(1 for row in rows if row["result"] == r) for r in ("home", "on_pass")}
    open_count = sum(1 for row in rows if not row["locked"])
    context.update(
        rows=rows,
        counts=counts,
        open_count=open_count,
        before_time=timezone.localtime(now).hour < 20,
    )
    return render(request, "educator/check.html", context)
