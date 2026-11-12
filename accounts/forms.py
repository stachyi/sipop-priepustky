from django import forms

from .models import Group, User

DT = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


class EducatorChoiceField(forms.ModelChoiceField):
    """Výber vychovávateľa aj s jeho skupinou, aby sa dal vybrať zástup z cudzej skupiny."""

    def label_from_instance(self, obj):
        groups = ", ".join(g.name for g in obj.own_groups.all())
        return f"{obj} ({groups})" if groups else f"{obj} (bez skupiny)"


def _educators(exclude: User | None = None):
    qs = User.objects.filter(role=User.Role.EDUCATOR, is_active=True).prefetch_related("own_groups")
    return qs.exclude(pk=exclude.pk) if exclude else qs


class PeriodForm(forms.Form):
    def check_period(self, start_name: str, end_name: str) -> None:
        start, end = self.cleaned_data.get(start_name), self.cleaned_data.get(end_name)
        if start and end and end <= start:
            self.add_error(end_name, "Koniec musí byť po začiatku.")


class CoverageForm(PeriodForm):
    group = forms.ModelChoiceField(label="Skupina", queryset=Group.objects.none())
    grantee = EducatorChoiceField(label="Kto ma bude suplovať", queryset=User.objects.none())
    valid_from = forms.DateTimeField(label="Od", widget=DT)
    valid_to = forms.DateTimeField(label="Do", widget=DT)

    def __init__(self, *args, educator: User, **kwargs):
        super().__init__(*args, **kwargs)
        own = educator.own_groups.all()
        self.fields["group"].queryset = own  # type: ignore[attr-defined]
        self.fields["group"].empty_label = None  # type: ignore[attr-defined]
        self.fields["grantee"].queryset = _educators(exclude=educator)  # type: ignore[attr-defined]
        self.fields["grantee"].empty_label = "Vyberte vychovávateľa"  # type: ignore[attr-defined]

    def clean(self):
        super().clean()
        self.check_period("valid_from", "valid_to")
        return self.cleaned_data


class AbsenceForm(PeriodForm):
    start = forms.DateTimeField(label="Od", widget=DT)
    end = forms.DateTimeField(label="Do", widget=DT)
    note = forms.CharField(label="Poznámka", required=False, max_length=255)

    def clean(self):
        super().clean()
        self.check_period("start", "end")
        return self.cleaned_data


class StaffroomAbsenceForm(AbsenceForm):
    educator = EducatorChoiceField(label="Vychovávateľ", queryset=User.objects.none())
    field_order = ["educator", "start", "end", "note"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["educator"].queryset = _educators()  # type: ignore[attr-defined]


class PreferredForm(forms.Form):
    """Poradie preferovaných zástupov (max. 3)."""

    def __init__(self, *args, educator: User, **kwargs):
        super().__init__(*args, **kwargs)
        for i in (1, 2, 3):
            self.fields[f"pref{i}"] = EducatorChoiceField(
                label=f"{i}. voľba", queryset=_educators(exclude=educator), required=False
            )

    def substitutes(self) -> list:
        return [self.cleaned_data.get(f"pref{i}") for i in (1, 2, 3)]


class ReassignForm(forms.Form):
    grantee = EducatorChoiceField(label="Nový zástup", queryset=User.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["grantee"].queryset = _educators()  # type: ignore[attr-defined]
