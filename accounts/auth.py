"""Prihlásenie s obmedzením počtu neúspešných pokusov."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView

from core import throttle

LOCKED_MSG = "Príliš veľa neúspešných pokusov. Skús to znova o 15 minút."


class ThrottledAuthenticationForm(AuthenticationForm):
    def clean(self):
        # zámok podľa mena AJ adresy počítača – inak by ktokoľvek zamkol
        # spoločný účet (zborovňa, vrátnica) piatimi zlými heslami
        ip = self.request.META.get("REMOTE_ADDR", "") if self.request else ""
        username = f"{self.data.get('username', '')}|{ip}"
        if throttle.is_locked("login", username):
            raise forms.ValidationError(LOCKED_MSG, code="locked")
        try:
            data = super().clean()
        except forms.ValidationError:
            throttle.register_failure("login", username)
            raise
        throttle.reset("login", username)
        return data


class SipopLoginView(LoginView):
    form_class = ThrottledAuthenticationForm
    redirect_authenticated_user = True
