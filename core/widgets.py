"""Polia pre datum a cas.

Prehliadac prijme v type="date" iba RRRR-MM-DD a v type="time" iba HH:MM. Django by
pri jazyku sk vypisal 13.11.2026 a pole by ostalo prazdne.
"""

from django import forms


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%Y-%m-%d")


class TimeInput(forms.TimeInput):
    input_type = "time"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%H:%M")
