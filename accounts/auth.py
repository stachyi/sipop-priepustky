"""Prihlásenie s obmedzením počtu neúspešných pokusov."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView

from core import throttle

LOCKED_MSG = "Príliš veľa neúspešných pokusov. Skús to znova o 15 minút."


class ThrottledAuthenticationForm(AuthenticationForm):
    def clean(self):
        username = self.data.get("username", "")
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
