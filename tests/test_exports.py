from datetime import timedelta
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from accounts.models import User
from attendance.models import AttendanceEntry
from attendance.services import submit_check
from core.exports import day_report, export_day_pdf, export_day_xlsx
from passes.services import create_pass
from tests.factories import make_educator, make_group, make_student, make_user

pytestmark = pytest.mark.django_db
R = AttendanceEntry.Result


@pytest.fixture
def day_data():
    educator = make_educator()
    group = make_group(name="Skupina A", educator=educator)
    s1 = make_student(group=group, first_name="Ján", last_name="Prítomný")
    s2 = make_student(group=group, first_name="Eva", last_name="Chýbajúca")
    s3 = make_student(group=group, first_name="Ivan", last_name="Vonku")
    now = timezone.now()
    create_pass(
        s3,
        valid_from=now - timedelta(minutes=30),
        valid_to=now + timedelta(hours=2),
        destination="Tréning",
        created_by=educator,
    )
    submit_check(group, timezone.localdate(), {s1.pk: R.PRESENT, s2.pk: R.ABSENT}, by=educator)
    return timezone.localdate()


def test_day_report_contains_passes(day_data):
    report = day_report(day_data)
    assert report["summary"]["total"]["present"] == 1
    assert any("Vonku Ivan" in row[0] for row in report["passes"])


def test_excel_has_correct_numbers(day_data):
    wb = load_workbook(BytesIO(export_day_xlsx(day_data)))
    assert wb.sheetnames == ["Súhrn", "Priepustky", "Odchody domov", "Pohyby"]
    summary = list(wb["Súhrn"].iter_rows(values_only=True))
    group_row = next(r for r in summary if r[0] == "Skupina A")
    # skupina, odovzdaná, celkom, prítomní, doma, na priepustke, chýba
    assert group_row[2:] == (3, 1, 0, 1, 1)
    total_row = next(r for r in summary if r[0] == "Spolu")
    assert total_row[3] == 1
    passes = list(wb["Priepustky"].iter_rows(values_only=True))
    assert any(r[0] == "Vonku Ivan" and r[5] == "Tréning" for r in passes)


def test_pdf_is_valid(day_data):
    pdf = export_day_pdf(day_data)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_export_views(client, day_data):
    client.force_login(make_user(User.Role.STAFFROOM))
    session = client.session
    session["staffroom_educator_id"] = make_educator().pk
    session["staffroom_last_seen"] = 9e12  # ďaleko v budúcnosti – nezamkne sa
    session.save()

    xlsx = client.get(reverse("staffroom:export_xlsx"), {"date": day_data.isoformat()})
    pdf = client.get(reverse("staffroom:export_pdf"), {"date": day_data.isoformat()})

    assert xlsx.status_code == 200
    assert "spreadsheetml" in xlsx["Content-Type"]
    assert f"sipop-{day_data.isoformat()}.xlsx" in xlsx["Content-Disposition"]
    assert pdf["Content-Type"] == "application/pdf"


def test_export_requires_staffroom(client):
    client.force_login(make_educator())
    assert client.get(reverse("staffroom:export_pdf")).status_code == 403
