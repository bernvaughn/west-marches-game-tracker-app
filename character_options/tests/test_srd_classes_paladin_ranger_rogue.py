"""Tests for the Paladin, Ranger and Rogue SRD data."""

import pytest

from character_options.srd import classes_paladin_ranger_rogue as module
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U333")

# Levels with a class feature in each SRD class table, and the subclass feature levels.
CLASS_LEVELS = {
    "Paladin": {1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 14, 16, 18, 19},
    "Ranger": {1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18, 19, 20},
    "Rogue": {1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 14, 15, 16, 18, 19, 20},
}
SUBCLASS_LEVELS = {
    "Paladin": {3, 7, 15, 20},
    "Ranger": {3, 7, 11, 15},
    "Rogue": {3, 9, 13, 17},
}
SUBCLASS_NAMES = {"Paladin": "Oath of Devotion", "Ranger": "Hunter", "Rogue": "Thief"}
EMPTY_LEVELS = {"Paladin": {13, 17}, "Ranger": set(), "Rogue": set()}
SAVES = {
    "Paladin": ("wisdom", "charisma"),
    "Ranger": ("strength", "dexterity"),
    "Rogue": ("dexterity", "intelligence"),
}
SKILL_COUNT = {"Paladin": 2, "Ranger": 3, "Rogue": 4}
SKILL_LISTS = {
    "Paladin": {"athletics", "insight", "intimidation", "medicine", "persuasion", "religion"},
    "Ranger": {
        "animal_handling",
        "athletics",
        "insight",
        "investigation",
        "nature",
        "perception",
        "stealth",
        "survival",
    },
    "Rogue": {
        "acrobatics",
        "athletics",
        "deception",
        "insight",
        "intimidation",
        "investigation",
        "perception",
        "persuasion",
        "sleight_of_hand",
        "stealth",
    },
}


def _by_name():
    return {c.name: c for c in module.CLASSES}


def test_three_classes_each_with_its_subclass():
    classes = _by_name()
    assert set(classes) == {"Paladin", "Ranger", "Rogue"}
    for name, cls in classes.items():
        assert [s.name for s in cls.subclasses] == [SUBCLASS_NAMES[name]]


@pytest.mark.parametrize("name", ["Paladin", "Ranger", "Rogue"])
def test_levels_are_covered(name):
    cls = _by_name()[name]
    class_levels = {f.level for f in cls.features}
    sub_levels = {f.level for f in cls.subclasses[0].features}
    assert class_levels == CLASS_LEVELS[name]
    assert sub_levels == SUBCLASS_LEVELS[name]
    covered = class_levels | sub_levels | EMPTY_LEVELS[name]
    assert covered == set(range(1, 21))


@pytest.mark.parametrize("name", ["Paladin", "Ranger", "Rogue"])
def test_one_subclass_choice_at_level_three(name):
    subs = [f for f in _by_name()[name].features if f.choice_kind == "subclass"]
    assert len(subs) == 1
    assert (subs[0].level, subs[0].choice_count, subs[0].name) == (3, 1, f"{name} Subclass")


@pytest.mark.parametrize("name", ["Paladin", "Ranger", "Rogue"])
def test_core_traits_grant_saves_and_skill_choice(name):
    core = _by_name()[name].features[0]
    assert core.name == f"Core {name} Traits"
    assert core.level == 1
    assert core.grants_saves == SAVES[name]
    assert core.choice_kind == "skill"
    assert core.choice_count == SKILL_COUNT[name]
    assert set(core.choice_from) == SKILL_LISTS[name]


def _of_kind(cls, kind, **match):
    return [
        f
        for f in cls.features
        if f.choice_kind == kind and all(getattr(f, k) == v for k, v in match.items())
    ]


def test_feat_and_expertise_choices():
    classes = _by_name()
    for name, asi_count in (("Paladin", 4), ("Ranger", 4), ("Rogue", 5)):
        asis = [f for f in classes[name].features if f.name.startswith("Ability Score")]
        assert len(asis) == asi_count
        assert all(f.choice_kind == "feat" and f.choice_count == 1 for f in asis)
        boons = _of_kind(classes[name], "feat", choice_from=("epic_boon",))
        assert [(f.name, f.level) for f in boons] == [("Epic Boon", 19)]
    for name in ("Paladin", "Ranger"):
        styles = _of_kind(classes[name], "feat", choice_from=("fighting_style",))
        assert [(f.name, f.level) for f in styles] == [("Fighting Style", 2)]
    assert not _of_kind(classes["Rogue"], "feat", choice_from=("fighting_style",))
    ranger = [(f.level, f.choice_count) for f in _of_kind(classes["Ranger"], "expertise")]
    assert ranger == [(2, 1), (9, 2)]
    rogue = [(f.level, f.choice_count) for f in _of_kind(classes["Rogue"], "expertise")]
    assert rogue == [(1, 2), (6, 2)]


def test_hunter_options_and_slippery_mind():
    hunter = _by_name()["Ranger"].subclasses[0]
    options = {f.name: [o.name for o in f.options] for f in hunter.features if f.options}
    assert options == {
        "Hunter's Prey": ["Colossus Slayer", "Horde Breaker"],
        "Defensive Tactics": ["Escape the Horde", "Multiattack Defense"],
    }
    assert all(
        f.choice_kind == "option" and f.choice_count == 1 for f in hunter.features if f.options
    )
    slippery = [f for f in _by_name()["Rogue"].features if f.name == "Slippery Mind"]
    assert slippery[0].grants_saves == ("wisdom", "charisma")


def test_module_passes_shape_checks():
    assert srd_module_errors(module) == []
