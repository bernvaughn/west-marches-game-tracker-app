"""Table, shape, seed and gate checks for the 2014 Sorcerer, Warlock and Wizard SRD data."""

import pytest

from accounts.models import Club
from character_options import srd_seed
from character_options.models import CharacterClass, FeatureOption, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd import edition2014_classes_sorcerer_warlock_wizard as module
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

ASI = [4, 8, 12, 16, 19]

EXPECTED = {
    "Sorcerer": {
        "saves": {"constitution", "charisma"},
        "skills": {"arcana", "deception", "insight", "intimidation", "persuasion", "religion"},
        "choice_level": 1,
        "features": {
            1: ["Proficiencies", "Spellcasting", "Sorcerous Origin"],
            2: ["Font of Magic"],
            3: ["Metamagic"],
            10: ["Metamagic (level 10)"],
            17: ["Metamagic (level 17)"],
            20: ["Sorcerous Restoration"],
        },
        "subclass": "Draconic Bloodline",
        "subclass_features": {
            1: ["Dragon Ancestor", "Draconic Resilience"],
            6: ["Elemental Affinity"],
            14: ["Dragon Wings"],
            18: ["Draconic Presence"],
        },
        "empty": {5, 7, 9, 11, 13, 15},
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
        "choice_level": 1,
        "features": {
            1: ["Proficiencies", "Otherworldly Patron", "Pact Magic"],
            2: ["Eldritch Invocations"],
            3: ["Pact Boon"],
            11: ["Mystic Arcanum (level 6 spell)"],
            13: ["Mystic Arcanum (level 7 spell)"],
            15: ["Mystic Arcanum (level 8 spell)"],
            17: ["Mystic Arcanum (level 9 spell)"],
            20: ["Eldritch Master"],
        },
        "subclass": "The Fiend",
        "subclass_features": {
            1: ["Expanded Spell List", "Dark One's Blessing"],
            6: ["Dark One's Own Luck"],
            10: ["Fiendish Resilience"],
            14: ["Hurl Through Hell"],
        },
        "empty": {5, 7, 9, 18},
    },
    "Wizard": {
        "saves": {"intelligence", "wisdom"},
        "skills": {"arcana", "history", "insight", "investigation", "medicine", "religion"},
        "choice_level": 2,
        "features": {
            1: ["Proficiencies", "Spellcasting", "Arcane Recovery"],
            2: ["Arcane Tradition"],
            18: ["Spell Mastery"],
            20: ["Signature Spells"],
        },
        "subclass": "School of Evocation",
        "subclass_features": {
            2: ["Evocation Savant", "Sculpt Spells"],
            6: ["Potent Cantrip"],
            10: ["Empowered Evocation"],
            14: ["Overchannel"],
        },
        "empty": {3, 5, 7, 9, 11, 13, 15, 17},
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


@pytest.mark.story("U372")
def test_edition_classes_and_subclasses():
    assert module.EDITION == "2014"
    assert [c.name for c in module.CLASSES] == ["Sorcerer", "Warlock", "Wizard"]
    for name, expected in EXPECTED.items():
        assert [s.name for s in _cls(name).subclasses] == [expected["subclass"]]


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", list(EXPECTED))
def test_feature_tables_match(name):
    expected = EXPECTED[name]
    cls = _cls(name)
    assert _by_level(_non_asi(cls.features)) == expected["features"]
    assert _by_level(cls.subclasses[0].features) == expected["subclass_features"]
    asi = [f.level for f in cls.features if f.name.startswith("Ability Score Improvement")]
    assert asi == ASI
    covered = set(expected["features"]) | set(expected["subclass_features"]) | set(ASI)
    assert covered | expected["empty"] == set(range(1, 21))
    assert not covered & expected["empty"]


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", list(EXPECTED))
def test_subclass_choice_saves_and_skills(name):
    expected = EXPECTED[name]
    cls = _cls(name)
    subclass = [f for f in cls.features if f.choice_kind == "subclass"]
    assert [(f.level, f.choice_count) for f in subclass] == [(expected["choice_level"], 1)]
    savers = [f for f in cls.features if f.grants_saves]
    assert [f.name for f in savers] == ["Proficiencies"]
    core = savers[0]
    assert (core.level, core.class_role) == (1, "first")
    assert set(core.grants_saves) == expected["saves"] and len(core.grants_saves) == 2
    assert (core.choice_kind, core.choice_count) == ("skill", 2)
    assert set(core.choice_from) == expected["skills"]


@pytest.mark.story("U372")
def test_feat_and_option_choices():
    for cls in module.CLASSES:
        asi = [f for f in cls.features if f.name.startswith("Ability Score Improvement")]
        assert all(f.choice_kind == "feat" and f.choice_count == 1 for f in asi)
        assert not [f for f in cls.features if f.name == "Epic Boon"]
    meta = [f for f in _cls("Sorcerer").features if f.name.startswith("Metamagic")]
    assert [(f.level, f.choice_count, len(f.options)) for f in meta] == [
        (3, 2, 8),
        (10, 1, 8),
        (17, 1, 8),
    ]
    warlock = {f.name: f for f in _cls("Warlock").features}
    inv = warlock["Eldritch Invocations"]
    assert (inv.level, inv.choice_kind, inv.choice_count, len(inv.options)) == (2, "option", 0, 32)
    assert inv.choice_count_kind == "table"
    boon = warlock["Pact Boon"]
    assert (boon.level, boon.choice_count, len(boon.options)) == (3, 1, 3)
    ancestor = _cls("Sorcerer").subclasses[0].features[0]
    assert ancestor.name == "Dragon Ancestor"
    assert (ancestor.choice_kind, ancestor.choice_count, len(ancestor.options)) == ("option", 1, 10)


@pytest.mark.story("U372")
def test_module_shape():
    assert srd_module_errors(module) == []


def _snapshot24(club):
    return (
        sorted(
            OptionFeature.objects.filter(club=club, edition="2024").values_list(
                "character_class__name", "name", "level", "description"
            ),
            key=str,
        ),
        sorted(
            Subclass.objects.filter(club=club, edition="2024").values_list(
                "character_class__name", "name"
            )
        ),
        FeatureOption.objects.filter(feature__club=club, feature__edition="2024").count(),
    )


@pytest.fixture
def club24():
    club = Club.objects.create(name="Edition 2014 Club")
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return club


@pytest.mark.django_db
@pytest.mark.story("U372")
def test_seeds_2014_next_to_2024(club24):
    before = _snapshot24(club24)
    report = seed_srd_features(club24, editions=("2014",))
    assert not report.conflicts
    for cls in module.CLASSES:
        db_class = CharacterClass.objects.get(club=club24, name=cls.name)
        for feature in cls.features:
            row = OptionFeature.objects.get(
                club=club24, character_class=db_class, name=feature.name, edition="2014"
            )
            assert row.is_srd and row.level == feature.level
        subs = Subclass.objects.filter(club=club24, character_class=db_class, edition="2014")
        assert [s.name for s in subs] == [cls.subclasses[0].name]
        assert subs[0].is_srd
    assert _snapshot24(club24) == before
    assert seed_srd_features(club24, editions=("2014",)).total_added == 0


@pytest.mark.django_db
@pytest.mark.story("U372")
def test_closed_gate_adds_no_2014_rows(club24, monkeypatch):
    monkeypatch.setattr(srd_seed, "SEEDED_EDITIONS", ("2024",))
    seed_srd_features(club24)
    assert not OptionFeature.objects.filter(club=club24, edition="2014").exists()
    assert not Subclass.objects.filter(club=club24, edition="2014").exists()
