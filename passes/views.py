"""Obrazovky žiaka a akcie vychovávateľa s priepustkami. Logika je v services.py."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Student, User
from attendance.services import set_home
from core.permissions import can_manage_student, role_required
from events.services import upcoming_for_student

from . import services
from .forms import HomeDepartureForm, PassForm, ReasonForm
from .models import Pass

STUDENT = User.Role.STUDENT
# Zborovňa koná len cez svoje obrazovky (výber vychovávateľa + AuditLog), nie tu.
STAFF = (User.Role.EDUCATOR, User.Role.ADMIN)

OUTSIDE_WINDOWS_MSG = (
    "V tomto čase nie je priepustka potrebná (potrebná je 16:00–18:00 a po 20:00). "
    "Uložili sme ju aj tak."
)


def _student_of(request) -> Student:
    return get_object_or_404(Student.objects.select_related("group", "user"), user=request.user)


# ---------- žiak ----------


@role_required(STUDENT)
def student_home(request):
    student = _student_of(request)
    now = timezone.now()
    upcoming = (
        student.passes.filter(valid_to__gte=now)
        .exclude(status=Pass.State.REJECTED)
        .order_by("valid_from")[:3]
    )
    return render(
        request,
        "student/home.html",
        {
            "student": student,
            "status": student.current_status,
            "upcoming": upcoming,
            "events": upcoming_for_student(student)[:3],
        },
    )


@role_required(STUDENT)
def new_pass(request):
    student = _student_of(request)
    form = PassForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        services.create_pass(
            student,
            valid_from=data["valid_from"],
            valid_to=data["valid_to"],
            destination=data["destination"],
            note=data["note"],
            created_by=request.user,
        )
        if form.outside_windows:
            messages.warning(request, OUTSIDE_WINDOWS_MSG)
        messages.success(request, "Žiadosť odoslaná. Vychovávateľ dostane upozornenie.")
        return redirect("student:passes")
    return render(request, "student/new_pass.html", {"form": form})


@role_required(STUDENT)
def home_departure(request):
    student = _student_of(request)
    form = HomeDepartureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.report_home_departure(student, created_by=request.user, **form.cleaned_data)
        messages.success(request, "Odchod domov nahlásený. Vrátnica ho uvidí v prezenčke.")
        return redirect("student:home")
    recent = student.home_departures.all()[:5]
    return render(request, "student/home_departure.html", {"form": form, "recent": recent})


@role_required(STUDENT)
def my_passes(request):
    student = _student_of(request)
    passes = student.passes.select_related("decided_by").order_by("-valid_from")[:50]
    return render(request, "student/passes.html", {"passes": passes})


# ---------- vychovávateľ / zborovňa ----------


def _manageable_pass(request, pk: int) -> Pass:
    pass_obj = get_object_or_404(Pass.objects.select_related("student__user"), pk=pk)
    if not can_manage_student(request.user, pass_obj.student):
        raise PermissionDenied
    return pass_obj


def _decision_response(request, pass_obj: Pass):
    if request.headers.get("HX-Request"):
        return render(request, "passes/_slip.html", {"p": pass_obj, "show_student": True})
    return redirect("educator:overview")


@require_POST
@role_required(*STAFF)
def approve(request, pk: int):
    pass_obj = _manageable_pass(request, pk)
    form = ReasonForm(request.POST)
    reason = form.cleaned_data["reason"] if form.is_valid() else ""
    try:
        services.approve_pass(pass_obj, by=request.user, reason=reason)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return _decision_response(request, pass_obj)


@require_POST
@role_required(*STAFF)
def reject(request, pk: int):
    pass_obj = _manageable_pass(request, pk)
    form = ReasonForm(request.POST)
    reason = form.cleaned_data["reason"] if form.is_valid() else ""
    try:
        services.reject_pass(pass_obj, by=request.user, reason=reason)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return _decision_response(request, pass_obj)


def _manageable_student(request, pk: int) -> Student:
    student = get_object_or_404(Student.objects.select_related("user", "group"), pk=pk)
    if not can_manage_student(request.user, student):
        raise PermissionDenied
    return student


@role_required(*STAFF)
def create_pass_for(request, pk: int):
    student = _manageable_student(request, pk)
    form = PassForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        services.create_pass(
            student,
            valid_from=data["valid_from"],
            valid_to=data["valid_to"],
            destination=data["destination"],
            note=data["note"],
            created_by=request.user,
        )
        messages.success(request, f"Priepustka pre {student} je vytvorená a schválená.")
        return redirect(f"{_overview_url()}?group={student.group_id}")
    return render(request, "educator/create_pass.html", {"form": form, "student": student})


@role_required(*STAFF)
def set_home_view(request, pk: int):
    student = _manageable_student(request, pk)
    form = ReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        source = "educator" if request.user.role == User.Role.EDUCATOR else "staffroom"
        set_home(student, by=request.user, source=source, reason=form.cleaned_data["reason"])
        messages.success(request, f"{student} je evidovaný ako doma.")
        return redirect(f"{_overview_url()}?group={student.group_id}")
    return render(request, "educator/set_home.html", {"form": form, "student": student})


def _overview_url() -> str:
    return reverse("educator:overview")
