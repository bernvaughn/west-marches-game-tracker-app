"""Tests for the per-character feature numbers."""

from types import SimpleNamespace

import pytest

from character_build.build import ClassLevel, FeatureRow
from character_build.feature_numbers import FeatureNumbers, for_row

TABLE = {
    "columns": ["Energy dice"],
    "rows": [{"level": 3, "values": ["4d6"]}, {"level": 5, "values": ["6d8"]}],
}


def feature(**kw):
    base = {
        "uses_kind": "",
        "uses_count": 0,
        "uses_ability": "",
        "recharge": "",
        "level_table": {},
        "formulas": [],
        "effects": [],
        "character_class_id": None,
        "subclass": None,
    }
    return SimpleNamespace(**{**base, **kw})


def row(feat, kind):
    return FeatureRow(
        feature=feat,
        feat=None,
        source_kind=kind,
        source_name="",
        level=1,
        name="X",
        description="",
    )


def state(levels, wisdom=14):
    character = SimpleNamespace(
        strength=10,
        dexterity=10,
        constitution=10,
        intelligence=10,
        wisdom=wisdom,
        charisma=10,
        armor_class=None,
        max_hp=None,
        char_class="Fighter",
        perception_bonus=None,
    )
    classes = tuple(
        ClassLevel(SimpleNamespace(pk=pk, hit_die=None, name=f"C{pk}"), level, i == 0)
        for i, (pk, level) in enumerate(levels)
    )
    return SimpleNamespace(
        character=character,
        levels=classes,
        total=sum(lv for _pk, lv in levels),
        features=(),
        slots=(),
        picks={},
        adjustments={},
        hp_entries={},
        parts_slots={},
        marks=(),
    )


@pytest.mark.story("U450")
def test_class_feature_uses_its_own_class_level():
    f = feature(character_class_id=2, level_table=TABLE)
    result = for_row(row(f, "class"), state([(1, 3), (2, 5)]))
    assert result.level_text == "Energy dice: 6d8"
    assert result.level_values == {"Energy dice": "6d8"}
    result = for_row(row(f, "class"), state([(1, 5), (2, 3)]))
    assert result.level_text == "Energy dice: 4d6"


@pytest.mark.story("U450")
def test_subclass_feature_uses_its_class_level():
    sub = SimpleNamespace(character_class_id=2)
    f = feature(subclass=sub, level_table=TABLE)
    assert for_row(row(f, "subclass"), state([(1, 9), (2, 3)])).level_text == "Energy dice: 4d6"


@pytest.mark.story("U450")
def test_species_feature_uses_total_level_and_missing_class_falls_back():
    f = feature(level_table=TABLE)
    assert for_row(row(f, "species"), state([(1, 3), (2, 2)])).level_text == "Energy dice: 6d8"
    g = feature(character_class_id=99, level_table=TABLE)
    assert for_row(row(g, "class"), state([(1, 3)])).level_text == "Energy dice: 4d6"


@pytest.mark.story("U450")
def test_below_first_row_gives_no_table_text():
    f = feature(character_class_id=1, level_table=TABLE)
    result = for_row(row(f, "class"), state([(1, 2)]))
    assert result.level_text == ""
    assert result.level_values == {}


@pytest.mark.story("U449")
def test_uses_text_for_a_character():
    prof = feature(uses_kind="proficiency", recharge="long")
    assert for_row(row(prof, "class"), state([(1, 5)])).uses_text == "3 uses, long rest"
    wis = feature(uses_kind="ability", uses_ability="wisdom", recharge="long")
    assert for_row(row(wis, "class"), state([(1, 5)], wisdom=18)).uses_text == "4 uses, long rest"
    blank = for_row(row(wis, "class"), state([(1, 5)], wisdom=None))
    assert blank.uses_text == "Uses: Wisdom modifier (at least 1), long rest"


@pytest.mark.story("U449")
def test_feat_row_and_blank_feature_give_empty_numbers():
    assert for_row(row(None, "feat"), state([(1, 5)])) == FeatureNumbers()
    assert for_row(row(feature(), "class"), state([(1, 5)])) == FeatureNumbers()


@pytest.mark.story("U774")
def test_formula_uses_subclass_level_and_follows_the_table():
    martial_arts = {
        "columns": ["Martial Arts die"],
        "rows": [{"level": 1, "values": ["d6"]}, {"level": 5, "values": ["d8"]}],
    }
    f = feature(
        subclass=SimpleNamespace(character_class_id=2),
        level_table=martial_arts,
        formulas=[{"name": "Ward HP", "per_level": 2, "ability": "intelligence"}],
    )
    result = for_row(row(f, "subclass"), state([(1, 9), (2, 3)]))
    assert list(result.level_values.items()) == [("Martial Arts die", "d6"), ("Ward HP", "6")]
    assert result.level_text == "Martial Arts die: d6 · Ward HP: 6"
    result = for_row(row(f, "subclass"), state([(1, 9), (2, 5)]))
    assert result.level_text == "Martial Arts die: d8 · Ward HP: 10"


@pytest.mark.story("U774")
def test_formula_without_a_table_shows_summary_for_blank_ability():
    f = feature(formulas=[{"name": "Temp HP", "per_level": 3, "ability": "wisdom"}])
    result = for_row(row(f, "species"), state([(1, 3)], wisdom=None))
    assert result.level_values == {"Temp HP": "3 × level + Wisdom modifier"}
    assert result.level_text == "Temp HP: 3 × level + Wisdom modifier"
