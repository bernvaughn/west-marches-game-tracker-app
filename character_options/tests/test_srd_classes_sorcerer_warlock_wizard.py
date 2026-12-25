"""Table checks for the Sorcerer, Warlock and Wizard SRD data."""

import pytest

from character_options.srd import classes_sorcerer_warlock_wizard as module
from character_options.tests.test_srd_shape import srd_module_errors

ASI = (4, 8, 12, 16)

EXPECTED = {
    "Sorcerer": {
        "saves": {"constitution", "charisma"},
        "skills": {"arcana", "deception", "insight", "intimidation", "persuasion", "religion"},
        "features": {
            1: ["Core Sorcerer Traits", "Spellcasting", "Innate Sorcery"],
            2: ["Font of Magic", "Metamagic"],
            3: ["Sorcerer Subclass"],
            5: ["Sorcerous Restoration"],
            7: ["Sorcery Incarnate"],
            10: ["Metamagic (level 10)"],
            17: ["Metamagic (level 17)"],
            19: ["Epic Boon"],
            20: ["Arcane Apotheosis"],
        },
        "subclass": "Draconic Sorcery",
        "subclass_features": {
            3: ["Draconic Resilience", "Draconic Spells"],
            6: ["Elemental Affinity"],
            14: ["Dragon Wings"],
            18: ["Dragon Companion"],
        },
        "empty": {9, 11, 13, 15},
    },
    "Warlock": {
        "saves": {"wisdom", "charisma"},
        "skills": {
            "arcana",
            "deception",
            "history",
            "intimidation",
            "investigation",
            "nature",
            "religion",
        },
        "features": {
            1: ["Core Warlock Traits", "Eldritch Invocations", "Pact Magic"],
            2: ["Magical Cunning"],
            3: ["Warlock Subclass"],
            9: ["Contact Patron"],
            11: ["Mystic Arcanum (level 6 spell)"],
            13: ["Mystic Arcanum (level 7 spell)"],
            15: ["Mystic Arcanum (level 8 spell)"],
            17: ["Mystic Arcanum (level 9 spell)"],
            19: ["Epic Boon"],
            20: ["Eldritch Master"],
        },
        "subclass": "Fiend Patron",
        "subclass_features": {
            3: ["Dark One's Blessing", "Fiend Spells"],
            6: ["Dark One's Own Luck"],
            10: ["Fiendish Resilience"],
            14: ["Hurl Through Hell"],
        },
        "empty": {5, 7, 18},
    },
    "Wizard": {
        "saves": {"intelligence", "wisdom"},
        "skills": {
            "arcana",
            "history",
            "insight",
            "investigation",
            "medicine",
            "nature",
            "religion",
        },
        "features": {
            1: ["Core Wizard Traits", "Spellcasting", "Ritual Adept", "Arcane Recovery"],
            2: ["Scholar"],
            3: ["Wizard Subclass"],
            5: ["Memorize Spell"],
            18: ["Spell Mastery"],
            19: ["Epic Boon"],
            20: ["Signature Spells"],
        },
        "subclass": "Evoker",
        "subclass_features": {
            3: ["Evocation Savant", "Potent Cantrip"],
            6: ["Sculpt Spells"],
            10: ["Empowered Evocation"],
            14: ["Overchannel"],
        },
        "empty": {7, 9, 11, 13, 15, 17},
    },
}


def _by_level(features):
    levels = {}
    for feature in features:
        levels.setdefault(feature.level, []).append(feature.name)
    return levels


def _cls(name):
    return {c.name: c for c in module.CLASSES}[name]


def _non_asi(features):
    return [f for f in features if not f.name.startswith("Ability Score Improvement")]


@pytest.mark.story("U333")
def test_classes_and_subclasses():
    assert [c.name for c in module.CLASSES] == ["Sorcerer", "Warlock", "Wizard"]
    for name, expected in EXPECTED.items():
        assert [s.name for s in _cls(name).subclasses] == [expected["subclass"]]


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", list(EXPECTED))
def test_feature_tables_match(name):
    expected = EXPECTED[name]
    cls = _cls(name)
    assert _by_level(_non_asi(cls.features)) == expected["features"]
    assert _by_level(cls.subclasses[0].features) == expected["subclass_features"]
    asi = [f.level for f in cls.features if f.name.startswith("Ability Score Improvement")]
    assert asi == list(ASI)
    covered = set(expected["features"]) | set(expected["subclass_features"]) | set(ASI)
    assert covered | expected["empty"] == set(range(1, 21))
    assert not covered & expected["empty"] - {3}


@pytest.mark.story("U333")
@pytest.mark.parametrize("name", list(EXPECTED))
def test_subclass_choice_saves_and_skills(name):
    expected = EXPECTED[name]
    cls = _cls(name)
    subclass = [f for f in cls.features if f.choice_kind == "subclass"]
    assert [(f.level, f.choice_count) for f in subclass] == [(3, 1)]
    savers = [f for f in cls.features if f.grants_saves]
    assert [f.name for f in savers] == [f"Core {name} Traits"]
    core = savers[0]
    assert set(core.grants_saves) == expected["saves"] and len(core.grants_saves) == 2
    assert (core.choice_kind, core.choice_count) == ("skill", 2)
    assert set(core.choice_from) == expected["skills"]


@pytest.mark.story("U333")
def test_feat_and_option_choices():
    for cls in module.CLASSES:
        asi = [f for f in cls.features if f.name.startswith("Ability Score Improvement")]
        assert all(f.choice_kind == "feat" and f.choice_from == ("origin", "general") for f in asi)
        boons = [f for f in cls.features if f.name == "Epic Boon"]
        assert [(f.choice_kind, f.choice_from) for f in boons] == [("feat", ("epic_boon",))]
    meta = [f for f in _cls("Sorcerer").features if f.name.startswith("Metamagic")]
    assert [f.level for f in meta] == [2, 10, 17]
    assert all(f.choice_kind == "option" and f.choice_count == 2 for f in meta)
    assert all(len(f.options) == 10 for f in meta)
    inv = next(f for f in _cls("Warlock").features if f.name == "Eldritch Invocations")
    assert (inv.level, inv.choice_kind, inv.choice_count, len(inv.options)) == (1, "option", 0, 28)
    assert inv.choice_count_kind == "table"
    affinity = _cls("Sorcerer").subclasses[0].features[2]
    assert affinity.name == "Elemental Affinity" and len(affinity.options) == 5
    scholar = next(f for f in _cls("Wizard").features if f.name == "Scholar")
    assert scholar.choice_kind == "expertise" and len(scholar.choice_from) == 6


@pytest.mark.story("U333")
def test_module_shape():
    assert srd_module_errors(module) == []
