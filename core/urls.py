"""URL adresy rozdelené podľa rolí. Každá rola má vlastný menný priestor (namespace)."""

from django.urls import path

from accounts import views as accounts_views
from attendance import views as attendance_views
from events import views as events_views
from passes import views as passes_views

from . import views

student_patterns = (
    [
        path("", passes_views.student_home, name="home"),
        path("priepustka/nova/", passes_views.new_pass, name="new_pass"),
        path("odchod-domov/", passes_views.home_departure, name="home_departure"),
        path("priepustky/", passes_views.my_passes, name="passes"),
        path("profil/", passes_views.profile, name="profile"),
        path("akcie/", events_views.student_events, name="events"),
    ],
    "student",
)

educator_patterns = (
    [
        path("", attendance_views.overview, name="overview"),
        path("vecerna-kontrola/", attendance_views.evening_check, name="check"),
        path("viac/", accounts_views.more, name="more"),
        path("viac/zastup/", accounts_views.coverage_new, name="coverage_new"),
        path("viac/nepritomnost/", accounts_views.absence_new, name="absence_new"),
        path("viac/preferovani/", accounts_views.preferred, name="preferred"),
        path("viac/akcie/", events_views.educator_events, name="events"),
        path(
            "viac/suplovanie/<int:pk>/zrusit/",
            accounts_views.coverage_cancel,
            name="coverage_cancel",
        ),
        path("priepustky/", passes_views.educator_passes, name="passes"),
        path("priepustky/nova/", passes_views.new_pass_any, name="new_pass"),
        path("priepustka/<int:pk>/schvalit/", passes_views.approve, name="approve"),
        path("priepustka/<int:pk>/zamietnut/", passes_views.reject, name="reject"),
        path("ziak/<int:pk>/priepustka/", passes_views.create_pass_for, name="create_pass"),
        path("ziak/<int:pk>/doma/", passes_views.set_home_view, name="set_home"),
    ],
    "educator",
)

gate_patterns = (
    [
        path("", attendance_views.gate_board, name="board"),
        path("ziak/<int:pk>/odisiel/", attendance_views.gate_depart, name="depart"),
        path("ziak/<int:pk>/prisiel/", attendance_views.gate_arrive, name="arrive"),
    ],
    "gate",
)

staffroom_patterns = (
    [
        path("", views.staffroom_select, name="select"),
        path("uzamknut/", views.staffroom_lock, name="lock"),
        path("suhrn/", views.staffroom_summary, name="summary"),
        path("ziaci/", views.staffroom_students, name="students"),
        path("ziak/<int:pk>/stav/", views.staffroom_change_status, name="change_status"),
        path("export.xlsx", views.staffroom_export_xlsx, name="export_xlsx"),
        path("export.pdf", views.staffroom_export_pdf, name="export_pdf"),
        path("suplovanie/", views.staffroom_coverages, name="coverages"),
        path("suplovanie/nepritomnost/", views.staffroom_absence_new, name="absence_new"),
    ],
    "staffroom",
)
