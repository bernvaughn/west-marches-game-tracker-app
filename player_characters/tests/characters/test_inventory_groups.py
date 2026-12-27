import pytest
from django.urls import reverse

from character_ac.tests.factories import make_armor, make_shield, mark
from character_build.attacks import attack_rows
from items.models import Item
from ledger.services import Line, record
from player_characters.favorites import set_favorite
from player_characters.junk import set_junk
from player_characters.sheet import combat_numbers

pytestmark = [pytest.mark.story("U1660"), pytest.mark.django_db]


def give(character, item, quantity=1):
    record(character, "award", [Line(item=item, quantity=quantity)])


def make(club, name, **fields):
    return Item.objects.create(club=club, name=name, **fields)


def sheet(login, player, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url, {"tab": "inventory"})


def groups(resp):
    return {g["key"]: [r["item"].name for r in g["rows"]] for g in resp.context["inventory_groups"]}


@pytest.fixture
def armor(club):
    return make_armor(club, "Leather Armor", 11, "full")


def weapon(club, name, **extra):
    return make(
        club,
        name,
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="slashing",
        **extra,
    )


def test_every_weapon_shows_the_attacks_box_numbers(club, login, player, character):
    character.strength = 16
    character.save()
    sword = weapon(club, "Longsword")
    rapier = weapon(club, "Rapier")
    give(character, sword)
    give(character, rapier)
    set_favorite(character, rapier, True)
    resp = sheet(login, player, club, character)
    attacks = {a.item_id: a for a in attack_rows(character)}
    rows = {r["item"].name: r for g in resp.context["inventory_groups"] for r in g["rows"]}
    assert groups(resp)["favorites"] == ["Rapier"]
    assert groups(resp)["pack"] == ["Longsword"]
    for row in rows.values():
        assert row["weapon"] == attacks[row["item"].pk]
        assert row["weapon"].bonus_text
    html = resp.content.decode()
    assert "to hit" in html


def test_worn_armor_moves_to_worn_and_loses_wear_button(club, login, player, character, armor):
    give(character, armor)
    resp = sheet(login, player, club, character)
    assert groups(resp)["pack"] == ["Leather Armor"]
    (row,) = [r for r in resp.context["rows"] if r["item"] == armor]
    assert row["not_worn"] is True
    assert row["main_action"] == "wear"
    assert "Not worn" in resp.content.decode()
    mark(character, armor, "armor")
    resp = sheet(login, player, club, character)
    assert groups(resp)["worn"] == ["Leather Armor"]
    (row,) = [r for r in resp.context["rows"] if r["item"] == armor]
    assert row["main_action"] == ""
    assert row["not_worn"] is False
    assert "Not worn" not in resp.content.decode()


def test_ring_with_ac_bonus_is_not_worn_or_unworn(club, login, player, character):
    ring = make(club, "Ring of Protection", ac_bonus=1)
    give(character, ring)
    mark(character, ring, "bonus")
    resp = sheet(login, player, club, character)
    assert groups(resp)["worn"] == []
    assert groups(resp)["pack"] == ["Ring of Protection"]


def test_shield_without_mark_is_not_worn(club, login, player, character):
    give(character, make_shield(club))
    resp = sheet(login, player, club, character)
    (row,) = resp.context["rows"]
    assert row["not_worn"] is True


def test_starring_moves_to_favorites_and_keeps_ac(club, login, player, character, armor):
    give(character, armor)
    mark(character, armor, "armor")
    before = combat_numbers(character)["ac"]
    set_favorite(character, armor, True)
    resp = sheet(login, player, club, character)
    assert groups(resp)["worn"] == ["Leather Armor"]
    assert groups(resp)["favorites"] == []
    assert combat_numbers(character)["ac"] == before


def test_starring_a_pack_item_moves_it_to_favorites(club, login, player, character, item):
    give(character, item)
    assert groups(sheet(login, player, club, character))["pack"] == [item.name]
    set_favorite(character, item, True)
    assert groups(sheet(login, player, club, character))["favorites"] == [item.name]


def test_fully_junk_item_leaves_pack_and_partly_junk_stays_too(
    club, login, player, character, item
):
    other = make(club, "Torch", value_cp=100)
    give(character, item, 2)
    give(character, other, 3)
    set_junk(character, item, 2, player)
    set_junk(character, other, 1, player)
    resp = sheet(login, player, club, character)
    fold = resp.context["junk_fold"]
    assert fold.count == 3
    assert [r["item"] for r in fold.rows] == [item, other]
    assert fold.value_cp == item.value_cp * 2 + 100
    assert groups(resp)["pack"] == ["Torch"]
    html = resp.content.decode()
    assert 'aria-expanded="false" aria-controls="inventory-junk-body"' in html
    assert 'id="inventory-junk-body"' in html
    assert "Junk: 3 items" in html


def test_tags_are_text(club, login, player, character, armor):
    give(character, armor)
    html = sheet(login, player, club, character).content.decode()
    assert ">Not worn<" in html
