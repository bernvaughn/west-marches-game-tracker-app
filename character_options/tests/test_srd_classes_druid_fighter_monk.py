"""Table checks for the Druid, Fighter and Monk SRD data (SRD 5.2.1 pp. 41-52)."""

import pytest

from character_options.srd import classes_druid_fighter_monk as module
from character_options.tests.test_srd_shape import srd_module_errors

EXPECTED = {
    "Druid": {
        1: {"Spellcasting", "Druidic", "Primal Order"},
        2: {"Wild Shape", "Wild Companion"},
        3: {"Druid Subclass"},
        4: {"Ability Score Improvement"},
        5: {"Wild Resurgence"},
        7: {"Elemental Fury"},
        8: {"Ability Score Improvement (level 8)"},
        12: {"Ability Score Improvement (level 12)"},
        15: {"Improved Elemental Fury"},
        16: {"Ability Score Improvement (level 16)"},
        18: {"Beast Spells"},
        19: {"Epic Boon"},
        20: {"Archdruid"},
    },
    "Fighter": {
        1: {"Fighting Style", "Second Wind", "Weapon Mastery"},
        2: {"Action Surge", "Tactical Mind"},
        3: {"Fighter Subclass"},
        4: {"Ability Score Improvement"},
        5: {"Extra Attack", "Tactical Shift"},
        6: {"Ability Score Improvement (level 6)"},
        8: {"Ability Score Improvement (level 8)"},
        9: {"Indomitable", "Tactical Master"},
        11: {"Two Extra Attacks"},
        12: {"Ability Score Improvement (level 12)"},
        13: {"Indomitable (two uses)", "Studied Attacks"},
        14: {"Ability Score Improvement (level 14)"},
        16: {"Ability Score Improvement (level 16)"},
        17: {"Action Surge (two uses)", "Indomitable (three uses)"},
        19: {"Epic Boon"},
        20: {"Three Extra Attacks"},
    },
    "Monk": {
        1: {"Martial Arts", "Unarmored Defense"},
        2: {"Monk's Focus", "Unarmored Movement", "Uncanny Metabolism"},
        3: {"Deflect Attacks", "Monk Subclass"},
        4: {"Ability Score Improvement", "Slow Fall"},
        5: {"Extra Attack", "Stunning Strike"},
        6: {"Empowered Strikes"},
        7: {"Evasion"},
        8: {"Ability Score Improvement (level 8)"},
        9: {"Acrobatic Movement"},
        10: {"Heightened Focus", "Self-Restoration"},
        12: {"Ability Score Improvement (level 12)"},
        13: {"Deflect Energy"},
        14: {"Disciplined Survivor"},
        15: {"Perfect Focus"},
        16: {"Ability Score Improvement (level 16)"},
        18: {"Superior Defense"},
        19: {"Epic Boon"},
        20: {"Body and Mind"},
    },
}
SAVES = {
    "Druid": ["intelligence", "wisdom"],
    "Fighter": ["strength", "constitution"],
    "Monk": ["strength", "dexterity"],
}
SKILLS = {
    "Druid": {
        "animal_handling",
        "arcana",
        "insight",
        "medicine",
        "nature",
        "perception",
        "religion",
        "survival",
    },
    "Fighter": {
        "acrobatics",
        "animal_handling",
        "athletics",
        "history",
        "insight",
        "intimidation",
        "persuasion",
        "perception",
        "survival",
    },
    "Monk": {"acrobatics", "athletics", "history", "insight", "religion", "stealth"},
}
SUBCLASSES = {
    "Druid": ("Circle of the Land", [3, 3, 6, 10, 14]),
    "Fighter": ("Champion", [3, 3, 7, 10, 15, 18]),
    "Monk": ("Warrior of the Open Hand", [3, 6, 11, 17]),
}
NO_FEATURE_LEVELS = {"Druid": {9, 11, 13, 17}, "Fighter": set(), "Monk": set()}


def _classes():
    return {c.name: c for c in module.CLASSES}


@pytest.mark.story("U333")
def test_module_has_the_right_shape():
    assert srd_module_errors(module) == []
    assert set(_classes()) == {"Druid", "Fighter", "Monk"}


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", ["Druid", "Fighter", "Monk"])
def test_class_features_match_the_class_table(name):
    cls = _classes()[name]
    actual = {}
    for feature in cls.features:
        if feature.name == f"Core {name} Traits":
            assert feature.level == 1
            continue
        actual.setdefault(feature.level, set()).add(feature.name)
    assert actual == EXPECTED[name]


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", ["Druid", "Fighter", "Monk"])
def test_every_level_is_covered(name):
    cls = _classes()[name]
    levels = {f.level for f in cls.features}
    for sub in cls.subclasses:
        levels |= {f.level for f in sub.features}
    covered = set(range(1, 21)) - NO_FEATURE_LEVELS[name]
    assert covered <= levels
    assert not levels & NO_FEATURE_LEVELS[name]


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", ["Druid", "Fighter", "Monk"])
def test_core_traits_grant_saves_and_skill_choice(name):
    core = next(f for f in _classes()[name].features if f.name == f"Core {name} Traits")
    assert core.level == 1
    assert list(core.grants_saves) == SAVES[name]
    assert core.choice_kind == "skill"
    assert core.choice_count == 2
    assert set(core.choice_from) == SKILLS[name]


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", ["Druid", "Fighter", "Monk"])
def test_one_subclass_choice_at_level_three(name):
    cls = _classes()[name]
    picks = [f for f in cls.features if f.choice_kind == "subclass"]
    assert [(f.name, f.level, f.choice_count) for f in picks] == [(f"{name} Subclass", 3, 1)]


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", ["Druid", "Fighter", "Monk"])
def test_subclass_name_and_levels(name):
    (sub,) = _classes()[name].subclasses
    sub_name, levels = SUBCLASSES[name]
    assert sub.name == sub_name
    assert sorted(f.level for f in sub.features) == levels


@pytest.mark.story("U333")
def test_feat_and_option_choices():
    for cls in module.CLASSES:
        for feature in cls.features:
            if feature.name.startswith("Ability Score Improvement"):
                assert feature.choice_kind == "feat"
                assert feature.choice_from == ()
            if feature.name == "Epic Boon":
                assert feature.level == 19
                assert feature.choice_kind == "feat"
                assert feature.choice_from == ("epic_boon",)
    druid = _classes()["Druid"]
    circle = next(s for s in druid.subclasses if s.name == "Circle of the Land")
    spells = next(f for f in circle.features if f.name == "Circle of the Land Spells")
    assert (spells.choice_kind, spells.choice_count) == ("option", 1)
    assert [o.name for o in spells.options] == [
        "Arid Land",
        "Polar Land",
        "Temperate Land",
        "Tropical Land",
    ]
    fighter = _classes()["Fighter"]
    style = next(f for f in fighter.features if f.name == "Fighting Style")
    assert (style.choice_kind, style.choice_from) == ("feat", ("fighting_style",))
    extra = next(f for f in fighter.subclasses[0].features if f.level == 7)
    assert (extra.name, extra.choice_kind, extra.choice_from) == (
        "Additional Fighting Style",
        "feat",
        ("fighting_style",),
    )
    druid = {f.name: f for f in _classes()["Druid"].features}
    assert [o.name for o in druid["Primal Order"].options] == ["Magician", "Warden"]
    assert [o.name for o in druid["Elemental Fury"].options] == [
        "Potent Spellcasting",
        "Primal Strike",
    ]
    monk = {f.name: f for f in _classes()["Monk"].features}
    assert len(monk["Disciplined Survivor"].grants_saves) == 6
