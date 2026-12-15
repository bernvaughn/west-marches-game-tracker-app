"""Attendance, downtime points and newsletter lines show every class (U358)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_options.models import CharacterClass
from newsletter.access import get_or_create_draft
from newsletter.core import to_club_local
from newsletter.post_content import build
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character, CharacterAddedClass, CharacterStatusChange

pytestmark = [pytest.mark.django_db, pytest.mark.story("U358")]


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


def _single(club, owner, char_class, name="Solo"):
    return Character.objects.create(
        club=club, owner=owner, name=name, level=5, class_option=char_class, char_class="Fighter"
    )


def _multi(club, owner, char_class, wizard, name="Multi"):
    c = Character.objects.create(
        club=club, owner=owner, name=name, level=5, class_option=char_class, char_class="Fighter"
    )
    CharacterAddedClass.objects.create(character=c, character_class=wizard, levels=2)
    return c


@pytest.fixture
def member(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def play_session(club, game_master):
    return PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() - timedelta(days=1)
    )


def _attendance_get(client, club, session):
    url = reverse("play_sessions:attendance", kwargs={"club_slug": club.slug, "pk": session.pk})
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(url)
    assert resp.status_code == 200
    return resp.content.decode(), len(ctx)


def test_attendance_shows_every_class(
    club, login, game_master, member, play_session, char_class, wizard
):
    PlayerRSVP.objects.create(
        session=play_session, member=member, answer=PlayerRSVP.Answer.YES, answered_by=game_master
    )
    _single(club, member, char_class)
    _multi(club, member, char_class, wizard)
    client = login(game_master)
    html, _ = _attendance_get(client, club, play_session)
    assert "Fighter 3 / Wizard 2" in html
    assert "Fighter</span>" in html or "Fighter\n" in html


def test_attendance_query_count_is_flat(
    club, login, game_master, member, play_session, char_class, wizard
):
    PlayerRSVP.objects.create(
        session=play_session, member=member, answer=PlayerRSVP.Answer.YES, answered_by=game_master
    )
    _multi(club, member, char_class, wizard, name="M1")
    client = login(game_master)
    _attendance_get(client, club, play_session)
    _, one = _attendance_get(client, club, play_session)
    _multi(club, member, char_class, wizard, name="M2")
    _multi(club, member, char_class, wizard, name="M3")
    _, three = _attendance_get(client, club, play_session)
    assert three == one


def _points_get(client, club):
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(reverse("downtime:points_award", args=[club.slug]))
    assert resp.status_code == 200
    return resp.content.decode(), len(ctx)


def test_points_page_shows_every_class(club, login, game_master, member, char_class, wizard):
    _single(club, member, char_class)
    _multi(club, member, char_class, wizard)
    client = login(game_master)
    html, _ = _points_get(client, club)
    assert "<td>Fighter 3 / Wizard 2</td>" in html
    assert "<td>Fighter</td>" in html


def test_points_page_query_count_is_flat(club, login, game_master, member, char_class, wizard):
    _multi(club, member, char_class, wizard, name="M1")
    client = login(game_master)
    _points_get(client, club)
    _, one = _points_get(client, club)
    _multi(club, member, char_class, wizard, name="M2")
    _multi(club, member, char_class, wizard, name="M3")
    _, three = _points_get(client, club)
    assert three == one


def test_newsletter_death_lines_show_every_class(
    club, login, game_master, member, char_class, wizard
):
    session = PlaySession.objects.create(
        club=club, title="NL", starts_at=timezone.now() + timedelta(days=1)
    )
    day = to_club_local(club, session.starts_at).date()
    for ch, note in (
        (_single(club, member, char_class), "one"),
        (_multi(club, member, char_class, wizard), "two"),
    ):
        CharacterStatusChange.objects.create(
            character=ch, kind=CharacterStatusChange.Kind.DIED, date=day, note=note
        )
    issue, _ = get_or_create_draft(session, "post")
    details = {
        i["detail"] for s in build(issue)["sections"] if s["key"] == "deaths" for i in s["items"]
    }
    assert details == {"Level 5 Fighter: one", "Level 5 Fighter 3 / Wizard 2: two"}

    url = reverse("newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk})
    resp = login(game_master).get(url)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Level 5 Fighter 3 / Wizard 2: two" in html
    assert "Level 5 Fighter: one" in html
