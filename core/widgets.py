"""HTML5 polia pre dátum a čas.

Prehliadač prijme v <input type="date"> iba hodnotu RRRR-MM-DD a v type="time" iba HH:MM.
Django by pri jazyku `sk` vypísal lokalizovaný formát (13.11.2026) a pole by ostalo prázdne.
Zobrazenie (dd.mm.rrrr) si prehliadač robí sám podľa jazyka zariadenia.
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
