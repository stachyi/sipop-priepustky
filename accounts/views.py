"""Obrazovky suplovania pre vychovávateľa (mobilná sekcia „Viac“)."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils import timezone

from core.permissions import role_required

from . import services
from .forms import AbsenceForm, CoverageForm, PreferredForm
from .models import Absence, Coverage, User

EDUCATOR = User.Role.EDUCATOR


@role_required(EDUCATOR)
def more(request):
    """Rozcestník: suplovanie (moje, za mňa), neprítomnosti, preferovaní, kolektívky."""
    now = timezone.now()
    me = request.user
    context = {
        "i_cover": Coverage.objects.filter(grantee=me, valid_to__gt=now)
        .select_related("group", "group__educator")
        .order_by("valid_from"),
        "covering_me": Coverage.objects.filter(group__educator=me, valid_to__gt=now)
        .select_related("group", "grantee")
        .order_by("valid_from"),
        "absences": Absence.objects.filter(educator=me, end__gt=now).order_by("start"),
        "preferred": me.preferred_substitutes.select_related("substitute"),
    }
    return render(request, "educator/more.html", context)


def _save(request, form, action) -> bool:
    """Spustí službu; chybu z biznis pravidiel zobrazí vo formulári."""
    try:
        action()
    except ValidationError as exc:
        form.add_error(None, exc.messages[0])
        return False
    return True


@role_required(EDUCATOR)
def coverage_new(request):
    form = CoverageForm(request.POST or None, educator=request.user)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        if _save(
            request,
            form,
            lambda: services.create_coverage(
                d["group"], d["grantee"], d["valid_from"], d["valid_to"],
                by=request.user, source=Coverage.Source.MANUAL,
            ),
        ):  # fmt: skip
            messages.success(request, f"Zástup {d['grantee']} je pridelený.")
            return redirect("educator:more")
    return render(request, "educator/form.html", {"form": form, "title": "Zvoliť zástup"})


@role_required(EDUCATOR)
def absence_new(request):
    form = AbsenceForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        result = {}

        def action():
            result["absence"], result["coverages"] = services.create_absence(
                request.user, d["start"], d["end"], by=request.user, note=d["note"]
            )

        if _save(request, form, action):
            names = ", ".join(f"{c.group}: {c.grantee}" for c in result["coverages"])
            messages.success(
                request,
                f"Neprítomnosť zapísaná. Zástup: {names}." if names else "Neprítomnosť zapísaná.",
            )
            return redirect("educator:more")
    return render(
        request,
        "educator/form.html",
        {
            "form": form,
            "title": "Nahlásiť neprítomnosť",
            "help": "Skupinám bez zástupu systém automaticky pridelí zástup.",
        },
    )


@role_required(EDUCATOR)
def preferred(request):
    current = list(request.user.preferred_substitutes.values_list("substitute_id", flat=True))
    initial = {f"pref{i + 1}": pk for i, pk in enumerate(current[:3])}
    form = PreferredForm(request.POST or None, educator=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        services.save_preferred(request.user, form.substitutes())
        messages.success(request, "Poradie preferovaných zástupov je uložené.")
        return redirect("educator:more")
    return render(
        request,
        "educator/form.html",
        {
            "form": form,
            "title": "Preferovaní zástupovia",
            "help": "Keď budeš chýbať, systém skúsi zástupov v tomto poradí.",
        },
    )
