from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Záznam o zmene: kto (účet), za koho (vybraný vychovávateľ v zborovni), čo a kedy."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="účet",
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    acting_educator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="konajúci vychovávateľ",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    action = models.CharField("akcia", max_length=50)
    target = models.CharField("objekt", max_length=255)
    details = models.JSONField("detaily", default=dict, blank=True)
    created_at = models.DateTimeField("kedy", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "auditný záznam"
        verbose_name_plural = "auditný log"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        who = self.acting_educator or self.actor
        return f"{who}: {self.action} – {self.target}"
