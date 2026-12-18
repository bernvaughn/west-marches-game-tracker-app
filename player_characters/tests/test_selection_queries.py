"""selected_character picks in one query and seeds the request memo (U562)."""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Membership
from player_characters.models import Character, SelectedCharacter
from player_characters.selection import selected_character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U562")]


def _char(club, user, name, *, dead=False, archived=False):
    return Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=user, club=club),
        name=name,
        died_on=date(2026, 1, 1) if dead else None,
        archived_at=timezone.now() if archived else None,
    )


def _req(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)
    return request


def _store(character):
    SelectedCharacter.objects.create(membership=character.owner, character=character)


def test_stored_pick_wins(rf, club, player):
    _char(club, player, "Aria")
    wren = _char(club, player, "Wren")
    _store(wren)
    assert selected_character(_req(rf, player, club)) == wren


def test_stored_archived_pick_still_wins(rf, club, player):
    _char(club, player, "Aria")
    old = _char(club, player, "Zed", archived=True)
    _store(old)
    assert selected_character(_req(rf, player, club)) == old


def test_one_character(rf, club, player):
    only = _char(club, player, "Aria", dead=True)
    assert selected_character(_req(rf, player, club)) == only


def test_living_before_dead(rf, club, player):
    _char(club, player, "Aria", dead=True)
    wren = _char(club, player, "Wren")
    assert selected_character(_req(rf, player, club)) == wren


def test_archived_only(rf, club, player):
    first = _char(club, player, "Aria", archived=True)
    _char(club, player, "Wren", archived=True)
    assert selected_character(_req(rf, player, club)) == first


def test_archived_skipped_when_a_live_one_exists(rf, club, player):
    _char(club, player, "Aria", archived=True)
    wren = _char(club, player, "Wren")
    assert selected_character(_req(rf, player, club)) == wren


def test_no_characters(rf, club, player):
    assert selected_character(_req(rf, player, club)) is None


def test_one_query_with_a_stored_pick(rf, club, player):
    _char(club, player, "Aria")
    _store(_char(club, player, "Wren"))
    request = _req(rf, player, club)
    with CaptureQueriesContext(connection) as ctx:
        chosen = selected_character(request)
        chosen.owner.user_id  # noqa: B018 - owner is already loaded
    assert len(ctx) == 1
