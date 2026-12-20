"""Number fields on the 2014 Barbarian to Monk SRD features (SRD 5.1)."""

import pytest

from character_options.feature_numbers import level_row
from character_options.srd import edition2014_classes_barbarian_bard_cleric as bbc
from character_options.srd import edition2014_classes_druid_fighter_monk as dfm
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U453")

FIELDS = ("uses_kind", "uses_count", "uses_ability", "recharge", "level_table")

FILLED = {
    "Barbarian": {"Rage", "Brutal Critical", "Relentless Rage"},
    "Bard": {"Spellcasting", "Bardic Inspiration", "Song of Rest", "Font of Inspiration"},
    "Cleric": {
        "Spellcasting",
        "Channel Divinity",
        "Destroy Undead",
        "Divine Intervention",
        "Divine Strike",
    },
    "Druid": {"Spellcasting", "Wild Shape", "Natural Recovery"},
    "Fighter": {"Second Wind", "Action Surge", "Indomitable"},
    "Monk": {"Martial Arts", "Ki", "Unarmored Movement", "Wholeness of Body"},
}
CLASSES = {
    "Barbarian": bbc.BARBARIAN,
    "Bard": bbc.BARD,
    "Cleric": bbc.CLERIC,
    "Druid": dfm.DRUID,
    "Fighter": dfm.FIGHTER,
    "Monk": dfm.MONK,
}


def _all_features(cls):
    yield from cls.features
    for sub in cls.subclasses:
        yield from sub.features


def _by_name(cls_name):
    return {f.name: f for f in _all_features(CLASSES[cls_name])}


def _has_numbers(feature):
    return any(getattr(feature, field) for field in FIELDS)


@pytest.mark.parametrize("module", [bbc, dfm])
def test_modules_pass_shape_checks(module):
    assert srd_module_errors(module) == []


@pytest.mark.parametrize("cls_name", sorted(FILLED))
def test_only_the_expected_features_have_numbers(cls_name):
    filled = {f.name for f in _all_features(CLASSES[cls_name]) if _has_numbers(f)}
    assert filled == FILLED[cls_name]


def test_bardic_inspiration_uses_charisma():
    feature = _by_name("Bard")["Bardic Inspiration"]
    assert (feature.uses_kind, feature.uses_ability, feature.recharge) == (
        "ability",
        "charisma",
        "long",
    )
    assert level_row(feature.level_table, 10)["values"] == ["d10"]


def test_bard_spellcasting_columns_have_no_slots():
    table = _by_name("Bard")["Spellcasting"].level_table
    assert table["columns"] == ["Cantrips", "Spells Known"]
    assert level_row(table, 12)["values"] == ["4", "15"]


def test_rage_table_and_recharge():
    rage = _by_name("Barbarian")["Rage"]
    assert rage.recharge == "long"
    assert rage.uses_kind == "table"
    assert level_row(rage.level_table, 8)["values"] == ["4", "+2"]
    assert level_row(rage.level_table, 20)["values"] == ["Unlimited", "+4"]


def test_wild_shape_is_two_uses_per_rest():
    feature = _by_name("Druid")["Wild Shape"]
    assert (feature.uses_kind, feature.uses_count, feature.recharge) == (
        "fixed",
        2,
        "short_or_long",
    )
    assert level_row(feature.level_table, 5)["values"] == ["1/2"]


def test_fighter_use_columns_grow_by_level():
    fighter = _by_name("Fighter")
    assert level_row(fighter["Action Surge"].level_table, 17)["values"] == ["2"]
    assert level_row(fighter["Indomitable"].level_table, 14)["values"] == ["2"]
    assert fighter["Second Wind"].uses_count == 1


def test_ki_points_equal_monk_level():
    ki = _by_name("Monk")["Ki"]
    assert ki.uses_kind == "table"
    table = ki.level_table
    assert level_row(table, 20)["values"] == ["20"]
    assert level_row(table, 2)["values"] == ["2"]
    assert level_row(table, 1) is None


def test_cleric_channel_divinity_and_destroy_undead():
    cleric = _by_name("Cleric")
    assert level_row(cleric["Channel Divinity"].level_table, 6)["values"] == ["2"]
    assert level_row(cleric["Destroy Undead"].level_table, 11)["values"] == ["2 or lower"]
    assert cleric["Divine Intervention"].recharge == "long"
