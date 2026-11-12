from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Používateľ systému. Rola určuje, čo vidí a čo smie robiť."""

    class Role(models.TextChoices):
        STUDENT = "student", "Žiak"
        EDUCATOR = "educator", "Vychovávateľ"
        GATEKEEPER = "gatekeeper", "Vrátnik"
        STAFFROOM = "staffroom", "Zborovňa"
        ADMIN = "admin", "Administrátor"

    role = models.CharField("rola", max_length=20, choices=Role.choices, default=Role.STUDENT)
    # Voliteľný PIN pre výber mena v zborovni (uložený ako hash, nie ako text)
    staffroom_pin = models.CharField("PIN pre zborovňu", max_length=128, blank=True, default="")

    class Meta:
        verbose_name = "používateľ"
        verbose_name_plural = "používatelia"
        ordering = ["last_name", "first_name"]

    def __str__(self) -> str:
        full = f"{self.last_name} {self.first_name}".strip()
        return full or self.username

    @property
    def is_educator(self) -> bool:
        return self.role == self.Role.EDUCATOR

    def set_staffroom_pin(self, pin: str) -> None:
        self.staffroom_pin = make_password(pin) if pin else ""

    def check_staffroom_pin(self, pin: str) -> bool:
        if not self.staffroom_pin:
            return True  # PIN nie je nastavený
        return check_password(pin, self.staffroom_pin)


class Group(models.Model):
    """Výchovná skupina. Má jedného vlastného vychovávateľa."""

    name = models.CharField("názov", max_length=50, unique=True)
    educator = models.ForeignKey(
        User,
        verbose_name="vychovávateľ",
        on_delete=models.PROTECT,
        related_name="own_groups",
        limit_choices_to={"role": User.Role.EDUCATOR},
    )

    class Meta:
        verbose_name = "výchovná skupina"
        verbose_name_plural = "výchovné skupiny"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Room(models.Model):
    number = models.CharField("číslo izby", max_length=10, unique=True)

    class Meta:
        verbose_name = "izba"
        verbose_name_plural = "izby"
        ordering = ["number"]

    def __str__(self) -> str:
        return self.number


class Student(models.Model):
    """Profil žiaka – doplnok k používateľovi s rolou student."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student")
    group = models.ForeignKey(
        Group, verbose_name="skupina", on_delete=models.PROTECT, related_name="students"
    )
    room = models.ForeignKey(
        Room,
        verbose_name="izba",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
    )

    class Meta:
        verbose_name = "žiak"
        verbose_name_plural = "žiaci"
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self) -> str:
        return str(self.user)

    @property
    def full_name(self) -> str:
        return str(self.user)

    @property
    def last_event(self):
        """Posledný StatusEvent žiaka alebo None."""
        return self.status_events.order_by("-created_at", "-id").first()

    @property
    def current_status(self) -> str:
        """Aktuálny stav = stav z posledného eventu. Bez eventu je žiak na internáte."""
        from attendance.models import StatusEvent

        event = self.last_event
        return event.status if event else StatusEvent.Status.IN_DORM


class CoverageQuerySet(models.QuerySet):
    def active_at(self, moment):
        return self.filter(valid_from__lte=moment, valid_to__gt=moment)

    def overlapping(self, start, end):
        return self.filter(valid_from__lt=end, valid_to__gt=start)


class Coverage(models.Model):
    """Dočasné oprávnenie konať za skupinu (suplovanie, neskôr aj iné poverenia).

    Platí len v intervale <valid_from, valid_to). Po skončení prístup sám zaniká.
    """

    class Source(models.TextChoices):
        MANUAL = "manual", "Zvolený vychovávateľom"
        AUTO = "auto", "Pridelený automaticky"
        STAFFROOM = "staffroom", "Pridelený zborovňou/adminom"

    grantee = models.ForeignKey(
        User, verbose_name="zástup", on_delete=models.CASCADE, related_name="coverages"
    )
    group = models.ForeignKey(
        Group, verbose_name="skupina", on_delete=models.CASCADE, related_name="coverages"
    )
    valid_from = models.DateTimeField("od")
    valid_to = models.DateTimeField("do")
    source = models.CharField("spôsob", max_length=20, choices=Source.choices)
    absence = models.ForeignKey(
        "Absence",
        verbose_name="neprítomnosť",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="coverages",
    )
    created_by = models.ForeignKey(
        User, verbose_name="vytvoril", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField("vytvorené", auto_now_add=True)

    objects = CoverageQuerySet.as_manager()

    class Meta:
        verbose_name = "suplovanie"
        verbose_name_plural = "suplovania"
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__gt=models.F("valid_from")),
                name="coverage_to_after_from",
            )
        ]

    def __str__(self) -> str:
        return f"{self.grantee} supluje {self.group}"


class AbsenceQuerySet(models.QuerySet):
    def overlapping(self, start, end):
        return self.filter(start__lt=end, end__gt=start)


class Absence(models.Model):
    """Neprítomnosť vychovávateľa (zadá on sám, zborovňa alebo admin)."""

    educator = models.ForeignKey(
        User, verbose_name="vychovávateľ", on_delete=models.CASCADE, related_name="absences"
    )
    start = models.DateTimeField("od")
    end = models.DateTimeField("do")
    note = models.CharField("poznámka", max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        User, verbose_name="zadal", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField("vytvorené", auto_now_add=True)

    objects = AbsenceQuerySet.as_manager()

    class Meta:
        verbose_name = "neprítomnosť"
        verbose_name_plural = "neprítomnosti"
        ordering = ["-start"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")), name="absence_end_after_start"
            )
        ]

    def __str__(self) -> str:
        return f"{self.educator} chýba {self.start:%d.%m.} – {self.end:%d.%m.}"


class PreferredSubstitute(models.Model):
    """Poradie zástupov, ktorých si vychovávateľ želá pri automatickom pridelení."""

    educator = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="preferred_substitutes"
    )
    substitute = models.ForeignKey(
        User, verbose_name="zástup", on_delete=models.CASCADE, related_name="+"
    )
    order = models.PositiveSmallIntegerField("poradie", default=1)

    class Meta:
        verbose_name = "preferovaný zástup"
        verbose_name_plural = "preferovaní zástupovia"
        ordering = ["educator", "order"]
        constraints = [
            models.UniqueConstraint(fields=["educator", "substitute"], name="unique_preferred_pair")
        ]

    def __str__(self) -> str:
        return f"{self.order}. {self.substitute} (pre {self.educator})"
