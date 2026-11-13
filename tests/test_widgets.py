"""HTML5 date/time polia musia dostať hodnotu v ISO formáte, inak ich prehliadač zahodí."""

from datetime import date, time

from core.forms import StaffroomStatusForm
from events.views import EventForm
from passes.forms import HomeDepartureForm, PassForm
from tests.factories import make_educator


def test_pass_form_prefills_iso_date():
    html = str(PassForm()["day"])
    assert 'type="date"' in html
    assert 'value="' in html
    value = html.split('value="')[1].split('"')[0]
    assert date.fromisoformat(value)


def test_staffroom_form_prefills_iso_date_and_time():
    form = StaffroomStatusForm()
    day = str(form["day"]).split('value="')[1].split('"')[0]
    assert date.fromisoformat(day)
    t = str(form["time_from"]).split('value="')[1].split('"')[0]
    assert time.fromisoformat(t)


def test_bound_time_and_date_render_iso():
    form = PassForm(initial={"day": date(2026, 11, 13), "time_from": time(16, 5)})
    assert 'value="2026-11-13"' in str(form["day"])
    assert 'value="16:05"' in str(form["time_from"])


def test_home_departure_form_iso_date():
    html = str(HomeDepartureForm()["leave_date"])
    value = html.split('value="')[1].split('"')[0]
    assert date.fromisoformat(value)


def test_event_form_iso(db):
    form = EventForm(user=make_educator(), initial={"date": date(2026, 1, 2), "time": time(9, 0)})
    assert 'value="2026-01-02"' in str(form["date"])
    assert 'value="09:00"' in str(form["time"])
