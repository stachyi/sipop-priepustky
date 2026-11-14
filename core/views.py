from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.forms import ReassignForm, StaffroomAbsenceForm
from accounts.models import Absence, Coverage, Student, User
from accounts.services import create_absence, reassign_coverage
from attendance.services import daily_summary, students_with_status
from passes.models import HomeDeparture, Pass

from . import exports, staffroom, throttle
from .forms import StaffroomQuickStatusForm, StaffroomStatusForm
from .permissions import role_required
from .utils import int_or_none

# Kam ide používateľ po prihlásení podľa roly
ROLE_HOME = {
    User.Role.STUDENT: "student:home",
    User.Role.EDUCATOR: "educator:overview",
    User.Role.GATEKEEPER: "gate:board",
    User.Role.STAFFROOM: "staffroom:select",
    User.Role.ADMIN: "admin:index",
}


@login_required
def home(request):
    return redirect(ROLE_HOME.get(request.user.role, "login"))


# ---------- zborovňa ----------


@role_required(*staffroom.STAFFROOM_ROLES)
def staffroom_select(request):
    """Vychovávateľ si vyberie svoje meno (a zadá PIN, ak ho má)."""
    educators = User.objects.filter(role=User.Role.EDUCATOR, is_active=True)
    error = ""
    if request.method == "POST":
        educator = educators.filter(pk=int_or_none(request.POST.get("educator"))).first()
        ident = str(educator.pk) if educator else "none"
        if educator is None:
            error = "Vyberte svoje meno zo zoznamu."
        elif throttle.is_locked("pin", ident):
            error = "Príliš veľa nesprávnych PIN-ov. Skúste to znova o 15 minút."
        elif staffroom.select_educator(request, educator, request.POST.get("pin", "")):
            throttle.reset("pin", ident)
            return redirect("staffroom:summary")
        else:
            throttle.register_failure("pin", ident)
            error = "Nesprávny PIN. Skúste to znova."
    return render(request, "staffroom/select.html", {"educators": educators, "error": error})


@require_POST
@role_required(*staffroom.STAFFROOM_ROLES)
def staffroom_lock(request):
    staffroom.lock(request)
    return redirect("staffroom:select")


def _day_from(request) -> date:
    try:
        return date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return timezone.localdate()


def _apply_status_change(request, student: Student, data: dict) -> None:
    """Zapíše zmenu stavu zo zborovne (vždy aj do AuditLog) a zobrazí správu."""
    acting = request.acting_educator
    if data["kind"] == "home":
        staffroom.staffroom_set_home(
            student, by=request.user, acting_educator=acting, reason=data["reason"]
        )
        messages.success(request, f"{student} je doma. Zapísané za: {acting}.")
    else:
        staffroom.staffroom_set_pass(
            student,
            valid_from=data["valid_from"],
            valid_to=data["valid_to"],
            reason=data["reason"],
            by=request.user,
            acting_educator=acting,
        )
        messages.success(request, f"{student} je na priepustke. Zapísané za: {acting}.")


@staffroom.staffroom_required
def staffroom_summary(request):
    day = _day_from(request)
    status_form = StaffroomQuickStatusForm(request.POST or None)
    if request.method == "POST" and status_form.is_valid():
        _apply_status_change(request, status_form.cleaned_data["student"], status_form.cleaned_data)
        return redirect("staffroom:summary")
    context = {
        "status_form": status_form,
        "day": day,
        "summary": daily_summary(day),
        "passes": Pass.objects.approved()
        .for_day(day)
        .select_related("student__user", "student__group", "decided_by")
        .order_by("valid_to"),
        "home_departures": HomeDeparture.objects.filter(leave_date=day).select_related(
            "student__user", "student__group"
        ),
    }
    return render(request, "staffroom/summary.html", context)


@staffroom.staffroom_required
def staffroom_students(request):
    query = request.GET.get("q", "").strip()
    students = students_with_status().order_by("group__name", "user__last_name")
    if query:
        students = students.filter(
            Q(user__last_name__icontains=query) | Q(user__first_name__icontains=query)
        )
    return render(request, "staffroom/students.html", {"students": students, "q": query})


@staffroom.staffroom_required
def staffroom_change_status(request, pk: int):
    student = get_object_or_404(Student.objects.select_related("user", "group"), pk=pk)
    form = StaffroomStatusForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        _apply_status_change(request, student, form.cleaned_data)
        return redirect("staffroom:students")
    return render(request, "staffroom/change_status.html", {"form": form, "student": student})


@staffroom.staffroom_required
def staffroom_export_xlsx(request):
    day = _day_from(request)
    response = HttpResponse(
        exports.export_day_xlsx(day),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="sipop-{day.isoformat()}.xlsx"'
    return response


@staffroom.staffroom_required
def staffroom_export_pdf(request):
    day = _day_from(request)
    response = HttpResponse(exports.export_day_pdf(day), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="sipop-{day.isoformat()}.pdf"'
    return response


# ---------- zborovňa: neprítomnosť a suplovanie ----------


@staffroom.staffroom_required
def staffroom_absence_new(request):
    """Zborovňa zadá, že vychovávateľ chýba – spustí automatické pridelenie zástupu."""
    form = StaffroomAbsenceForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            _, coverages = create_absence(
                d["educator"], d["start"], d["end"], by=request.user, note=d["note"],
                acting_educator=request.acting_educator,
            )  # fmt: skip
        except ValidationError as exc:
            form.add_error(None, exc.messages[0])
        else:
            assigned = ", ".join(f"{c.group}: {c.grantee}" for c in coverages) or "nikto"
            messages.success(request, f"Neprítomnosť zapísaná. Pridelený zástup: {assigned}.")
            return redirect("staffroom:coverages")
    return render(
        request,
        "educator/form.html",
        {
            "form": form,
            "title": "Vychovávateľ chýba",
            "help": "Skupinám bez zástupu systém pridelí zástup automaticky.",
            "base_template": "layouts/desk.html",
            "back_url": reverse("staffroom:coverages"),
        },
    )


@staffroom.staffroom_required
def staffroom_coverages(request):
    """Aktuálne a plánované suplovania; zborovňa môže zmeniť pridelený zástup."""
    if request.method == "POST":
        coverage = get_object_or_404(Coverage, pk=int_or_none(request.POST.get("coverage")))
        form = ReassignForm(request.POST)
        if form.is_valid():
            try:
                reassign_coverage(
                    coverage, form.cleaned_data["grantee"], by=request.user,
                    acting_educator=request.acting_educator,
                )  # fmt: skip
                messages.success(request, f"Zástup zmenený: {coverage}.")
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
        return redirect("staffroom:coverages")

    now = timezone.now()
    coverages = (
        Coverage.objects.filter(valid_to__gt=now)
        .select_related("group", "group__educator", "grantee")
        .order_by("valid_from")
    )
    absences = Absence.objects.filter(end__gt=now).select_related("educator").order_by("start")
    return render(
        request,
        "staffroom/coverages.html",
        {"coverages": coverages, "absences": absences, "reassign_form": ReassignForm()},
    )
