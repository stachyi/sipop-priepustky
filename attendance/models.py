from django.conf import settings
from django.db import models


class StatusEvent(models.Model):
    """Jedna zmena stavu žiaka. História sa nikdy neprepisuje, len pribúda."""

    class Status(models.TextChoices):
        IN_DORM = "in_dorm", "Na internáte"
        ON_PASS = "on_pass", "Na priepustke"
        HOME = "home", "Doma"
        LATE = "late", "Meškanie"
        MISMATCH = "mismatch", "Nezhoda"

    class Source(models.TextChoices):
        STUDENT = "student", "Žiak"
        EDUCATOR = "educator", "Vychovávateľ"
        GATEKEEPER = "gatekeeper", "Vrátnica"
        STAFFROOM = "staffroom", "Zborovňa"
        SYSTEM = "system", "Systém"

    student = models.ForeignKey(
        "accounts.Student", on_delete=models.CASCADE, related_name="status_events"
    )
    status = models.CharField("stav", max_length=20, choices=Status.choices)
    source = models.CharField("odkiaľ", max_length=20, choices=Source.choices)
    reason = models.CharField("dôvod", max_length=255, blank=True, default="")
    pass_obj = models.ForeignKey(
        "passes.Pass",
        verbose_name="priepustka",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_events",
    )
    home_departure = models.ForeignKey(
        "passes.HomeDeparture",
        verbose_name="odchod domov",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_events",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="kto",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Pri zmene zo zborovne: ktorý vychovávateľ bol vybraný
    acting_educator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="konajúci vychovávateľ",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField("kedy", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "zmena stavu"
        verbose_name_plural = "zmeny stavu"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["student", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.student}: {self.get_status_display()}"


class AttendanceCheck(models.Model):
    """Odoslaná večerná kontrola skupiny – snapshot, ktorý sa už nemení."""

    group = models.ForeignKey(
        "accounts.Group", verbose_name="skupina", on_delete=models.PROTECT, related_name="checks"
    )
    date = models.DateField("dátum")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="odoslal",
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    submitted_at = models.DateTimeField("odoslané", auto_now_add=True)

    class Meta:
        verbose_name = "večerná kontrola"
        verbose_name_plural = "večerné kontroly"
        ordering = ["-date", "group__name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "date"], name="one_check_per_group_per_day")
        ]

    def __str__(self) -> str:
        return f"{self.group} – {self.date:%d.%m.%Y}"


class AttendanceEntry(models.Model):
    """Riadok snapshotu. Meno, „do kedy" a dôvod sa kopírujú, aby sa neskôr nemenili."""

    class Result(models.TextChoices):
        PRESENT = "present", "Prítomný"
        ABSENT = "absent", "Chýba"
        HOME = "home", "Doma"
        ON_PASS = "on_pass", "Na priepustke"

    check_obj = models.ForeignKey(AttendanceCheck, on_delete=models.CASCADE, related_name="entries")
    student = models.ForeignKey(
        "accounts.Student", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    student_name = models.CharField("meno", max_length=150)
    result = models.CharField("výsledok", max_length=20, choices=Result.choices)
    pass_until = models.DateTimeField("do kedy", null=True, blank=True)
    reason = models.CharField("dôvod", max_length=255, blank=True, default="")

    class Meta:
        verbose_name = "riadok kontroly"
        verbose_name_plural = "riadky kontroly"
        ordering = ["student_name"]

    def __str__(self) -> str:
        return f"{self.student_name}: {self.get_result_display()}"
