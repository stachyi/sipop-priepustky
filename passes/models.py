from datetime import date, datetime

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class PassQuerySet(models.QuerySet):
    def pending(self):
        return self.filter(status=Pass.State.PENDING)

    def approved(self):
        return self.filter(status=Pass.State.APPROVED)

    def active_at(self, moment: datetime):
        return self.approved().filter(valid_from__lte=moment, valid_to__gte=moment)

    def for_day(self, day: date):
        """Platnost zasahuje do daneho dna (lokalny cas)."""
        start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
        end = timezone.make_aware(datetime.combine(day, datetime.max.time()))
        return self.filter(valid_from__lte=end, valid_to__gte=start)


class Pass(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Čaká"
        APPROVED = "approved", "Schválená"
        REJECTED = "rejected", "Zamietnutá"

    student = models.ForeignKey(
        "accounts.Student", verbose_name="žiak", on_delete=models.CASCADE, related_name="passes"
    )
    valid_from = models.DateTimeField("od")
    valid_to = models.DateTimeField("do")
    destination = models.CharField("kam / čo", max_length=200)
    note = models.TextField("poznámka", blank=True, default="")
    status = models.CharField(
        "stav", max_length=20, choices=State.choices, default=State.PENDING, db_index=True
    )
    decision_reason = models.CharField("dôvod rozhodnutia", max_length=255, blank=True, default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="rozhodol",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField("rozhodnuté", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="vytvoril",
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    created_at = models.DateTimeField("vytvorené", auto_now_add=True)

    objects = PassQuerySet.as_manager()

    class Meta:
        verbose_name = "priepustka"
        verbose_name_plural = "priepustky"
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__gt=models.F("valid_from")), name="pass_to_after_from"
            )
        ]

    def __str__(self) -> str:
        return f"{self.student} – {self.destination}"

    def is_valid_at(self, moment: datetime) -> bool:
        return self.status == self.State.APPROVED and self.valid_from <= moment <= self.valid_to


class HomeDeparture(models.Model):
    """Neschvaluje sa, ide rovno na vratnicu."""

    student = models.ForeignKey(
        "accounts.Student",
        verbose_name="žiak",
        on_delete=models.CASCADE,
        related_name="home_departures",
    )
    leave_date = models.DateField("dátum odchodu")
    leave_time = models.TimeField("čas odchodu", null=True, blank=True)
    return_date = models.DateField("dátum návratu", null=True, blank=True)
    return_time = models.TimeField("čas návratu", null=True, blank=True)
    note = models.CharField("poznámka", max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="nahlásil",
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    created_at = models.DateTimeField("nahlásené", auto_now_add=True)

    class Meta:
        verbose_name = "odchod domov"
        verbose_name_plural = "odchody domov"
        ordering = ["-leave_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.student} – domov {self.leave_date:%d.%m.%Y}"
