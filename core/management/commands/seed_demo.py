"""Naplní databázu ukážkovými dátami. Spustenie opakovane nič nezdvojí."""

from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Group, Room, Student, User
from attendance.models import StatusEvent
from attendance.services import change_status
from events.models import Event
from passes.models import HomeDeparture, Pass

DEMO_PASSWORD = "demo1234"

EDUCATORS = [
    ("novakova", "Jana", "Nováková"),
    ("horvath", "Peter", "Horváth"),
    ("kralova", "Eva", "Kráľová"),
    ("benko", "Martin", "Benko"),  # bez vlastnej skupiny – voľný zástup
]

STUDENT_NAMES = [
    ("Adam", "Baláž"), ("Lucia", "Čierna"), ("Tomáš", "Ďurica"), ("Natália", "Fodorová"),
    ("Jakub", "Gajdoš"), ("Simona", "Hudáková"), ("Michal", "Ivanič"), ("Kristína", "Jurová"),
    ("Filip", "Kollár"), ("Viktória", "Lukáčová"), ("Samuel", "Mikuš"), ("Laura", "Nemcová"),
    ("Dávid", "Oravec"), ("Ema", "Pavlíková"), ("Matej", "Rusnák"), ("Sofia", "Šimková"),
    ("Patrik", "Tóth"), ("Nina", "Urbanová"), ("Marek", "Vavrek"), ("Zuzana", "Žiaková"),
]  # fmt: skip


class Command(BaseCommand):
    help = "Vytvorí ukážkové skupiny, žiakov, vychovávateľov a priepustky (len pre vývoj)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force", action="store_true", help="Spustiť aj keď DEBUG=False (napr. v testoch)."
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("seed_demo je len pre vývoj (DEBUG=True). Inak použi --force.")

        self._user("admin", "Admin", "Systému", User.Role.ADMIN, superuser=True)
        self._user("vratnik", "Jozef", "Vrátnik", User.Role.GATEKEEPER)
        self._user("zborovna", "Zborovňa", "", User.Role.STAFFROOM)
        educators = [self._user(u, f, last, User.Role.EDUCATOR) for u, f, last in EDUCATORS]

        groups = [
            Group.objects.get_or_create(name=f"{i}. skupina", defaults={"educator": edu})[0]
            for i, edu in enumerate(educators[:3], start=1)
        ]

        for i, (first, last) in enumerate(STUDENT_NAMES, start=1):
            user = self._user(f"ziak{i:02d}", first, last, User.Role.STUDENT)
            room, _ = Room.objects.get_or_create(number=str(100 + (i + 1) // 2))
            Student.objects.get_or_create(
                user=user, defaults={"group": groups[(i - 1) % 3], "room": room}
            )

        self._sample_passes(educators[0])
        self._sample_events_and_statuses(educators[0], groups)
        self.stdout.write(
            self.style.SUCCESS(f"Demo dáta pripravené. Heslo všetkých: {DEMO_PASSWORD}")
        )

    def _user(self, username, first, last, role, superuser=False) -> User:
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first,
                "last_name": last,
                "role": role,
                "email": f"{username}@sipop.local",
                "is_staff": superuser,
                "is_superuser": superuser,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    def _sample_passes(self, educator: User) -> None:
        if Pass.objects.exists():
            return
        today = timezone.localdate()

        def at(hour: int, minute: int = 0):
            return timezone.make_aware(datetime.combine(today, time(hour, minute)))

        students = list(Student.objects.select_related("user").order_by("user__username")[:4])
        Pass.objects.create(
            student=students[0],
            valid_from=at(16),
            valid_to=at(18),
            destination="Obchod Tesco",
            note="nákup potravín",
            created_by=students[0].user,
        )
        Pass.objects.create(
            student=students[1],
            valid_from=at(16, 30),
            valid_to=at(17, 45),
            destination="Tréning – futbal",
            status=Pass.State.APPROVED,
            decided_by=educator,
            decided_at=timezone.now(),
            created_by=students[1].user,
        )
        Pass.objects.create(
            student=students[2],
            valid_from=at(20, 15),
            valid_to=at(21, 30),
            destination="Kino",
            status=Pass.State.REJECTED,
            decision_reason="Zajtra písomka.",
            decided_by=educator,
            decided_at=timezone.now(),
            created_by=students[2].user,
        )
        Pass.objects.create(
            student=students[3],
            valid_from=at(16) + timedelta(days=1),
            valid_to=at(17) + timedelta(days=1),
            destination="Lekár",
            created_by=students[3].user,
        )

    def _sample_events_and_statuses(self, educator: User, groups: list[Group]) -> None:
        """Kolektívky a niekoľko stavov (doma, odchod domov), aby obrazovky neboli prázdne."""
        today = timezone.localdate()
        if not Event.objects.exists():
            collective = Event.objects.create(
                kind=Event.Kind.COLLECTIVE,
                title="Kolektívka",
                date=today,
                time=time(21, 0),
                place="Študovňa",
                created_by=educator,
            )
            collective.groups.set(groups[:1])
            action = Event.objects.create(
                kind=Event.Kind.ACTION,
                title="Turnaj vo florbale",
                date=today + timedelta(days=2),
                time=time(18, 0),
                place="Telocvičňa",
                created_by=educator,
            )
            action.groups.set(groups[:2])

        for username, reason in (("ziak05", "Víkend doma"), ("ziak09", "Choroba")):
            student = Student.objects.get(user__username=username)
            if not student.status_events.exists():
                change_status(
                    student, StatusEvent.Status.HOME, by=educator, source="educator", reason=reason
                )
        student = Student.objects.get(user__username="ziak07")
        if not student.home_departures.exists():
            HomeDeparture.objects.create(
                student=student,
                leave_date=today,
                leave_time=time(15, 30),
                return_date=today + timedelta(days=3),
                note="Lekár doma",
                created_by=student.user,
            )
