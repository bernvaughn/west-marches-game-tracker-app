"""The "About the characters who played" fold beside the recap."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    TableUpdate,
)
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2436")]

PRIVATE = {
    "personality_traits": "Hums sea shanties",
    "ideals": "Justice for sailors",
    "bonds": "My lost crew",
    "flaws": "Fears the tide",
}
LINE = "Personality notes are private."


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


def _character(club, session, user, name, filled=True):
    member = Membership.objects.get(user=user, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    character = Character.objects.create(club=club, owner=member, name=name)
    if filled:
        character.physical_description = "Red hair <brave>\n" + "Silver boots. " * 40
        character.height_in = 62
        character.weight_lb = 140
        for field, value in PRIVATE.items():
            setattr(character, field, value)
        character.save()
    return character


def _play(session, character, table=None, played=True):
    SessionAttendance.objects.create(
        session=session, character=character, played=played, table=table
    )


def _wrapup(club, session, table=None):
    url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    return f"{url}?table={table.pk}" if table else url


def _review(club, update):
    return reverse(
        "play_sessions:table_update", args=[club.slug, update.table.session_id, update.pk]
    )


@pytest.fixture
def hero(club, session, player):
    character = _character(club, session, player, "Aria")
    _play(session, character)
    return character


@pytest.mark.story("U2436")
@pytest.mark.parametrize("role", ["game_master", "club_admin"])
def test_gm_and_admin_see_everything(request, login, role, club, session, hero):
    html = login(request.getfixturevalue(role)).get(_wrapup(club, session)).content.decode()
    assert "About the characters who played" in html
    fold = html[html.index("data-about-played") - 20 :]
    assert "open" not in fold[: fold.index(">")]
    assert "5 ft 2 in · 140 lb" in html
    assert "Red hair &lt;brave&gt;" in html
    assert all(value in html for value in PRIVATE.values())
    assert LINE in html


@pytest.mark.story("U2436")
def test_guest_gm_sees_only_the_body(club, session, player, other_player, login):
    table = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True, name="Mine")
    character = _character(club, session, other_player, "Bram")
    _play(session, character, table)
    html = login(player).get(_wrapup(club, session, table)).content.decode()
    assert "About the characters who played" in html
    assert "5 ft 2 in · 140 lb" in html
    assert "Red hair" in html
    assert not any(value in html for value in PRIVATE.values())
    assert LINE not in html


@pytest.mark.story("U2436")
def test_player_is_refused(club, session, hero, other_player, login):
    assert login(other_player).get(_wrapup(club, session)).status_code == 403


@pytest.mark.story("U2436")
def test_blank_character_shows_the_name_only_and_empty_fold_hides(
    club, session, hero, other_player, game_master, login
):
    blank = _character(club, session, other_player, "Blank", filled=False)
    _play(session, blank)
    client = login(game_master)
    html = client.get(_wrapup(club, session)).content.decode()
    assert f'data-about-entry="{blank.pk}"' in html
    assert f'data-about-entry="{blank.pk}" data-about-filled' not in html
    hero.physical_description = ""
    hero.height_in = hero.weight_lb = None
    for field in PRIVATE:
        setattr(hero, field, "")
    hero.save()
    assert (
        "About the characters who played" not in client.get(_wrapup(club, session)).content.decode()
    )


@pytest.mark.story("U2436")
def test_review_page_shows_the_fold_and_hides_the_unplayed(
    club, session, player, other_player, game_master, login
):
    guest = other_player
    table = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True, name="Cellar")
    played = _character(club, session, player, "Aria")
    sat_out = _character(club, session, game_master, "Gus")
    _play(session, played, table)
    _play(session, sat_out, table, played=False)
    update = TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.GUEST,
        proposed_by=guest,
        payload={"played": [played.pk], "characters": [], "recap": "They won."},
    )
    html = login(game_master).get(_review(club, update)).content.decode()
    assert "About the characters who played" in html
    assert all(value in html for value in PRIVATE.values())
    assert LINE in html
    unplayed = html[html.index(f'data-about-entry="{sat_out.pk}"') :]
    assert "hidden" in unplayed[: unplayed.index(">")]
