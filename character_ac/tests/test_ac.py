import pytest

from character_ac import ac
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U727"), pytest.mark.story("U728")]


def barbarian(club, hero):  # noqa: F811
    hero.dexterity, hero.constitution = 14, 16
    hero.save()
    grant(
        club,
        hero,
        [
            {
                "target": "ac_base",
                "amount": "ability_mod",
                "ability": "constitution",
                "condition": "no_armor",
            }
        ],
        name="Unarmored Defense",
    )
    set_method(hero, "worked")
    return hero


def total(character):
    return numbers.sheet_numbers(character)[("ac", "")]


def test_unarmored_defense_shows_its_sum(club, hero):  # noqa: F811
    barbarian(club, hero)
    got = total(hero)
    assert got.total == 15
    assert (got.base.label, got.base.detail) == ("Unarmored Defense", "10 + 2 Dex + 3 Con")
    assert got.base_kind == "computed"
    notes = {c.label: (c.used, c.note) for c in ac.candidates(hero)}
    assert notes["Unarmored Defense"] == (True, "")
    assert notes["No armor"] == (False, "Lower than Unarmored Defense")


def test_chain_mail_beats_and_blocks_unarmored_defense(club, hero):  # noqa: F811
    barbarian(club, hero)
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(hero, chain)
    mark(hero, chain, "armor")
    got = total(hero)
    assert (got.total, got.base.label, got.base.detail) == (16, "Chain Mail", "16")
    notes = {c.label: (c.used, c.note) for c in ac.candidates(hero)}
    assert notes["Unarmored Defense"] == (False, "Needs no armor")
    assert notes["No armor"] == (False, "Wearing armor")


def test_medium_armor_caps_dex(club, hero):  # noqa: F811
    hero.dexterity = 16
    hero.save()
    set_method(hero, "worked")
    scale = make_armor(club, "Scale Mail", 14, "max2")
    give(hero, scale)
    mark(hero, scale, "armor")
    got = total(hero)
    assert (got.total, got.base.detail) == (16, "14 + 2 Dex (max 2)")


def test_tie_keeps_first_and_blank_dex_gives_none(club, hero):  # noqa: F811
    hero.dexterity = 10
    hero.save()
    set_method(hero, "worked")
    grant(
        club,
        hero,
        [{"target": "ac_base", "amount": "fixed", "value": 0, "condition": "no_armor"}],
        name="Tied",
    )
    assert total(hero).base.label == "No armor"
    hero.dexterity = None
    hero.save()
    assert total(hero).total is None


def test_shield_bonus_and_magic_lines(club, hero):  # noqa: F811
    hero.dexterity = 10
    hero.save()
    set_method(hero, "worked")
    plate = make_armor(club, "Plate", 18, "none", bonus=1)
    shield = make_shield(club)
    ring = make_shield(club, "Ring of Protection", 1)
    for item, role in ((plate, "armor"), (shield, "shield"), (ring, "bonus")):
        give(hero, item)
        mark(hero, item, role)
    got = total(hero)
    assert got.total == 18 + 2 + 1 + 1
    assert [(line.label, line.detail) for line in got.effects] == [
        ("Shield", "Shield"),
        ("Ring of Protection", "Worn bonus"),
        ("Plate", "Magic bonus"),
    ]
    assert ac.with_and_without_shield(hero) == (22, 20)


def test_monk_formula_only_without_shield(club, hero):  # noqa: F811
    hero.dexterity, hero.wisdom = 14, 16
    hero.save()
    grant(
        club,
        hero,
        [
            {
                "target": "ac_base",
                "amount": "ability_mod",
                "ability": "wisdom",
                "condition": "no_armor_no_shield",
            }
        ],
        name="Unarmored Defense",
    )
    set_method(hero, "worked")
    shield = make_shield(club)
    give(hero, shield)
    mark(hero, shield, "shield")
    assert ac.with_and_without_shield(hero) == (14, 15)


def test_no_shield_gives_no_pair_and_hand_keeps_stored_ac(club, hero):  # noqa: F811
    assert ac.with_and_without_shield(hero) is None
    shield = make_shield(club)
    give(hero, shield)
    mark(hero, shield, "shield")
    assert total(hero).total == 15
    assert ac.with_and_without_shield(hero) is None


def test_unheld_mark_does_not_count(club, hero):  # noqa: F811
    set_method(hero, "worked")
    plate = make_armor(club, "Plate", 18, "none")
    mark(hero, plate, "armor")
    assert total(hero).total == 12
