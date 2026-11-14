import pytest
from django.urls import reverse

from accounts.models import User
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, make_user, select_educator

pytestmark = pytest.mark.django_db


class TestNavigation:
    def test_educator_can_log_out_from_more_page(self, client):
        """Na mobile nie je bocne menu, odhlasenie musi byt aj na stranke Viac."""
        client.force_login(make_group().educator)
        html = client.get(reverse("educator:more")).content.decode()
        assert html.count(f'action="{reverse("logout")}"') >= 2  # bocne menu + zoznam Viac

    def test_staffroom_pages_have_logout_and_notifications(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        html = staffroom_client.get(reverse("staffroom:summary")).content.decode()
        assert f'action="{reverse("logout")}"' in html
        assert f'href="{reverse("notifications")}"' in html

    def test_admin_menu_has_no_forbidden_links(self, client):
        make_group()
        admin_user = make_user(User.Role.ADMIN, is_staff=True, is_superuser=True)
        client.force_login(admin_user)
        html = client.get(reverse("educator:overview")).content.decode()
        assert f'href="{reverse("educator:more")}"' not in html
        assert reverse("admin:index") in html
        assert reverse("gate:board") in html and reverse("staffroom:select") in html
        assert "Administrátor" in html

    def test_admin_site_links_back_to_app(self, client):
        client.force_login(make_user(User.Role.ADMIN, is_staff=True, is_superuser=True))
        html = client.get(reverse("admin:index")).content.decode()
        assert reverse("educator:overview") in html

    def test_wrong_role_gets_friendly_403(self, client):
        client.force_login(make_student().user)
        response = client.get(reverse("gate:board"))
        assert response.status_code == 403
        html = response.content.decode()
        assert "Sem nemáš prístup" in html and 'href="/"' in html

    def test_unknown_page_gets_friendly_404(self, client):
        response = client.get("/nic-take-tu-nie-je/")
        assert response.status_code == 404
        assert "Stránka sa nenašla" in response.content.decode()

    def test_staffroom_pass_list_shows_student_name(self, staffroom_client):
        student = make_student(first_name="Adam", last_name="Baláž")
        create_pass(student, valid_from=at(16), valid_to=at(18), destination="Kino",
                    created_by=student.group.educator)  # fmt: skip
        select_educator(staffroom_client, make_educator())
        html = staffroom_client.get(reverse("staffroom:summary")).content.decode()
        assert "Baláž Adam" in html.split("Priepustky s časom a dôvodom")[1].split("<form")[0]


def test_login_has_no_marketing_copy(client):
    html = client.get(reverse("login")).content.decode()

    assert "bez papiera" not in html
    assert "ťuknutím" not in html
    assert "Školský internát Poprad" in html


def test_gate_rows_have_no_avatar(client):
    make_student()
    client.force_login(make_user(User.Role.GATEKEEPER))

    html = client.get(reverse("gate:board")).content.decode()

    assert 'class="avatar' not in html


def test_educator_overview_keeps_only_own_avatar(client):
    educator = make_educator()
    make_student(group=make_group(educator=educator))
    client.force_login(educator)

    html = client.get(reverse("educator:overview")).content.decode()

    assert html.count('class="avatar') == 1  # len vychovavatel v bocnom menu
