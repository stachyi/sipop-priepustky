from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Upozornenie v aplikácii (zároveň sa posiela e-mail a Web Push)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    title = models.CharField("nadpis", max_length=150)
    body = models.CharField("text", max_length=500, blank=True, default="")
    url = models.CharField("odkaz", max_length=300, blank=True, default="")
    created_at = models.DateTimeField("vytvorené", auto_now_add=True)
    read_at = models.DateTimeField("prečítané", null=True, blank=True)

    class Meta:
        verbose_name = "upozornenie"
        verbose_name_plural = "upozornenia"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class PushSubscription(models.Model):
    """Odber Web Push notifikácií jedného prehliadača."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions"
    )
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "push odber"
        verbose_name_plural = "push odbery"

    def __str__(self) -> str:
        return f"{self.user} – {self.endpoint[:40]}"
