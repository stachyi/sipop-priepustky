import pytest

from attendance.models import StatusEvent
from attendance.services import change_status
from core.audit import log_action
from core.models import AuditLog
from tests.factories import make_educator, make_student

pytestmark = pytest.mark.django_db


class TestStudentStatus:
    def test_student_without_events_is_in_dorm(self):
        student = make_student()
        assert student.current_status == StatusEvent.Status.IN_DORM

    def test_change_status_creates_event_and_updates_current_status(self):
        student = make_student()
        educator = make_educator()

        event = change_status(student, "home", by=educator, source="educator", reason="víkend")

        assert event.pk is not None
        assert event.created_by == educator
        assert student.current_status == "home"
        assert StatusEvent.objects.filter(student=student).count() == 1

    def test_current_status_is_latest_event(self):
        student = make_student()
        educator = make_educator()
        change_status(student, "on_pass", by=educator, source="gatekeeper")
        change_status(student, "in_dorm", by=educator, source="gatekeeper")
        assert student.current_status == "in_dorm"

    def test_change_status_rejects_unknown_status(self):
        student = make_student()
        with pytest.raises(ValueError):
            change_status(student, "vacation", by=None, source="system")


class TestAuditLog:
    def test_log_action_stores_acting_educator(self):
        staffroom = make_educator(username="zborovna-x")
        educator = make_educator(first_name="Jana", last_name="Nová")

        entry = log_action(staffroom, "status_change", "Žiak X", acting_educator=educator)

        assert AuditLog.objects.get() == entry
        assert entry.acting_educator == educator
        assert "Nová" in str(entry)


def test_str_methods():
    student = make_student(first_name="Peter", last_name="Kováč")
    assert str(student) == "Kováč Peter"
    assert str(student.group) == student.group.name
