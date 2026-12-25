"""Unworn armour on the GM roster and the printed table sheet."""

import pytest
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_ac import unworn
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from play_sessions.models import PlaySession
from play_tracker import roster
from player_characters.models import Character

pytestmark = pytest.mark.django_db

BADGE = "Not wearing armour"
NO_ARMOUR = "(no armour worn)"


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


@pytest.fixture
def gm_request(club, game_master):
    req = RequestFactory().get("/")
    req.user, req.club = game_master, club
    req.membership = Membership.objects.get(user=game_master, club=club)
    return req


@pytest.fixture
def armor(club, character):
    set_method(character, "worked")
    item = make_armor(club, "Chain Mail", 16, "none")
    give(character, item)
    return item


def _flag(req, session, character):
    return roster.roster_rows(req, session, [character])[0]["unworn_armour"]


def _roster_page(login, game_master, club, session, character):
    url = reverse("play_tracker:roster", args=[club.slug, session.pk])
    return login(game_master).get(f"{url}?characters={character.pk}").content.decode()


@pytest.mark.story("U1516")
def test_badge_shows_for_unworn_armour_and_clears_when_worn(
    login, game_master, club, session, character, armor, gm_request
):
    assert _flag(gm_request, session, character) is True
    assert BADGE in _roster_page(login, game_master, club, session, character)
    mark(character, armor, "armor")
    assert _flag(gm_request, session, character) is False
    assert BADGE not in _roster_page(login, game_master, club, session, character)


@pytest.mark.story("U1516")
def test_dismissed_item_shows_no_badge(
    login, game_master, club, session, character, armor, gm_request
):
    unworn.dismiss(character, [armor], Membership.objects.get(user=game_master, club=club))
    assert _flag(gm_request, session, character) is False
    assert BADGE not in _roster_page(login, game_master, club, session, character)


@pytest.mark.story("U1516")
def test_roster_query_count_does_not_grow_with_characters(
    club, session, character, armor, gm_request
):
    def count(chars):
        with CaptureQueriesContext(connection) as ctx:
            rows = roster.roster_rows(gm_request, session, chars)
        unworn_queries = [q for q in ctx.captured_queries if "unworngear" in q["sql"].lower()]
        return len(unworn_queries), rows

    one, _ = count([character])
    more = [character]
    for n in range(3):
        other = Character.objects.create(club=club, owner=character.owner, name=f"Extra {n}")
        set_method(other, "worked")
        give(other, make_armor(club, f"Plate {n}", 18, "none"))
        give(other, make_shield(club, f"Shield {n}"))
        more.append(other)
    four, rows = count(more)
    assert [r["unworn_armour"] for r in rows[:4]] == [True] * 4
    assert four == one


@pytest.mark.story("U1517")
def test_table_sheet_marks_ac_until_worn(login, player, club, character, armor):
    url = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    assert NO_ARMOUR in login(player).get(url).content.decode()
    mark(character, armor, "armor")
    assert NO_ARMOUR not in login(player).get(url).content.decode()
