from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Coverage
from accounts.services import create_coverage
from passes.services import create_pass
from tests.factories import at, make_educator, make_group, make_student, select_educator

pytestmark = pytest.mark.django_db


def _query_count(client, url) -> int:
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx)


class TestListQueries:
    """Pocet SQL dotazov nesmie rast s poctom riadkov (N+1)."""

    def test_overview_pending_requests(self, client):
        group = make_group()
        client.force_login(group.educator)
        url = reverse("educator:overview")

        def add_pending():
            student = make_student(group=group)
            create_pass(student, valid_from=at(16, days=1), valid_to=at(18, days=1),
                        destination="Mesto", created_by=student.user)  # fmt: skip

        add_pending()
        before = _query_count(client, url)
        for _ in range(4):
            add_pending()
        assert _query_count(client, url) == before

    def test_educator_passes(self, client):
        group = make_group()
        client.force_login(group.educator)
        url = reverse("educator:passes")
        student = make_student(group=group)
        create_pass(student, valid_from=at(16), valid_to=at(18), destination="A",
                    created_by=student.user)  # fmt: skip
        before = _query_count(client, url)
        for _ in range(4):
            create_pass(make_student(group=group), valid_from=at(16), valid_to=at(18),
                        destination="B", created_by=group.educator)  # fmt: skip
        assert _query_count(client, url) == before

    def test_staffroom_coverages(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        url = reverse("staffroom:coverages")
        now = timezone.now()

        def add_coverage():
            group = make_group()
            create_coverage(group, make_educator(), now, now + timedelta(days=1),
                            by=group.educator, source=Coverage.Source.MANUAL)  # fmt: skip

        add_coverage()
        before = _query_count(staffroom_client, url)
        for _ in range(3):
            add_coverage()
        # pribudnu len vychovavatelia vo vybere, nie dotazy
        assert _query_count(staffroom_client, url) == before

    def test_staffroom_summary_groups(self, staffroom_client):
        select_educator(staffroom_client, make_educator())
        url = reverse("staffroom:summary")
        make_student()
        before = _query_count(staffroom_client, url)
        for _ in range(4):
            make_student()  # kazdy v novej skupine
        assert _query_count(staffroom_client, url) == before
