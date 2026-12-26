import pytest
from django.urls import reverse

from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build.tests.test_attacks import _trainer, _weapon, longsword

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1758"), pytest.mark.story("U1759")]


def _get(login, player, club, character, tab):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url, {"tab": tab}).content.decode()


@pytest.fixture
def armored(club, character):
    character.dexterity = 14
    character.save()
    set_method(character, "worked")
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    return chain


def test_unworn_armor_row_shows_the_ac_it_would_give(login, player, club, character, armored):
    html = _get(login, player, club, character, "inventory")
    assert "AC 16" in html
    assert "4 higher than now" in html
    assert "&#9650;" in html
    assert "+4" in html


def test_lower_ac_shows_the_down_mark_and_a_true_minus(login, player, club, character, armored):
    give(character, make_armor(club, "Padded", 9, "full"))
    html = _get(login, player, club, character, "inventory")
    assert "lower than now" in html
    assert "wm-ac-preview--down" in html


def test_worn_armor_shows_no_preview(login, player, club, character, armored):
    mark(character, armored, "armor")
    assert "wm-ac-preview" not in _get(login, player, club, character, "inventory")


def test_hand_ac_row_says_so(login, player, club, character, armored):
    set_method(character, "hand")
    character.armor_class = 18
    character.save()
    html = _get(login, player, club, character, "inventory")
    assert "entered by hand" in html


def test_shield_row_shows_ac(login, player, club, character, armored):
    give(character, make_shield(club))
    html = _get(login, player, club, character, "inventory")
    assert "AC 14" in html  # Dex 14 gives 12; shield adds 2


def test_untrained_weapon_is_tagged_in_both_places(login, player, club, character):
    _trainer(
        club, character, [{"target": "weapon_training", "key": "simple", "amount": "proficient"}]
    )
    give(character, longsword(club))
    give(character, _weapon(club, "Club", "simple_melee"))
    inventory = _get(login, player, club, character, "inventory")
    overview = _get(login, player, club, character, "overview")
    assert inventory.count("Not trained") == 1
    assert overview.count("Not trained") == 1


def test_trained_weapon_has_no_tag(login, player, club, character):
    _trainer(
        club, character, [{"target": "weapon_training", "key": "martial", "amount": "proficient"}]
    )
    give(character, longsword(club))
    assert "Not trained" not in _get(login, player, club, character, "inventory")
    assert "Not trained" not in _get(login, player, club, character, "overview")
