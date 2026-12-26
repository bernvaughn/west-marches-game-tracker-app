"""U396: a new member is never Inactive, and People shows a dash for no characters."""

import re

import pytest
from django.urls import reverse
from django.utils.formats import date_format

from accounts import activity
from accounts.models import Club
from accounts.tests.test_activity import _crowd, member, played, session

pytestmark = pytest.mark.django_db


@pytest.fixture
def club():
    return Club.objects.create(name="Club", slug="club")


def _status(club, m):
    m.refresh_from_db()
    return activity.statuses(club, [m])[m.pk]


def _row(html, name):
    rows = re.findall(r"<tr>.*?</tr>", html, flags=re.S)
    return next(r for r in rows if name in r)


def _cell(row, label):
    return re.search(rf'<td[^>]*data-label="{label}"[^>]*>(.*?)</td>', row, flags=re.S).group(1)


@pytest.mark.story("U396")
def test_joined_after_cutoff_is_active_while_new_is_hidden(club):
    session(club, 30)
    session(club, 20)  # second-newest completed session: the cutoff
    # Two of the three members would be New, so New is hidden club-wide.
    _crowd(club, new=2, old=0)
    joined = member(club, "joined", joined=3)
    assert _status(club, joined) == activity.ACTIVE


@pytest.mark.story("U396")
def test_joined_after_cutoff_is_new_while_new_is_shown(club):
    session(club, 30)
    session(club, 20)
    _crowd(club, new=0, old=3)
    joined = member(club, "joined", joined=3)
    assert _status(club, joined) == activity.NEW


@pytest.mark.story("U396")
def test_joined_before_cutoff_and_not_seen_is_still_inactive(club):
    old = session(club, 30)
    session(club, 20)
    session(club, 10)
    regular = member(club, "regular")
    played(club, regular, old)
    absent = member(club, "absent")
    assert _status(club, absent) == activity.INACTIVE


@pytest.mark.story("U396")
def test_people_page_shows_no_inactive_badge_for_a_new_member_while_new_is_hidden(club, client):
    admin = member(club, "admin", joined=3, is_club_admin=True)
    session(club, 30)
    session(club, 20)
    _crowd(club, new=2, old=0)
    member(club, "rowan", joined=0)
    client.force_login(admin.user)
    resp = client.get(reverse("accounts:index", args=[club.slug]), secure=True)
    assert resp.status_code == 200
    assert "Inactive" not in _row(resp.content.decode(), "rowan")


@pytest.mark.story("U396")
def test_people_page_shows_dash_in_empty_characters_cell(club, client):
    admin = member(club, "admin", joined=3, is_club_admin=True)
    with_chars = member(club, "hasone", joined=3)
    played(club, with_chars, session(club, 5))
    member(club, "nochars", joined=3)
    client.force_login(admin.user)
    html = client.get(reverse("accounts:index", args=[club.slug]), secure=True).content.decode()
    assert "—" in _cell(_row(html, "nochars"), "Characters")
    assert "—" not in _cell(_row(html, "hasone"), "Characters")


@pytest.mark.story("U396")
def test_people_page_shows_joined_date_in_shared_format(club, client):
    admin = member(club, "admin", joined=3, is_club_admin=True)
    m = member(club, "dated", joined=9)
    client.force_login(admin.user)
    html = client.get(reverse("accounts:index", args=[club.slug]), secure=True).content.decode()
    expected = date_format(m.created, "DATE_FORMAT")
    assert re.fullmatch(r"\d{1,2} [A-Z][a-z]{2} \d{4}", expected)
    assert _cell(_row(html, "dated"), "Joined").strip() == expected
