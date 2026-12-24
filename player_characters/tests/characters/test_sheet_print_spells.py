"""Tests of the spell list on the printed character sheet page."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells import panel_spells
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1044")]

PRINT = "d-none d-print-block"


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _pick(character, spell, key, list_name="spell"):
    CharacterSpell.objects.create(character=character, spell=spell, source_key=key, list=list_name)


def _spell(club, name, level):
    return Spell.objects.create(club=club, name=name, level=level, edition="2024")


def _caster(club, owner):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 5)])
    return character, f"class-{wizard.pk}"


def test_levels_group_and_sort_by_name(club, owner):
    character, key = _caster(club, owner)
    for name, level in [("Shield", 1), ("Alarm", 1), ("Web", 2), ("Light", 0)]:
        _pick(character, _spell(club, name, level), key, "cantrip" if level == 0 else "spell")
    assert panel_spells.print_levels(character) == [
        {"title": "Cantrips", "names": ["Light"]},
        {"title": "1st level", "names": ["Alarm", "Shield"]},
        {"title": "2nd level", "names": ["Web"]},
    ]


def test_pick_of_a_lost_source_is_left_out(club, owner):
    character, key = _caster(club, owner)
    _pick(character, _spell(club, "Alarm", 1), key)
    _pick(character, _spell(club, "Gone", 1), "class-0")
    assert panel_spells.print_levels(character) == [{"title": "1st level", "names": ["Alarm"]}]


def test_no_spells_gives_no_levels(club, owner):
    character, _key = _caster(club, owner)
    assert panel_spells.print_levels(character) == []


@pytest.mark.parametrize("tab", ["overview", "spells"])
def test_sheet_prints_spells_from_any_tab(club, player, owner, login, tab):
    character, key = _caster(club, owner)
    _pick(character, _spell(club, "Alarm", 1), key)
    client = login(player)
    url = reverse("characters:detail", args=[club.slug, character.pk])
    html = client.get(url, {"tab": tab}).content.decode()
    assert f'<section class="wm-sheet-box wm-sheet-full {PRINT}">' in html
    assert "<h3>1st level</h3>" in html
    assert "<li>Alarm</li>" in html


def test_sheet_without_spells_has_no_print_heading(club, player, owner, login):
    character, _key = _caster(club, owner)
    client = login(player)
    html = client.get(reverse("characters:detail", args=[club.slug, character.pk])).content.decode()
    assert PRINT not in html
