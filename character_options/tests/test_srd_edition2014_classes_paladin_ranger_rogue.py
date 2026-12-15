"""Tests for the 2014 (SRD 5.1) Paladin, Ranger and Rogue data."""

import pytest

from accounts.models import Club
from character_options import srd_seed
from character_options.editions import SEEDED_EDITIONS
from character_options.models import FeatureOption, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd import classes_paladin_ranger_rogue as module24
from character_options.srd import edition2014_classes_paladin_ranger_rogue as module
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U372")

NAMES = ("Paladin", "Ranger", "Rogue")
CLASS_LEVELS = {
    "Paladin": {1, 2, 3, 4, 5, 6, 8, 10, 11, 12, 14, 16, 18, 19},
    "Ranger": {1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 19, 20},
    "Rogue": set(range(1, 21)) - {9, 13, 17},
}
SUBCLASS_LEVELS = {
    "Paladin": {3, 7, 15, 20},
    "Ranger": {3, 7, 11, 15},
    "Rogue": {3, 9, 13, 17},
}
SUBCLASS_NAMES = {"Paladin": "Oath of Devotion", "Ranger": "Hunter", "Rogue": "Thief"}
EMPTY_LEVELS = {"Paladin": {9, 13, 17}, "Ranger": {9, 13, 17}, "Rogue": set()}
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
        "performance",
        "persuasion",
        "sleight_of_hand",
        "stealth",
    },
}
ASI_LEVELS = {
    "Paladin": [4, 8, 12, 16, 19],
    "Ranger": [4, 8, 12, 16, 19],
    "Rogue": [4, 8, 10, 12, 16, 19],
}


def _by_name():
    return {c.name: c for c in module.CLASSES}


def test_edition_and_classes():
    assert module.EDITION == "2014"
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
def test_proficiencies_and_subclass_pick(name):
    cls = _by_name()[name]
    prof = cls.features[0]
    assert (prof.name, prof.level, prof.class_role) == ("Proficiencies", 1, "first")
    assert prof.grants_saves == SAVES[name]
    assert (prof.choice_kind, prof.choice_count) == ("skill", SKILL_COUNT[name])
    assert set(prof.choice_from) == SKILL_LISTS[name]
    picks = [f for f in cls.features if f.choice_kind == "subclass"]
    assert [(f.level, f.choice_count) for f in picks] == [(3, 1)]


@pytest.mark.parametrize("name", NAMES)
def test_ability_score_improvements_and_no_boon(name):
    cls = _by_name()[name]
    asis = [f for f in cls.features if f.name.startswith("Ability Score Improvement")]
    assert [f.level for f in asis] == ASI_LEVELS[name]
    assert all(f.choice_kind == "feat" and f.choice_count == 1 and not f.choice_from for f in asis)
    assert not [f for f in cls.features if "Boon" in f.name]


def test_fighting_styles_are_options():
    for name, styles in (
        ("Paladin", {"Defense", "Dueling", "Great Weapon Fighting", "Protection"}),
        ("Ranger", {"Archery", "Defense", "Dueling", "Two-Weapon Fighting"}),
    ):
        (style,) = [f for f in _by_name()[name].features if f.name == "Fighting Style"]
        assert (style.level, style.choice_kind, style.choice_count) == (2, "option", 1)
        assert {o.name for o in style.options} == styles
    assert not [f for f in _by_name()["Rogue"].features if f.name == "Fighting Style"]


def test_ranger_enemy_and_terrain_options():
    feats = {f.name: f for f in _by_name()["Ranger"].features}
    for name, level, count in (
        ("Favored Enemy", 1, 14),
        ("Favored Enemy (level 6)", 6, 14),
        ("Favored Enemy (level 14)", 14, 14),
        ("Natural Explorer", 1, 7),
        ("Natural Explorer (level 6)", 6, 7),
        ("Natural Explorer (level 10)", 10, 7),
    ):
        assert feats[name].level == level
        assert feats[name].choice_kind == "option"
        assert len(feats[name].options) == count


def test_hunter_options():
    hunter = _by_name()["Ranger"].subclasses[0]
    options = {f.name: [o.name for o in f.options] for f in hunter.features}
    assert options == {
        "Hunter's Prey": ["Colossus Slayer", "Giant Killer", "Horde Breaker"],
        "Defensive Tactics": ["Escape the Horde", "Multiattack Defense", "Steel Will"],
        "Multiattack": ["Volley", "Whirlwind Attack"],
        "Superior Hunter's Defense": ["Evasion", "Stand Against the Tide", "Uncanny Dodge"],
    }


def test_rogue_expertise_and_slippery_mind():
    rogue = {f.name: f for f in _by_name()["Rogue"].features}
    expertise = [f for f in rogue.values() if f.choice_kind == "expertise"]
    assert [(f.level, f.choice_count) for f in expertise] == [(1, 2), (6, 2)]
    assert rogue["Slippery Mind"].grants_saves == ("wisdom",)


def test_module_passes_shape_checks():
    assert srd_module_errors(module) == []


# Seeding.

CLASS_SET = set(NAMES)


def _snapshot(club, edition):
    rows = OptionFeature.objects.filter(
        club=club, character_class__name__in=CLASS_SET, edition=edition
    )
    subs = Subclass.objects.filter(club=club, character_class__name__in=CLASS_SET, edition=edition)
    return (
        sorted(
            rows.values_list(
                "id",
                "name",
                "level",
                "description",
                "choice_kind",
                "choice_count",
                "choice_from",
                "edition",
            )
        ),
        sorted(subs.values_list("id", "name", "description", "edition")),
    )


@pytest.mark.django_db
def test_seed_2014_next_to_2024(club_with_classes, monkeypatch):
    club = club_with_classes
    monkeypatch.setattr(srd_seed, "iter_srd_modules", lambda: [module24, module])
    seed_srd_features(club)
    before = _snapshot(club, "2024")
    assert before[0] and before[1]
    assert not OptionFeature.objects.filter(club=club, edition="2014").exists()

    report = seed_srd_features(club, editions=("2014",))
    assert report.conflicts == []
    assert report.added["options"] > 0
    assert _snapshot(club, "2024") == before

    new = OptionFeature.objects.filter(
        club=club, character_class__name__in=CLASS_SET, edition="2014"
    )
    assert new.count() == sum(len(c.features) for c in module.CLASSES)
    assert not OptionFeature.objects.filter(
        club=club, character_class__name__in=CLASS_SET, is_srd=True
    ).exclude(edition__in=("2014", "2024"))
    for name in NAMES:
        for edition in ("2014", "2024"):
            assert Subclass.objects.filter(
                club=club, name=SUBCLASS_NAMES[name], edition=edition
            ).exists()
    assert FeatureOption.objects.filter(feature__in=new).exists()

    assert seed_srd_features(club, editions=("2014",)).total_added == 0


@pytest.mark.django_db
def test_gate_closed_adds_no_2014_rows(club_with_classes):
    assert SEEDED_EDITIONS == ("2024",)
    club = club_with_classes
    seed_srd_features(club)
    assert not OptionFeature.objects.filter(club=club, edition="2014").exists()
    assert not Subclass.objects.filter(club=club, edition="2014").exists()


@pytest.fixture
def club_with_classes(db):
    club = Club.objects.create(name="Edition 2014 Club")
    seed_default_options(club)
    return club
