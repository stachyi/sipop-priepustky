from datetime import datetime

from django import forms
from django.utils import timezone

from passes.services import pass_end


class StaffroomStatusForm(forms.Form):
    """Zmena stavu žiaka v zborovni: priepustka (čas + dôvod) alebo doma."""

    KIND_CHOICES = [("pass", "Priepustka"), ("home", "Doma")]

    kind = forms.ChoiceField(label="Zmena", choices=KIND_CHOICES, widget=forms.RadioSelect)
    day = forms.DateField(
        label="Dátum", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    time_from = forms.TimeField(
        label="Od", required=False, widget=forms.TimeInput(attrs={"type": "time"})
    )
    time_to = forms.TimeField(
        label="Do kedy", required=False, widget=forms.TimeInput(attrs={"type": "time"})
    )
    reason = forms.CharField(label="Dôvod", required=False, max_length=200)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        now = timezone.localtime()
        self.fields["day"].initial = now.date()
        self.fields["time_from"].initial = now.strftime("%H:%M")

    def clean(self):
        super().clean()
        data = self.cleaned_data
        if data.get("kind") != "pass":
            return data
        # priepustka musí mať „do kedy“ aj dôvod (údaje sa diktujú vychovávateľovi)
        for name in ("day", "time_from", "time_to", "reason"):
            if not data.get(name):
                self.add_error(name, "Pri priepustke je toto pole povinné.")
        if self.errors:
            return data
        data["valid_from"] = timezone.make_aware(datetime.combine(data["day"], data["time_from"]))
        data["valid_to"] = pass_end(data["day"], data["time_from"], data["time_to"])
        if data["valid_to"] <= data["valid_from"]:
            self.add_error("time_to", "Čas „do kedy“ musí byť neskôr ako „od“.")
        return data
