"""Tests for the Barbarian, Bard and Cleric SRD data."""

import pytest

from character_options.srd import classes_barbarian_bard_cleric as module
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U333")

NAMES = ["Barbarian", "Bard", "Cleric"]
CLASS_LEVELS = {
    "Barbarian": {1, 2, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 16, 17, 18, 19, 20},
    "Bard": {1, 2, 3, 4, 5, 7, 8, 9, 10, 12, 16, 18, 19, 20},
    "Cleric": {1, 2, 3, 4, 5, 7, 8, 10, 12, 14, 16, 19, 20},
}
SUBCLASS_LEVELS = {
    "Barbarian": {3, 6, 10, 14},
    "Bard": {3, 6, 14},
    "Cleric": {3, 6, 17},
}
EMPTY_LEVELS = {
    "Barbarian": set(),
    "Bard": {11, 13, 15, 17},
    "Cleric": {9, 11, 13, 15, 18},
}
SUBCLASS_NAMES = {
    "Barbarian": "Path of the Berserker",
    "Bard": "College of Lore",
    "Cleric": "Life Domain",
}
SAVES = {
    "Barbarian": ("strength", "constitution"),
    "Bard": ("dexterity", "charisma"),
    "Cleric": ("wisdom", "charisma"),
}
SKILL_COUNT = {"Barbarian": 2, "Bard": 3, "Cleric": 2}
SKILL_LISTS = {
    "Barbarian": {
        "animal_handling",
        "athletics",
        "intimidation",
        "nature",
        "perception",
        "survival",
    },
    "Bard": set(),
    "Cleric": {"history", "insight", "medicine", "persuasion", "religion"},
}


def _by_name():
    return {c.name: c for c in module.CLASSES}


def _of_kind(cls, kind, **match):
    return [
        f
        for f in cls.features
        if f.choice_kind == kind and all(getattr(f, k) == v for k, v in match.items())
    ]


def test_three_classes_each_with_its_subclass():
    classes = _by_name()
    assert set(classes) == set(NAMES)
    for name, cls in classes.items():
        assert [s.name for s in cls.subclasses] == [SUBCLASS_NAMES[name]]


@pytest.mark.parametrize("name", NAMES)
def test_levels_are_covered(name):
    cls = _by_name()[name]
    class_levels = {f.level for f in cls.features}
    sub_levels = {f.level for f in cls.subclasses[0].features}
    assert class_levels == CLASS_LEVELS[name]
    assert sub_levels == SUBCLASS_LEVELS[name]
    assert class_levels | sub_levels | EMPTY_LEVELS[name] == set(range(1, 21))


@pytest.mark.parametrize("name", NAMES)
def test_one_subclass_choice_at_level_three(name):
    subs = _of_kind(_by_name()[name], "subclass")
    assert len(subs) == 1
    assert (subs[0].level, subs[0].choice_count, subs[0].name) == (3, 1, f"{name} Subclass")


@pytest.mark.parametrize("name", NAMES)
def test_core_traits_grant_saves_and_skill_choice(name):
    core = _by_name()[name].features[0]
    assert core.name == f"Core {name} Traits"
    assert core.level == 1
    assert core.grants_saves == SAVES[name]
    assert core.choice_kind == "skill"
    assert core.choice_count == SKILL_COUNT[name]
    assert set(core.choice_from) == SKILL_LISTS[name]


@pytest.mark.parametrize("name", NAMES)
def test_feat_choices(name):
    cls = _by_name()[name]
    asis = [f for f in cls.features if f.name.startswith("Ability Score")]
    assert [f.level for f in asis] == [4, 8, 12, 16]
    assert all(f.choice_kind == "feat" and f.choice_count == 1 for f in asis)
    boons = _of_kind(cls, "feat", choice_from=("epic_boon",))
    assert [(f.name, f.level) for f in boons] == [("Epic Boon", 19)]
    assert not _of_kind(cls, "feat", choice_from=("fighting_style",))


def test_skill_expertise_and_option_choices():
    classes = _by_name()
    primal = [f for f in classes["Barbarian"].features if f.name == "Primal Knowledge"][0]
    assert (primal.level, primal.choice_kind, primal.choice_count) == (3, "skill", 1)
    assert set(primal.choice_from) == SKILL_LISTS["Barbarian"]
    bard = [(f.level, f.choice_count) for f in _of_kind(classes["Bard"], "expertise")]
    assert bard == [(2, 2), (9, 2)]
    bonus = classes["Bard"].subclasses[0].features[0]
    assert (bonus.name, bonus.choice_kind, bonus.choice_count) == (
        "Bonus Proficiencies",
        "skill",
        3,
    )
    options = {f.name: [o.name for o in f.options] for f in classes["Cleric"].features if f.options}
    assert options == {
        "Divine Order": ["Protector", "Thaumaturge"],
        "Blessed Strikes": ["Divine Strike", "Potent Spellcasting"],
    }


def test_module_passes_shape_checks():
    assert srd_module_errors(module) == []
