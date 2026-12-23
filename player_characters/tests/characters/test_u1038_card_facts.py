import pytest
from django.urls import reverse

from items import armor
from items.models import Item
from ledger.services import Line, record
from player_characters.item_cards import build_cards

pytestmark = [pytest.mark.story("U1038"), pytest.mark.django_db]


def make(club, name, **fields):
    return Item.objects.create(club=club, name=name, **fields)


def rapier(club):
    return make(
        club,
        "Rapier",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="piercing",
        weapon_properties="finesse",
    )


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"armor_base_ac": 11, "armor_dex": "full"}, "AC 11 + Dex"),
        ({"armor_base_ac": 14, "armor_dex": "max2"}, "AC 14 + Dex (max 2)"),
        ({"armor_base_ac": 16, "armor_dex": "none"}, "AC 16"),
        ({"ac_bonus": 2}, "+2 AC"),
        ({}, ""),
    ],
)
def test_card_text(club, fields, text):
    assert armor.card_text(Item(club=club, name="X", **fields)) == text


def test_build_cards_attack_only_when_given(club, character):
    item = rapier(club)
    (plain,) = build_cards([(item, 1)])
    assert plain.damage == "1d8 piercing"
    assert "Finesse" in plain.properties
    assert plain.attack is None
    sentinel = object()
    (owned,) = build_cards([(item, 1)], attacks={item.pk: sentinel})
    assert owned.attack is sentinel


@pytest.fixture
def kit(club, character):
    character.level = 1
    character.strength = 10
    character.dexterity = 18
    character.save()
    items = [
        rapier(club),
        make(club, "Leather Armor", armor_base_ac=11, armor_dex="full"),
        make(club, "Shield", ac_bonus=2),
    ]
    record(character, "award", [Line(item=i, quantity=1) for i in items])
    return character


def test_print_items_shows_facts(login, club, player, kit):
    url = reverse("characters:print_items", args=[club.slug, kit.pk])
    html = login(player).get(url).content.decode()
    assert "+6 to hit" in html
    assert "1d8+4 piercing" in html
    assert "Finesse" in html
    assert "AC 11 + Dex" in html
    assert "+2 AC" in html


def test_session_pack_shows_attack(login, club, player, kit):
    url = reverse("characters:print_session_pack", args=[club.slug, kit.pk])
    html = login(player).get(url).content.decode()
    assert "+6 to hit" in html
