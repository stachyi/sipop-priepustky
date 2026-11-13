from datetime import datetime

from django import forms
from django.utils import timezone

from core.widgets import DateInput, TimeInput

from .services import pass_end, pass_outside_windows

# Rozsah rokov, v ktorom dáva dátum priepustky zmysel (ochrana pred preklepom)
MIN_YEAR, MAX_YEAR = 2020, 2100


class PassForm(forms.Form):
    """Nová priepustka: dátum, od–do, kam/čo, poznámka."""

    day = forms.DateField(label="Dátum", widget=DateInput())
    time_from = forms.TimeField(label="Od", widget=TimeInput())
    time_to = forms.TimeField(label="Do", widget=TimeInput())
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
        if day and not MIN_YEAR <= day.year <= MAX_YEAR:
            # preklep v roku (napr. 0202 alebo 9999) – nie je to pravidlo okien, tie neblokujú
            self.add_error("day", "Skontroluj rok v dátume.")
        elif day and t_from and t_to:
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
    leave_date = forms.DateField(label="Dátum odchodu", widget=DateInput())
    leave_time = forms.TimeField(label="Čas odchodu", required=False, widget=TimeInput())
    return_date = forms.DateField(label="Návrat", required=False, widget=DateInput())
    return_time = forms.TimeField(label="Čas návratu", required=False, widget=TimeInput())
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
        t_leave, t_ret = data.get("leave_time"), data.get("return_time")
        if leave and ret and ret < leave:
            self.add_error("return_date", "Návrat nemôže byť pred odchodom.")
        elif leave and ret == leave and t_leave and t_ret and t_ret <= t_leave:
            self.add_error("return_time", "Návrat nemôže byť pred odchodom.")
        return data


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Dôvod (nepovinný)", required=False, max_length=255)
