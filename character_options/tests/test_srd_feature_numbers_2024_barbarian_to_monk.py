"""Uses, recharge and level tables on the 2024 SRD features, Barbarian to Monk."""

import pytest

from character_options import feature_numbers
from character_options.srd import classes_barbarian_bard_cleric as bbc
from character_options.srd import classes_druid_fighter_monk as dfm
from character_options.tests.test_srd_shape import srd_module_errors

MODULES = (bbc, dfm)

FILLED = {
    "Rage",
    "Weapon Mastery",
    "Brutal Strike",
    "Relentless Rage",
    "Persistent Rage",
    "Intimidating Presence",
    "Bardic Inspiration",
    "Font of Inspiration",
    "Spellcasting",
    "Channel Divinity",
    "Blessed Strikes",
    "Divine Intervention",
    "Wild Shape",
    "Wild Resurgence",
    "Elemental Fury",
    "Archdruid",
    "Land's Aid",
    "Natural Recovery",
    "Second Wind",
    "Action Surge",
    "Indomitable",
    "Martial Arts",
    "Monk's Focus",
    "Unarmored Movement",
    "Uncanny Metabolism",
    "Wholeness of Body",
}


def _features(module):
    for cls in module.CLASSES:
        for feature in cls.features:
            yield cls.name, feature
        for sub in cls.subclasses:
            for feature in sub.features:
                yield f"{cls.name}/{sub.name}", feature


def _filled():
    return [
        (owner, f)
        for module in MODULES
        for owner, f in _features(module)
        if f.uses_kind or f.recharge or f.level_table
    ]


def _find(owner, name):
    return next(f for o, f in _filled() if o.startswith(owner) and f.name == name)


@pytest.mark.story("U453")
@pytest.mark.parametrize("module", MODULES)
def test_modules_pass_shape_checks(module):
    assert srd_module_errors(module) == []


@pytest.mark.story("U453")
def test_filled_feature_names_are_exactly_the_planned_ones():
    assert {f.name for _owner, f in _filled()} == FILLED


@pytest.mark.story("U453")
def test_key_values():
    bard = _find("Bard", "Bardic Inspiration")
    assert (bard.uses_kind, bard.uses_ability, bard.recharge) == ("ability", "charisma", "long")
    assert _find("Fighter", "Action Surge").recharge == "short_or_long"
    wholeness = _find("Monk", "Wholeness of Body")
    assert (wholeness.uses_kind, wholeness.uses_ability) == ("ability", "wisdom")
    rage = _find("Barbarian", "Rage")
    assert feature_numbers.level_row(rage.level_table, 5)["values"] == ["3", "+2"]
    focus = _find("Monk", "Monk's Focus")
    assert feature_numbers.level_row(focus.level_table, 20)["values"] == ["20"]
    shape = _find("Druid", "Wild Shape")
    assert feature_numbers.level_row(shape.level_table, 8)["values"] == ["3", "8", "1", "Yes"]


@pytest.mark.story("U453")
def test_table_rows_start_at_or_above_the_feature_level():
    for owner, feature in _filled():
        if feature.level_table:
            assert feature.level_table["rows"][0]["level"] >= feature.level, (owner, feature.name)


@pytest.mark.story("U453")
def test_spellcasting_tables_have_no_slot_columns():
    tables = [f.level_table for _o, f in _filled() if f.name == "Spellcasting"]
    assert len(tables) == 3
    for table in tables:
        assert table["columns"] == ["Cantrips", "Prepared Spells"]
