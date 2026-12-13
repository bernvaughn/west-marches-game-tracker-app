"""Tests for the pets sheet panel (U277).

Covers:
- Active pet panel shows symbol, name, kind and boon exactly plus a corral link.
- Boon with quotes and punctuation shows as written (escaped HTML).
- Owned pets but none active: "No active pet" and a corral link.
- No pets: no data-sheet-section="pets" in the sheet.
- Sold and removed pets only: no panel.
- Pets feature off: no panel even with an active pet.
- Sheet numbers (coin total, weight, ability scores) unchanged by adding a pet.
- sheet_context returns None or {"pet": ...}.
- Another character's active pet does not show.
"""

import re

import pytest
from django.test import RequestFactory
from django.urls import reverse
from django.utils.html import escape

from pets.models import Pet
from pets.sheet import sheet_context

pytestmark = [pytest.mark.django_db, pytest.mark.story("U277")]


def u(viewname, club, *args):
    return reverse(viewname, args=[club.slug, *args])


def sheet_url(club, character):
    return u("characters:detail", club, character.pk)


def make_pet(
    character,
    name="Nibbles",
    kind="cat",
    symbol="\U0001f431",
    boon="",
    active=True,
    status="owned",
    sale_coins_cp=None,
    sale_percent=None,
):
    return Pet.objects.create(
        character=character,
        name=name,
        kind=kind,
        symbol=symbol,
        boon=boon,
        is_active=active,
        status=status,
        sale_coins_cp=sale_coins_cp,
        sale_percent=sale_percent,
    )


def _numbers(html):
    """Return the sheet's coin spans and ability scores as a list of strings."""
    return re.findall(r'<span class="wm-sheet-ability-score">(\d+)</span>', html) + re.findall(
        r'<span class="coin coin-[a-z]+">([^<]+)</span>', html
    )


def test_active_pet_panel_shows_symbol_name_kind_boon_and_corral_link(
    club, login, player, character
):
    """An active pet shows symbol, name, kind, boon and a corral link on the sheet."""
    make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", boon="Brave and loyal.")

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert "\U0001f431" in html
    assert "Nibbles" in html
    assert "cat" in html
    assert "Brave and loyal." in html
    assert reverse("pets:corral", args=[club.slug]) in html
    assert 'data-sheet-section="pets"' in html


def test_boon_shows_as_written_with_quotes_and_punctuation(club, login, player, character):
    """A boon with quotes and punctuation shows as written (escaped HTML)."""
    boon = 'He says "hi!" & runs.'
    make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", boon=boon)

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert escape(boon) in html
    assert "&quot;hi!&quot; &amp; runs." in html


def test_owned_pets_but_none_active_shows_no_active_pet_and_corral_link(
    club, login, player, character
):
    """Owned pets with none active show "No active pet" and a corral link."""
    make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", active=False)

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert "No active pet" in html
    assert reverse("pets:corral", args=[club.slug]) in html
    assert "Nibbles" not in html


def test_no_pets_shows_no_panel(club, login, player, character):
    """A character with no pets shows no data-sheet-section="pets" panel."""
    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert 'data-sheet-section="pets"' not in html


def test_sold_and_removed_pets_only_show_no_panel(club, login, player, character):
    """Sold and removed pets only: no panel (they are not "owned")."""
    make_pet(
        character,
        name="Nibbles",
        kind="cat",
        symbol="\U0001f431",
        status="sold",
        active=False,
        sale_coins_cp=100,
        sale_percent=50,
    )
    make_pet(
        character, name="Tiny", kind="mouse", symbol="\U0001f42d", status="removed", active=False
    )

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert 'data-sheet-section="pets"' not in html


def test_pets_feature_off_hides_panel(club, club_features_off, login, player, character):
    """With the pets feature off, no panel shows even with an active pet."""
    club_features_off(club, "pets")
    make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", boon="Brave and loyal.")

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert 'data-sheet-section="pets"' not in html
    assert "Brave and loyal." not in html


def test_sheet_numbers_unchanged_by_adding_a_pet(club, login, player, character):
    """Coin total, weight and ability scores are unchanged by adding a pet."""
    c = login(player)
    before = c.get(sheet_url(club, character)).content.decode()

    make_pet(
        character,
        name="Nibbles",
        kind="cat",
        symbol="\U0001f431",
        boon="+5 Strength",
    )

    after = c.get(sheet_url(club, character)).content.decode()

    assert _numbers(before) == _numbers(after)

    # The panel itself is the only addition.
    assert 'data-sheet-section="pets"' not in before
    assert 'data-sheet-section="pets"' in after
    assert "+5 Strength" in after


def test_sheet_context_returns_none_when_no_owned_pet(club, player, character):
    """sheet_context returns None when the character has no owned pets."""
    request = RequestFactory().get(f"/c/{club.slug}/")
    request.club = club
    assert sheet_context(request, character) is None


def test_sheet_context_returns_active_pet_or_none(club, player, character):
    """sheet_context returns {"pet": active_pet} when pets are owned."""
    request = RequestFactory().get(f"/c/{club.slug}/")
    request.club = club

    pet = make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", active=True)
    assert sheet_context(request, character) == {"pet": pet}

    make_pet(character, name="Tiny", kind="mouse", symbol="\U0001f42d", active=False)
    assert sheet_context(request, character) == {"pet": pet}


def test_another_character_active_pet_does_not_show(club, login, player, character):
    """Another character's active pet does not show on this character's sheet."""
    from player_characters.models import Character

    owner = character.owner
    other_character = Character.objects.create(club=club, owner=owner, name="Other")
    make_pet(other_character, name="Not here", kind="cat", symbol="\U0001f431", boon="Secret.")
    make_pet(character, name="Nibbles", kind="cat", symbol="\U0001f431", boon="Brave.")

    c = login(player)
    html = c.get(sheet_url(club, character)).content.decode()

    assert "Nibbles" in html
    assert "Brave." in html
    assert "Not here" not in html
    assert "Secret." not in html
