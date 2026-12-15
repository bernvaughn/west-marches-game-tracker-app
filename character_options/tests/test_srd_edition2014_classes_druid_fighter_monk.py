"""Table checks and seed checks for the 2014 Druid, Fighter and Monk data (SRD 5.1)."""

import pytest

from accounts.models import Club
from character_options import srd_seed
from character_options.models import CharacterClass, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd import classes_druid_fighter_monk, iter_srd_modules
from character_options.srd import edition2014_classes_druid_fighter_monk as module
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

NAMES = ["Druid", "Fighter", "Monk"]
STYLES = [
    "Archery",
    "Defense",
    "Dueling",
    "Great Weapon Fighting",
    "Protection",
    "Two-Weapon Fighting",
]
EXPECTED = {
    "Druid": {
        1: {"Druidic", "Spellcasting"},
        2: {"Wild Shape", "Druid Circle"},
        4: {"Wild Shape Improvement", "Ability Score Improvement"},
        8: {"Wild Shape Improvement (level 8)", "Ability Score Improvement (level 8)"},
        12: {"Ability Score Improvement (level 12)"},
        16: {"Ability Score Improvement (level 16)"},
        18: {"Timeless Body", "Beast Spells"},
        19: {"Ability Score Improvement (level 19)"},
        20: {"Archdruid"},
    },
    "Fighter": {
        1: {"Fighting Style", "Second Wind"},
        2: {"Action Surge"},
        3: {"Martial Archetype"},
        4: {"Ability Score Improvement"},
        5: {"Extra Attack"},
        6: {"Ability Score Improvement (level 6)"},
        8: {"Ability Score Improvement (level 8)"},
        9: {"Indomitable"},
        11: {"Extra Attack (2)"},
        12: {"Ability Score Improvement (level 12)"},
        13: {"Indomitable (two uses)"},
        14: {"Ability Score Improvement (level 14)"},
        16: {"Ability Score Improvement (level 16)"},
        17: {"Indomitable (three uses)", "Action Surge (two uses)"},
        19: {"Ability Score Improvement (level 19)"},
        20: {"Extra Attack (3)"},
    },
    "Monk": {
        1: {"Unarmored Defense", "Martial Arts"},
        2: {"Ki", "Unarmored Movement"},
        3: {"Monastic Tradition", "Deflect Missiles"},
        4: {"Ability Score Improvement", "Slow Fall"},
        5: {"Extra Attack", "Stunning Strike"},
        6: {"Ki-Empowered Strikes"},
        7: {"Evasion", "Stillness of Mind"},
        8: {"Ability Score Improvement (level 8)"},
        9: {"Unarmored Movement Improvement"},
        10: {"Purity of Body"},
        12: {"Ability Score Improvement (level 12)"},
        13: {"Tongue of the Sun and Moon"},
        14: {"Diamond Soul"},
        15: {"Timeless Body"},
        16: {"Ability Score Improvement (level 16)"},
        18: {"Empty Body"},
        19: {"Ability Score Improvement (level 19)"},
        20: {"Perfect Self"},
    },
}
SAVES = {
    "Druid": ["intelligence", "wisdom"],
    "Fighter": ["strength", "constitution"],
    "Monk": ["strength", "dexterity"],
}
SKILLS = {
    "Druid": {
        "arcana",
        "animal_handling",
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
        "perception",
        "survival",
    },
    "Monk": {"acrobatics", "athletics", "history", "insight", "religion", "stealth"},
}
PICKS = {
    "Druid": ("Druid Circle", 2),
    "Fighter": ("Martial Archetype", 3),
    "Monk": ("Monastic Tradition", 3),
}
SUBCLASSES = {
    "Druid": ("Circle of the Land", [2, 2, 3, 6, 10, 14]),
    "Fighter": ("Champion", [3, 7, 10, 15, 18]),
    "Monk": ("Way of the Open Hand", [3, 6, 11, 17]),
}
NO_FEATURE_LEVELS = {"Druid": {5, 7, 9, 11, 13, 15, 17}, "Fighter": set(), "Monk": set()}


def _classes():
    return {c.name: c for c in module.CLASSES}


@pytest.mark.story("U372")
def test_module_has_the_right_shape():
    assert module.EDITION == "2014"
    assert srd_module_errors(module) == []
    assert set(_classes()) == set(NAMES)


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", NAMES)
def test_class_features_match_the_class_table(name):
    actual = {}
    for feature in _classes()[name].features:
        if feature.name == "Proficiencies":
            continue
        actual.setdefault(feature.level, set()).add(feature.name)
    expected = {k: set(v) for k, v in EXPECTED[name].items()}
    # The subclass pick sits in the class features.
    expected.setdefault(PICKS[name][1], set()).add(PICKS[name][0])
    assert actual == expected


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", NAMES)
def test_every_level_is_covered(name):
    cls = _classes()[name]
    levels = {f.level for f in cls.features}
    for sub in cls.subclasses:
        levels |= {f.level for f in sub.features}
    assert set(range(1, 21)) - NO_FEATURE_LEVELS[name] <= levels
    assert not levels & NO_FEATURE_LEVELS[name]


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", NAMES)
def test_proficiencies_grant_saves_and_skill_choice(name):
    prof = next(f for f in _classes()[name].features if f.name == "Proficiencies")
    assert prof.level == 1
    assert prof.class_role == "first"
    assert list(prof.grants_saves) == SAVES[name]
    assert (prof.choice_kind, prof.choice_count) == ("skill", 2)
    assert set(prof.choice_from) == SKILLS[name]


