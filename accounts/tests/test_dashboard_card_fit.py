"""Dashboard cards fit their content and hide when empty (U512)."""

import re

import pytest
from django.urls import reverse

from accounts.models import Membership
from player_items.models import PlayerNotice


def _root_hidden(html, card_id):
    """Return True when the card root tag carries the `hidden` attribute."""
    match = re.search(rf'<div\s+id="{card_id}"[^>]*>', html)
    assert match, f"{card_id} root not found"
    return bool(re.search(r"\shidden\s*(>|\s)", match.group(0)))


def _dashboard(client, slug):
    resp = client.get(reverse("accounts:player_dashboard", args=[slug]))
    assert resp.status_code == 200
    return resp.content.decode()


@pytest.mark.story("U512")
@pytest.mark.django_db
def test_notices_card_hidden_when_empty(club, player, character, login):
    html = _dashboard(login(player), club.slug)
    assert _root_hidden(html, "dashboard-card-notices")


@pytest.mark.story("U512")
@pytest.mark.django_db
def test_notices_card_shown_with_notice(club, player, character, login):
    membership = Membership.objects.get(user=player, club=club)
    PlayerNotice.objects.create(
        club=club,
        membership=membership,
        character=character,
        kind="item_promoted",
        text="Your Iron Sword was promoted to uncommon.",
    )
    html = _dashboard(login(player), club.slug)
    assert not _root_hidden(html, "dashboard-card-notices")
