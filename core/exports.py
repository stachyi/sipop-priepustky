"""Export dňa do Excelu (openpyxl) a PDF (reportlab). Nahrádza papierovú knihu."""

from datetime import date, datetime, time
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from attendance.models import StatusEvent
from attendance.services import daily_summary
from passes.models import HomeDeparture, Pass

SUMMARY_HEAD = ["Skupina", "Odovzdaná", "Celkom", "Prítomní", "Doma", "Na priepustke", "Chýba"]
PASSES_HEAD = ["Žiak", "Skupina", "Od", "Do kedy", "Stav", "Dôvod / kam", "Schválil"]
HOMES_HEAD = ["Žiak", "Skupina", "Odchod", "Návrat", "Poznámka"]
EVENTS_HEAD = ["Čas", "Žiak", "Stav", "Odkiaľ", "Kto", "Za koho (zborovňa)", "Dôvod"]


def _hm(value: datetime | None) -> str:
    return timezone.localtime(value).strftime("%H:%M") if value else ""


def day_report(day: date) -> dict:
    """Všetky údaje dňa ako jednoduché riadky – spoločný zdroj pre Excel aj PDF."""
    summary = daily_summary(day)
    summary_rows = [
        [
            r["group"].name,
            _hm(r["check"].submitted_at) if r["check"] else "čaká",
            r["total"],
            *(r[k] if r[k] is not None else "–" for k in ("present", "home", "on_pass", "absent")),
        ]
        for r in summary["rows"]
    ]
    t = summary["total"]
    summary_rows.append(
        [
            "Spolu",
            f"{t['submitted']} z {len(summary['rows'])}",
            t["total"],
            t["present"],
            t["home"],
            t["on_pass"],
            t["absent"],
        ]
    )

    passes = [
        [
            str(p.student),
            p.student.group.name,
            _hm(p.valid_from),
            _hm(p.valid_to),
            p.get_status_display(),
            p.destination,
            str(p.decided_by or ""),
        ]
        for p in Pass.objects.for_day(day)
        .select_related("student__user", "student__group", "decided_by")
        .order_by("valid_from")
    ]
    homes = [
        [
            str(h.student),
            h.student.group.name,
            h.leave_date.strftime("%d.%m.%Y"),
            h.return_date.strftime("%d.%m.%Y") if h.return_date else "",
            h.note,
        ]
        for h in HomeDeparture.objects.filter(leave_date=day).select_related(
            "student__user", "student__group"
        )
    ]
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day, time.max))
    events = [
        [
            _hm(e.created_at),
            str(e.student),
            e.get_status_display(),
            e.get_source_display(),
            str(e.created_by or "systém"),
            str(e.acting_educator or ""),
            e.reason,
        ]
        for e in StatusEvent.objects.filter(created_at__range=(start, end))
        .select_related("student__user", "created_by", "acting_educator")
        .order_by("created_at")
    ]
    return {"day": day, "summary": summary, "summary_rows": summary_rows, "passes": passes,
            "homes": homes, "events": events}  # fmt: skip


def export_day_xlsx(day: date) -> bytes:
    report = day_report(day)
    wb = Workbook()
    sheets = [
        ("Súhrn", SUMMARY_HEAD, report["summary_rows"]),
        ("Priepustky", PASSES_HEAD, report["passes"]),
        ("Odchody domov", HOMES_HEAD, report["homes"]),
        ("Pohyby", EVENTS_HEAD, report["events"]),
    ]
    for index, (title, head, rows) in enumerate(sheets):
        ws = wb.active if index == 0 else wb.create_sheet()
        assert ws is not None
        ws.title = title
        ws.append(head)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append(row)
        for column in ws.columns:
            width = max(len(str(c.value or "")) for c in column)
            ws.column_dimensions[column[0].column_letter].width = min(width + 2, 50)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def bold_font_path(regular: Path) -> Path:
    """Tučný rez k písmu: arial.ttf -> arialbd.ttf (Windows), DejaVuSans.ttf -> DejaVuSans-Bold.ttf
    (Linux). Ak tučný rez neexistuje, použije sa bežný."""
    for name in (regular.stem + "bd", regular.stem + "-Bold"):
        candidate = regular.with_name(name + regular.suffix)
        if candidate.exists():
            return candidate
    return regular


def _register_font() -> tuple[str, str]:
    """TTF písmo s diakritikou (štandardné PDF písma nemajú č, ľ, ť...)."""
    regular = Path(settings.PDF_FONT_PATH)
    if not regular.exists():
        return "Helvetica", "Helvetica-Bold"  # núdzové riešenie bez diakritiky
    if "SipopFont" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("SipopFont", str(regular)))
        pdfmetrics.registerFont(TTFont("SipopFont-Bold", str(bold_font_path(regular))))
    return "SipopFont", "SipopFont-Bold"


def _table(head: list[str], rows: list[list], font: str, bold: str) -> Table:
    table = Table([head, *rows] if rows else [head, ["–"] + [""] * (len(head) - 1)], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, -1), font, 9),
                ("FONT", (0, 0), (-1, 0), bold, 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7eef8")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c2d1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def export_day_pdf(day: date) -> bytes:
    report = day_report(day)
    font, bold = _register_font()
    styles = getSampleStyleSheet()
    h1 = styles["Title"].clone("h1", fontName=bold, fontSize=16)
    h2 = styles["Heading2"].clone("h2", fontName=bold, fontSize=12)

    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"SIPOP – denný záznam {day:%d.%m.%Y}",
    )
    summary_table = _table(SUMMARY_HEAD, report["summary_rows"], font, bold)
    summary_table.setStyle(TableStyle([("FONT", (0, -1), (-1, -1), bold, 9)]))
    story = [
        Paragraph(f"SIPOP Priepustky – denný záznam {day:%d.%m.%Y}", h1),
        Paragraph("Večerná kontrola po skupinách", h2),
        summary_table,
        Spacer(1, 6 * mm),
        Paragraph("Priepustky", h2),
        _table(PASSES_HEAD, report["passes"], font, bold),
        Spacer(1, 6 * mm),
        Paragraph("Odchody domov", h2),
        _table(HOMES_HEAD, report["homes"], font, bold),
        Spacer(1, 6 * mm),
        Paragraph("Pohyby (zmeny stavu)", h2),
        _table(EVENTS_HEAD, report["events"], font, bold),
    ]
    doc.build(story)
    return out.getvalue()
