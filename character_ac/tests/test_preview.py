import pytest

from character_ac import preview, wearing
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1661")]


def _feature(club, hero, **effect):  # noqa: F811
    effect = {"target": "ac_base", "amount": "base_ability", **effect}
    grant(club, hero, [effect], name="Style")


def _setup(club, hero):  # noqa: F811
    hero.dexterity, hero.constitution, hero.wisdom = 14, 14, 16
    hero.save()
    set_method(hero, "worked")
    return hero


def _unarmored(club, hero):  # noqa: F811
    _feature(club, hero, amount="ability_mod", ability="constitution", condition="no_armor")


def _monk(club, hero):  # noqa: F811
    _feature(club, hero, amount="ability_mod", ability="wisdom", condition="no_armor_no_shield")


def _draconic(club, hero):  # noqa: F811
    _feature(club, hero, value=12, ability="constitution", condition="light_or_no_armor_no_shield")


def _flat_bonus(club, hero):  # noqa: F811
    grant(club, hero, [{"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"}])


def _worn_shield(club, hero):  # noqa: F811
    mark(hero, _held(hero, make_shield(club, "Buckler", 1)), "shield")


def _worn_armor(club, hero):  # noqa: F811
    mark(hero, _held(hero, make_armor(club, "Hide", 12, "max2")), "armor")


def _held(hero, item):  # noqa: F811
    give(hero, item)
    return item


def _nothing(club, hero):  # noqa: F811
    pass


SETUPS = [
    _nothing,
    _unarmored,
    _monk,
    _draconic,
    _flat_bonus,
    _worn_shield,
    _worn_armor,
]


def _candidates(club):
    return [
        make_armor(club, "Chain Mail", 16, "none"),
        make_armor(club, "Leather", 11, "full"),
        make_armor(club, "Studded", 12, "full", bonus=1),
        make_shield(club, "Shield", 2),
    ]


@pytest.mark.parametrize("setup", SETUPS)
def test_preview_equals_sheet_ac_after_wearing(club, hero, setup):  # noqa: F811
    _setup(club, hero)
    setup(club, hero)
    for item in _candidates(club):
        give(hero, item)
        got = preview.ac_previews(hero, [item])[item.pk]
        role = "shield" if item.armor_base_ac is None else "armor"
        wearing.set_mark(hero, item, role, None)
        assert numbers.sheet_numbers(hero)[("ac", "")].total == got.value, item.name


def test_spec_examples(club, hero):  # noqa: F811
    _setup(club, hero)
    _unarmored(club, hero)
    chain, leather, _studded, shield = _candidates(club)
    for item in (chain, leather, shield):
        give(hero, item)
    got = preview.ac_previews(hero, [chain, leather, shield])
    assert (got[chain.pk].value, got[chain.pk].delta_text) == (16, "+2")
    assert got[chain.pk].sr_text == "2 higher than now"
    assert (got[leather.pk].value, got[leather.pk].delta_text) == (13, "−1")
    assert got[leather.pk].sr_text == "1 lower than now"
    assert got[shield.pk].value == 16
    assert not got[chain.pk].hand


def test_hand_ac_compares_with_worked_ac(club, hero):  # noqa: F811
    _setup(club, hero)
    _unarmored(club, hero)
    set_method(hero, "hand")
    hero.armor_class = 18
    hero.save()
    chain = _candidates(club)[0]
    give(hero, chain)
    got = preview.ac_previews(hero, [chain])[chain.pk]
    assert (got.current, got.value, got.hand) == (14, 16, True)
    assert "entered by hand" in got.hand_note
