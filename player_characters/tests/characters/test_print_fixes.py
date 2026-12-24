"""Armour lines, slip pronouns and the empty pack state in the printed HTML."""

import re

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def armoured(club, character):
    items = [
        Item.objects.create(club=club, name="Leather", armor_base_ac=11, armor_dex="full"),
        Item.objects.create(club=club, name="Shield", ac_bonus=2),
    ]
    record(character, "award", [Line(item=i, quantity=1) for i in items])
    return character


@pytest.mark.story("U1038")
@pytest.mark.parametrize("view", ["print_items", "print_session_pack"])
def test_armour_line_prints_ac_once(login, club, player, armoured, view):
    html = login(player).get(reverse(f"characters:{view}", args=[club.slug, armoured.pk])).text
    assert "<p>AC 11 + Dex</p>" in html
    assert "<p>+2 AC</p>" in html
    assert not re.search(r"AC</strong>\s*(AC|\+)", html)


@pytest.mark.story("U1042")
def test_slip_pronouns_share_the_player_line(login, club, player, character):
    character.pronouns = "they/them"
    character.save()
    url = reverse("characters:slips_print", args=[club.slug]) + f"?characters={character.pk}"
    html = login(player).get(url).text
    assert "they/them · played by" in html
    assert "wm-slip-pronouns" not in html


@pytest.mark.story("U1043")
def test_pack_empty_items_note_does_not_print(login, club, player, character):
    url = reverse("characters:print_session_pack", args=[club.slug, character.pk])
    html = login(player).get(url + "?pack=1&items=1").text
    assert re.search(r'<div class="no-print">\s*<div class="wm-empty".*?No items\.', html, re.S)
