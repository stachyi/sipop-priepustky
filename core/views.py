from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.models import User
from core.permissions import role_required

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


@role_required(User.Role.STAFFROOM, User.Role.ADMIN)
def staffroom_select(request):
    """Výber vychovávateľa v zborovni – doplní sa vo fáze 2."""
    return render(request, "staffroom/select.html")


@role_required(User.Role.EDUCATOR, User.Role.STAFFROOM, User.Role.ADMIN)
def evening_check_placeholder(request):
    """Večerná kontrola – nahradí sa vo fáze 2."""
    return render(request, "educator/more.html", {"title": "Večerná kontrola"})


@role_required(User.Role.EDUCATOR, User.Role.STAFFROOM, User.Role.ADMIN)
def educator_more(request):
    """Mobilné menu „Viac" (suplovanie, kolektívky) – doplní sa vo fáze 3."""
    return render(request, "educator/more.html")
