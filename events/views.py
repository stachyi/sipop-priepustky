from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import Student, User
from core.permissions import managed_groups, role_required

from . import services
from .models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["kind", "title", "date", "time", "place", "description", "groups"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "time": forms.TimeInput(attrs={"type": "time"}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "groups": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, user: User, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groups"].queryset = managed_groups(user)  # type: ignore[attr-defined]


@role_required(User.Role.EDUCATOR, User.Role.ADMIN)
def educator_events(request):
    form = EventForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        services.create_event(by=request.user, **d)
        messages.success(request, f"„{d['title']}“ je vytvorená. Žiaci dostanú upozornenie.")
        return redirect("educator:events")
    events = services.upcoming_for_groups(managed_groups(request.user))
    return render(request, "educator/events.html", {"form": form, "events": events})


@role_required(User.Role.STUDENT)
def student_events(request):
    student = get_object_or_404(Student, user=request.user)
    events = services.upcoming_for_student(student)
    return render(request, "student/events.html", {"events": events})
