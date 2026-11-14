"""Obrazovky žiaka a akcie vychovávateľa s priepustkami. Logika je v services.py."""

from datetime import timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Group, Student, User
from attendance.services import set_home
from core.permissions import can_manage_student, managed_groups, role_required
from core.utils import int_or_none, page_of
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
    return get_object_or_404(
        Student.objects.select_related("group__educator", "user", "room"), user=request.user
    )


# ---------- žiak ----------


@role_required(STUDENT)
def student_home(request):
    student = _student_of(request)
    recent = student.passes.select_related("decided_by").order_by("-valid_from")[:3]
    return render(
        request,
        "student/home.html",
        {
            "student": student,
            "status": student.current_status,
            "since": last.created_at if (last := student.last_event) else None,
            "upcoming": recent,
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
    context = {"form": form, "group": student.group, "educator": student.group.educator}
    return render(request, "student/new_pass.html", context)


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
    page = page_of(request, student.passes.select_related("decided_by").order_by("-valid_from"))
    return render(request, "student/passes.html", {"passes": page, "page": page})


@role_required(STUDENT)
def profile(request):
    return render(request, "student/profile.html", {"student": _student_of(request)})


# ---------- vychovávateľ ----------


def _manageable_pass(request, pk: int) -> Pass:
    pass_obj = get_object_or_404(
        Pass.objects.select_related("student__user", "student__group"), pk=pk
    )
    if not can_manage_student(request.user, pass_obj.student):
        raise PermissionDenied
    return pass_obj


def _decision_response(request, pass_obj: Pass):
    if request.headers.get("HX-Request"):
        return render(request, "educator/_request.html", {"p": pass_obj, "can_decide": True})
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


def _overview_url(group_id: int | None = None) -> str:
    url = reverse("educator:overview")
    return f"{url}?group={group_id}" if group_id else url


def _save_pass(request, form: PassForm, student: Student):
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
    messages.success(request, f"Priepustka pre {student} je vytvorená a schválená.")
    return redirect(_overview_url(student.group_id))


@role_required(*STAFF)
def create_pass_for(request, pk: int):
    student = _manageable_student(request, pk)
    form = PassForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return _save_pass(request, form, student)
    context = {"form": form, "student": student, "back_url": _overview_url(student.group_id)}
    return render(request, "educator/create_pass.html", context)


class PassWithStudentForm(PassForm):
    """Priepustka s výberom žiaka – ponúka len žiakov skupín, za ktoré vychovávateľ koná."""

    student = forms.ModelChoiceField(label="Žiak", queryset=Student.objects.none())
    field_order = ["student", "day", "time_from", "time_to", "destination", "note"]

    def __init__(self, *args, user: User, group_id: int | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        students = Student.objects.filter(group__in=managed_groups(user)).select_related(
            "user", "group"
        )
        if group_id:
            students = students.filter(group_id=group_id)
        self.fields["student"].queryset = students.order_by(  # type: ignore[attr-defined]
            "group__name", "user__last_name"
        )


@role_required(*STAFF)
def new_pass_any(request):
    group_id = int_or_none(request.GET.get("group"))
    form = PassWithStudentForm(request.POST or None, user=request.user, group_id=group_id)
    if request.method == "POST" and form.is_valid():
        student = form.cleaned_data["student"]
        if not can_manage_student(request.user, student):
            raise PermissionDenied
        return _save_pass(request, form, student)
    context = {"form": form, "back_url": _overview_url(group_id)}
    return render(request, "educator/create_pass.html", context)


@role_required(*STAFF)
def set_home_view(request, pk: int):
    student = _manageable_student(request, pk)
    form = ReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        source = "educator" if request.user.role == User.Role.EDUCATOR else "staffroom"
        set_home(student, by=request.user, source=source, reason=form.cleaned_data["reason"])
        messages.success(request, f"{student} je evidovaný ako doma.")
        return redirect(_overview_url(student.group_id))
    return render(request, "educator/set_home.html", {"form": form, "student": student})


@role_required(*STAFF)
def educator_passes(request):
    """Priepustky skupiny: čakajúce, dnešné a nasledujúce, posledný týždeň."""
    managed = managed_groups(request.user)
    group_id = int_or_none(request.GET.get("group"))
    group = (
        (Group.objects.filter(pk=group_id).first() if group_id else None)
        or managed.first()
        or Group.objects.first()
    )
    sections = []
    can_manage = False
    if group:
        can_manage = managed.filter(pk=group.pk).exists()
        now = timezone.now()
        start_today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
        base = Pass.objects.filter(student__group=group).select_related(
            "student__user", "student__group", "decided_by"
        )
        decided = base.exclude(status=Pass.State.PENDING)
        week_ago = start_today - timedelta(days=7)
        sections = [
            (
                "Čakajú na schválenie",
                list(base.pending().order_by("valid_from")),
                "Žiadna žiadosť nečaká na schválenie.",
            ),
            (
                "Dnes a nasledujúce dni",
                list(decided.filter(valid_to__gte=start_today).order_by("valid_from")),
                "Na dnes ani ďalšie dni nie je žiadna priepustka.",
            ),
            (
                "Posledný týždeň",
                list(
                    decided.filter(valid_to__lt=start_today, valid_to__gte=week_ago).order_by(
                        "-valid_from"
                    )
                ),
                "Za posledný týždeň tu nie je žiadna priepustka.",
            ),
        ]
    context = {"groups": managed, "group": group, "sections": sections, "can_manage": can_manage}
    return render(request, "educator/passes.html", context)
