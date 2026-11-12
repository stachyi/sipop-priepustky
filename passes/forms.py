from datetime import datetime

from django import forms
from django.utils import timezone

from .services import pass_end, pass_outside_windows


class PassForm(forms.Form):
    """Nová priepustka: dátum, od–do, kam/čo, poznámka."""

    day = forms.DateField(label="Dátum", widget=forms.DateInput(attrs={"type": "date"}))
    time_from = forms.TimeField(label="Od", widget=forms.TimeInput(attrs={"type": "time"}))
    time_to = forms.TimeField(label="Do", widget=forms.TimeInput(attrs={"type": "time"}))
    destination = forms.CharField(label="Kam / čo", max_length=200)
    note = forms.CharField(
        label="Poznámka", required=False, widget=forms.Textarea(attrs={"rows": 3})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["day"].initial = timezone.localdate()

    def clean(self):
        super().clean()
        data = self.cleaned_data
        day, t_from, t_to = data.get("day"), data.get("time_from"), data.get("time_to")
        if day and t_from and t_to:
            data["valid_from"] = timezone.make_aware(datetime.combine(day, t_from))
            data["valid_to"] = pass_end(day, t_from, t_to)
            if data["valid_to"] <= data["valid_from"]:
                self.add_error("time_to", "Čas „do“ musí byť neskôr ako čas „od“.")
        return data

    @property
    def outside_windows(self) -> bool:
        data = self.cleaned_data
        return pass_outside_windows(data["valid_from"], data["valid_to"])


class HomeDepartureForm(forms.Form):
    leave_date = forms.DateField(
        label="Dátum odchodu", widget=forms.DateInput(attrs={"type": "date"})
    )
    leave_time = forms.TimeField(
        label="Čas odchodu", required=False, widget=forms.TimeInput(attrs={"type": "time"})
    )
    return_date = forms.DateField(
        label="Návrat", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    return_time = forms.TimeField(
        label="Čas návratu", required=False, widget=forms.TimeInput(attrs={"type": "time"})
    )
    note = forms.CharField(
        label="Poznámka", required=False, max_length=255, widget=forms.Textarea(attrs={"rows": 3})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["leave_date"].initial = timezone.localdate()

    def clean(self):
        super().clean()
        data = self.cleaned_data
        leave, ret = data.get("leave_date"), data.get("return_date")
        if leave and ret and ret < leave:
            self.add_error("return_date", "Návrat nemôže byť pred odchodom.")
        return data


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Dôvod (nepovinný)", required=False, max_length=255)
