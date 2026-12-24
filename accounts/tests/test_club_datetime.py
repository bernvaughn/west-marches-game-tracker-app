from datetime import UTC, datetime

import pytest
from django.template import Context, Template

from accounts.templatetags.club_time import club_datetime

pytestmark = [pytest.mark.django_db, pytest.mark.story("U933")]

LATE = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)  # 24 Dec 21:00 in New York


@pytest.fixture
def eastern(club):
    club.timezone = "America/New_York"
    club.save()
    return club


def test_filter_uses_club_time(eastern):
    out = club_datetime(LATE, eastern)
    assert "24 Dec 2026" in out
    assert "9 p.m." in out or "21:00" in out


def test_filter_edge_cases(eastern):
    assert club_datetime(None, eastern) == ""
    assert club_datetime("", eastern) == ""
    assert club_datetime(LATE, None) == LATE
    naive = datetime(2026, 12, 25, 2, 0)
    assert club_datetime(naive, eastern) == naive


def test_last_used_default_never(eastern):
    tpl = Template('{% load club_time %}{{ v|club_datetime:club|default:"never" }}')
    assert tpl.render(Context({"v": None, "club": eastern})) == "never"


def test_date_spot_uses_club_day(eastern):
    tpl = Template('{% load club_time %}{{ v|club_date:club|date:"j M Y" }}')
    assert tpl.render(Context({"v": LATE, "club": eastern})) == "24 Dec 2026"
    end = datetime(2026, 12, 27, 4, 30, tzinfo=UTC)  # 23:30 on 26 Dec in New York
    assert tpl.render(Context({"v": end, "club": eastern})) == "26 Dec 2026"
