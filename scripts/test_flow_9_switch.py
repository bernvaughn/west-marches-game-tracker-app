"""Browser-free test of the character select endpoint.

The Django-level test exercises ``characters:select`` with the test client:
POST with the current character's pk (a no-op re-selection), then POST with
another character's pk, and check that ``SelectedCharacter`` changes and the
response redirects. No browser is involved.
"""

from __future__ import annotations

import pytest
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character, SelectedCharacter

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Django-level test of characters:select (no browser)
# ---------------------------------------------------------------------------


@pytest.fixture
def two(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return (
        Character.objects.create(club=club, owner=owner, name="Aria"),
        Character.objects.create(club=club, owner=owner, name="Wren"),
    )


def test_select_current_pk_is_noop_then_switch_changes_selection(login, club, player, two):
    client = login(player)
    url = reverse("characters:select", args=[club.slug])
    aria, wren = two

    # Re-selecting the current character is a no-op that redirects home;
    # it does not switch to a different character (the dashboard Switch
    # button has this same dead-control behavior, tracked as a bug).
    r = client.post(url, {"character": aria.pk})
    assert r.status_code == 302
    assert r.url == reverse("club_home", args=[club.slug])
    assert SelectedCharacter.objects.get().character == aria

    # Switching to another character updates the stored selection.
    r = client.post(url, {"character": wren.pk})
    assert r.status_code == 302
    assert r.url == reverse("club_home", args=[club.slug])
    assert SelectedCharacter.objects.get().character == wren


def test_select_unsafe_next_goes_home(login, club, player, two):
    client = login(player)
    url = reverse("characters:select", args=[club.slug])
    aria, _ = two
    r = client.post(url, {"character": aria.pk, "next": "https://evil.example/"})
    assert r.status_code == 302
    assert r.url == reverse("club_home", args=[club.slug])


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_9_switch import parse_coins, short_units

    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert parse_coins([text]) == 6000
    assert short_units("5 sp") == "5 sp"
