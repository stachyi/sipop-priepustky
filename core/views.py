from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Student, User
from attendance.services import daily_summary, students_with_status
from passes.models import HomeDeparture, Pass

from . import exports, staffroom
from .forms import StaffroomStatusForm
from .permissions import role_required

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


@role_required(User.Role.EDUCATOR, User.Role.STAFFROOM, User.Role.ADMIN)
def educator_more(request):
    """Mobilné menu „Viac" (suplovanie, kolektívky) – doplní sa vo fáze 3."""
    return render(request, "educator/more.html")


# ---------- zborovňa ----------


@role_required(*staffroom.STAFFROOM_ROLES)
def staffroom_select(request):
    """Vychovávateľ si vyberie svoje meno (a zadá PIN, ak ho má)."""
    educators = User.objects.filter(role=User.Role.EDUCATOR, is_active=True)
    error = ""
    if request.method == "POST":
        educator = educators.filter(pk=request.POST.get("educator") or 0).first()
        if educator and staffroom.select_educator(request, educator, request.POST.get("pin", "")):
            return redirect("staffroom:summary")
        error = "Nesprávny PIN. Skús to znova."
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


@staffroom.staffroom_required
def staffroom_summary(request):
    day = _day_from(request)
    context = {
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
        data = form.cleaned_data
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