@pytest.mark.story("U372")
@pytest.mark.parametrize("name", NAMES)
def test_one_subclass_pick_and_one_subclass(name):
    cls = _classes()[name]
    picks = [f for f in cls.features if f.choice_kind == "subclass"]
    assert [(f.name, f.level, f.choice_count) for f in picks] == [(*PICKS[name], 1)]
    (sub,) = cls.subclasses
    sub_name, levels = SUBCLASSES[name]
    assert sub.name == sub_name
    assert sorted(f.level for f in sub.features) == levels


@pytest.mark.story("U372")
def test_feat_and_option_choices():
    for cls in module.CLASSES:
        names = [f.name for f in cls.features]
        assert "Epic Boon" not in names
        assert any(n.startswith("Ability Score Improvement") for n in names)
        for feature in cls.features:
            if feature.name.startswith("Ability Score Improvement"):
                assert (feature.choice_kind, feature.choice_from) == ("feat", ())
    fighter = _classes()["Fighter"]
    style = next(f for f in fighter.features if f.name == "Fighting Style")
    extra = next(f for f in fighter.subclasses[0].features if f.name == "Additional Fighting Style")
    for feature in (style, extra):
        assert feature.choice_kind == "option"
        assert [o.name for o in feature.options] == STYLES
    assert "level 1" in extra.description
    spells = next(
        f for f in _classes()["Druid"].subclasses[0].features if f.name == "Circle Spells"
    )
    assert spells.choice_kind == "option"
    assert [o.name for o in spells.options] == [
        "Arctic",
        "Coast",
        "Desert",
        "Forest",
        "Grassland",
        "Mountain",
        "Swamp",
    ]
    monk = {f.name: f for f in _classes()["Monk"].features}
    assert len(monk["Diamond Soul"].grants_saves) == 6


def _rows(club):
    """Snapshot the 2024 rows of the three classes and their subclasses."""
    classes = CharacterClass.objects.for_club(club).filter(name__in=NAMES)
    features = OptionFeature.objects.filter(character_class__in=classes)
    subclass_features = OptionFeature.objects.filter(subclass__character_class__in=classes)
    snap = set()
    for row in [*features, *subclass_features]:
        if row.edition == "2024":
            snap.add((row.pk, row.name, row.level, row.description, row.edition, row.class_role))
    subs = {
        (s.pk, s.name, s.edition)
        for s in Subclass.objects.filter(character_class__in=classes, edition="2024")
    }
    return snap, subs


def _count_2014(club):
    classes = CharacterClass.objects.for_club(club).filter(name__in=NAMES)
    feats = OptionFeature.objects.filter(character_class__in=classes, edition="2014").count()
    sub_feats = OptionFeature.objects.filter(
        subclass__character_class__in=classes, edition="2014"
    ).count()
    subs = Subclass.objects.filter(character_class__in=classes, edition="2014").count()
    return feats, sub_feats, subs


@pytest.mark.story("U372")
@pytest.mark.django_db
def test_seeding_2014_leaves_2024_rows_alone(monkeypatch):
    club = Club.objects.create(name="Edition Club")
    seed_default_options(club)
    monkeypatch.setattr(srd_seed, "iter_srd_modules", lambda: [classes_druid_fighter_monk, module])
    first = seed_srd_features(club, editions=("2024",))
    assert not first.conflicts
    assert _count_2014(club) == (0, 0, 0)
    before = _rows(club)
    assert before[0]
    assert {s[1] for s in before[1]} == {
        s.name for c in classes_druid_fighter_monk.CLASSES for s in c.subclasses
    }

    report = seed_srd_features(club, editions=("2014",))
    assert not report.conflicts
    assert not report.no_match
    expected_feats = sum(len(c.features) for c in module.CLASSES)
    expected_sub_feats = sum(len(s.features) for c in module.CLASSES for s in c.subclasses)
    assert _count_2014(club) == (expected_feats, expected_sub_feats, 3)
    classes = CharacterClass.objects.for_club(club).filter(name__in=NAMES)
    assert report.added["features"] == expected_feats + expected_sub_feats
    assert report.added["subclasses"] == 3
    assert not OptionFeature.objects.filter(character_class__in=classes, edition="").exists()
    assert Subclass.objects.filter(name="Champion").count() == 2
    assert _rows(club) == before

    again = seed_srd_features(club, editions=("2014",))
    assert again.total_added == 0


@pytest.mark.story("U372")
@pytest.mark.django_db
def test_closed_gate_adds_no_2014_rows(monkeypatch):
    club = Club.objects.create(name="Gate Club")
    seed_default_options(club)
    monkeypatch.setattr(srd_seed, "SEEDED_EDITIONS", ("2024",))
    assert module in list(iter_srd_modules())
    seed_srd_features(club)
    assert _count_2014(club) == (0, 0, 0)
    assert not OptionFeature.objects.filter(edition="2014").exists()
    assert not Subclass.objects.filter(edition="2014").exists()
