"""Tests for "The story so far" page."""

from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse

from accounts.models import Club, Membership, User
from goals.models import ClubGoal
from play_sessions.models import PlaySession, SessionTable
from player_characters.models import Character

pytestmark = pytest.mark.django_db

BASE = datetime(2026, 1, 3, 18, 0, tzinfo=UTC)


@pytest.fixture
def club():
    return Club.objects.create(name="Story Club", slug="story-club", timezone="UTC")


@pytest.fixture
def member(club):
    user = User.objects.create_user(email="p@test.com", password="pass12345678")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def client_for(login):
    return login


def make(club, n, recap="", **kw):
    return PlaySession.objects.create(
        club=club, title=f"Game {n}", starts_at=BASE + timedelta(days=7 * n), recap=recap, **kw
    )


def url(club):
    return reverse("play_sessions:story", args=[club.slug])


@pytest.mark.story("U1300")
def test_oldest_first_and_skips_empty_and_cancelled(club, member, client_for):
    make(club, 2, "Second night.")
    make(club, 1, "First night.")
    make(club, 3, "")
    make(club, 4, "Cancelled one.", cancelled=True)
    table_session = make(club, 5, "")
    SessionTable.objects.create(session=table_session, recap="Table tale.", gm=member)
    html = client_for(member).get(url(club)).content.decode()
    assert html.index("First night.") < html.index("Second night.") < html.index("Table tale.")
    assert "Game 3" not in html
    assert "Cancelled one." not in html
    assert member.display_name in html


@pytest.mark.story("U1300")
def test_paging_and_latest_link(club, member, client_for):
    for n in range(1, 22):
        make(club, n, f"Recap {n}.")
    c = client_for(member)
    first = c.get(url(club)).content.decode()
    assert "Recap 20." in first and "Recap 21." not in first
    assert "?page=2" in first and "Latest" in first
    second = c.get(url(club) + "?page=2").content.decode()
    assert "Recap 21." in second and "Recap 1." not in second


@pytest.mark.story("U1300")
def test_member_only(club, member, client_for):
    assert client_for(member).get(url(club)).status_code == 200
    outsider = User.objects.create_user(email="o@test.com", password="pass12345678")
    assert client_for(outsider).get(url(club)).status_code in (302, 403, 404)


@pytest.mark.story("U1300")
def test_empty_state(club, member, client_for):
    assert "No recaps yet" in client_for(member).get(url(club)).content.decode()


@pytest.mark.story("U1301")
def test_goal_and_fallen_show_between_sessions(club, member, client_for):
    make(club, 1, "First night.")
    make(club, 2, "Third night.")
    ClubGoal.objects.create(
        club=club, name="Rebuild the bridge", finished_at=BASE + timedelta(days=9)
    )
    owner = Membership.objects.get(user=member)
    Character.objects.create(
        club=club, name="Dead Dan", owner=owner, died_on=(BASE + timedelta(days=10)).date()
    )
    html = client_for(member).get(url(club)).content.decode()
    assert html.index("First night.") < html.index("Rebuild the bridge")
    assert html.index("Dead Dan</a> fell.") < html.index("Third night.")


@pytest.mark.story("U1301")
def test_fallen_hidden_when_graveyard_off(club, member, client_for, club_features_off):
    make(club, 1, "First night.")
    owner = Membership.objects.get(user=member)
    Character.objects.create(club=club, name="Dead Dan", owner=owner, died_on=BASE.date())
    club_features_off(club, "graveyard")
    assert " fell." not in client_for(member).get(url(club)).content.decode()


@pytest.mark.story("U1302")
def test_links_from_calendar_and_dashboard(club, member, client_for):
    c = client_for(member)
    cal = c.get(reverse("play_sessions:calendar", args=[club.slug])).content.decode()
    assert url(club) in cal
    from django.template.loader import render_to_string

    assert url(club) in render_to_string(
        "play_sessions/_dashboard_last_session.html",
        {
            "club": club,
            "provider_context": {"club": club, "last_session": {"session": {"recaps": []}}},
        },
    )


@pytest.mark.story("U1300")
def test_query_count_is_flat(club, member, client_for, django_assert_max_num_queries):
    c = client_for(member)
    for n in range(1, 4):
        make(club, n, f"Recap {n}.")
    c.get(url(club))
    with django_assert_max_num_queries(25):
        c.get(url(club))
    for n in range(4, 11):
        make(club, n, f"Recap {n}.")
    with django_assert_max_num_queries(25):
        c.get(url(club))
