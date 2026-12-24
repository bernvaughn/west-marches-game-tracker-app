"""The Attacks block and the proficiency bonus on the table sheet."""

from dataclasses import replace

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.services import Line, record
from play_tracker import printing
from play_tracker.tests import factories
from play_tracker.tracker import Tracker, tracker_for

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1037")]


def _arm(club, character):
    character.level = 1
    character.strength = 10
    character.dexterity = 16
    character.save()
    dagger = Item.objects.create(
        club=club,
        name="Dagger",
        weapon_category="simple_melee",
        damage_dice="1d4",
        damage_type="piercing",
    )
    mace = Item.objects.create(
        club=club,
        name="Heavy Mace",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="bludgeoning",
    )
    record(character, "award", [Line(item=dagger, quantity=1), Line(item=mace, quantity=1)])


def _get(login, player, club, character):
    url = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    return login(player).get(url).content.decode()


def test_two_weapons_show_attacks_and_proficiency(login, club, player, character):
    _arm(club, character)
    html = _get(login, player, club, character)
    block = html.split("wm-ts-attacks")[1].split("</section>")[0]
    assert "Dagger" in block and "Heavy Mace" in block
    assert "1d4" in block and "to hit" in block
    assert "proficiency +" not in block
    assert "Proficiency" in html


def test_no_weapon_shows_no_attacks_block(login, club, player, character):
    html = _get(login, player, club, character)
    assert "wm-ts-attacks" not in html
    assert "Proficiency" in html


def test_attacks_move_feature_rows_to_the_next_page(club, player):
    owner = Membership.objects.get(user=player, club=club)
    hero = factories.wizard(club, owner)
    for i in range(6):
        factories.feature_with_uses(hero, "long", name=f"Technique {i}")
    tracker = tracker_for(hero)
    base = printing.sheet_context(tracker, None)
    attacks = [
        {
            "name": "Dagger",
            "bonus_text": "+5",
            "damage": "1d4+3 piercing",
            "versatile_damage": "",
            "properties": "Finesse, Light, Thrown 20/60",
            "working": "",
        }
    ] * 6
    armed = printing.sheet_context(replace(tracker, attacks=tuple(attacks)), None)
    rows = lambda ctx, key: sum(len(r) for _, r in ctx[key])  # noqa: E731
    assert rows(armed, "feature_groups_more") > rows(base, "feature_groups_more")


def test_header_without_level_has_no_proficiency():
    assert (
        printing.sheet_context(Tracker(header={}, reference={}, max_hp=None), None)["proficiency"]
        is None
    )
