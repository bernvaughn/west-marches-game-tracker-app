"""A dead character on the player dashboard (U1457)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_ready import build_ready
from accounts.models import Membership
from accounts.tests.test_dashboard_ready import _provider_request
from player_characters.life import mark_dead

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1457")]

GONE = ("Level up ready", "Spend your downtime points", "Visit the Town")


def _keys(club, player, character):
    membership = Membership.objects.get(user=player, club=club)
    ready = build_ready(
        _provider_request(club, player), club, character, membership, timezone.now()
    )
    return {row["key"] for row in ready["rows"]}


def _page(login, club, player):
    r = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert r.status_code == 200
    return r.content.decode()


def test_dead_character_page_shows_death_and_new_character_link(club, player, character, login):
    character.xp = 100000
    character.save()
    mark_dead(
        character,
        by=Membership.objects.get(user=player, club=club),
        note="Fell in the pit",
    )
    body = _page(login, club, player)
    assert "Died on" in body
    assert "Fell in the pit" in body
    assert reverse("characters:guided", args=[club.slug]) in body
    for text in GONE:
        assert text not in body


def test_dead_character_has_no_prompt_rows(club, player, character):
    character.xp = 100000
    character.save()
    mark_dead(character, by=Membership.objects.get(user=player, club=club))
    character.refresh_from_db()
    after = _keys(club, player, character)
    assert not after & {"level_up", "downtime", "town"}


def test_living_character_page_has_no_death_block(club, player, character, login):
    body = _page(login, club, player)
    assert "Died on" not in body
    assert "Make a new character" not in body
