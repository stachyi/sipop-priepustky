from django.conf import settings
from django.db import models


class Event(models.Model):
    """Kolektívka alebo akcia pre jednu alebo viac skupín."""

    class Kind(models.TextChoices):
        COLLECTIVE = "collective", "Kolektívka"
        ACTION = "action", "Akcia"

    kind = models.CharField("typ", max_length=20, choices=Kind.choices)
    title = models.CharField("názov", max_length=150)
    date = models.DateField("dátum")
    time = models.TimeField("čas", null=True, blank=True)
    place = models.CharField("miesto", max_length=150, blank=True, default="")
    description = models.TextField("popis", blank=True, default="")
    groups = models.ManyToManyField("accounts.Group", verbose_name="skupiny", related_name="events")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="vytvoril",
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    created_at = models.DateTimeField("vytvorené", auto_now_add=True)

    class Meta:
        verbose_name = "kolektívka / akcia"
        verbose_name_plural = "kolektívky a akcie"
        ordering = ["date", "time"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.title}"
