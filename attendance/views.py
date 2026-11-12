"""Prehľad vychovávateľa a prezenčka vrátnika."""

from datetime import datetime, time

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Coverage, Group, Student, User
from core.permissions import managed_groups, role_required
from passes.models import HomeDeparture, Pass

from . import services
from .models import AttendanceCheck, StatusEvent

S = StatusEvent.Status
STAFF = (User.Role.EDUCATOR, User.Role.STAFFROOM, User.Role.ADMIN)
GATE = (User.Role.GATEKEEPER, User.Role.ADMIN)


# ---------- vychovávateľ ----------


def _selected_group(request, managed) -> Group | None:
    group_id = request.GET.get("group")
    if group_id and group_id.isdigit():
        return Group.objects.filter(pk=group_id).select_related("educator").first()
    return managed.select_related("educator").first() or Group.objects.first()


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
        students=students,
        counts=counts,
        alerts=counts[S.LATE] + counts[S.MISMATCH],
        pending=Pass.objects.pending()
        .filter(student__group=group)
        .select_related("student__user")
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
        HomeDeparture.objects.filter(
            student_id__in=student_ids, leave_date__lte=today, status_events__isnull=True
        )
        .exclude(return_date__lt=today)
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
    alerts = [s for s in all_students if s.status_value in (S.LATE, S.MISMATCH)]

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
    return render(request, "gate/_row.html", context)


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
    group_id = request.GET.get("group", "")
    group = get_object_or_404(Group, pk=group_id) if group_id.isdigit() else managed.first()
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

    context.update(rows=rows, before_time=timezone.localtime(now).hour < 20)
    return render(request, "educator/check.html", context)
