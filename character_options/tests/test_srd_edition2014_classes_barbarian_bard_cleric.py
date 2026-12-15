"""Tests for the 2014 (SRD 5.1) Barbarian, Bard and Cleric data."""

import pytest

from accounts.models import Club
from character_options import srd_seed
from character_options.models import OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd import edition2014_classes_barbarian_bard_cleric as module
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.story("U372")

NAMES = ["Barbarian", "Bard", "Cleric"]
CLASS_LEVELS = {
    "Barbarian": {1, 2, 3, 4, 5, 7, 8, 9, 11, 12, 15, 16, 18, 19, 20},
    "Bard": {1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 19, 20},
    "Cleric": {1, 2, 4, 5, 8, 10, 12, 16, 19, 20},
}
SUBCLASS_LEVELS = {
    "Barbarian": {3, 6, 10, 14},
    "Bard": {3, 6, 14},
    "Cleric": {1, 2, 6, 8, 17},
}
EMPTY_LEVELS = {
    "Barbarian": {13, 17},
    "Bard": {7, 9, 11, 13, 15, 17},
    "Cleric": {3, 7, 9, 11, 13, 14, 15, 18},
}
SUBCLASS_NAMES = {
    "Barbarian": "Path of the Berserker",
    "Bard": "College of Lore",
    "Cleric": "Life Domain",
}
SUBCLASS_PICK = {
    "Barbarian": ("Primal Path", 3),
    "Bard": ("Bard College", 3),
    "Cleric": ("Divine Domain", 1),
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


def _of_kind(cls, kind):
    return [f for f in cls.features if f.choice_kind == kind]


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
def test_one_subclass_choice(name):
    subs = _of_kind(_by_name()[name], "subclass")
    assert len(subs) == 1
    assert (subs[0].name, subs[0].level, subs[0].choice_count) == (*SUBCLASS_PICK[name], 1)


@pytest.mark.parametrize("name", NAMES)
def test_proficiencies_grant_saves_and_skill_choice(name):
    first = _by_name()[name].features[0]
    assert (first.name, first.level, first.class_role) == ("Proficiencies", 1, "first")
    assert first.grants_saves == SAVES[name]
    assert first.choice_kind == "skill"
    assert first.choice_count == SKILL_COUNT[name]
    assert set(first.choice_from) == SKILL_LISTS[name]


@pytest.mark.parametrize("name", NAMES)
def test_feat_choices_have_no_epic_boon(name):
    feats = _of_kind(_by_name()[name], "feat")
    assert [f.level for f in feats] == [4, 8, 12, 16, 19]
    assert all(f.choice_count == 1 and f.choice_from == () for f in feats)
    assert len({f.name for f in feats}) == 5


def test_expertise_and_bonus_skills():
    classes = _by_name()
    bard = [(f.level, f.choice_count) for f in _of_kind(classes["Bard"], "expertise")]
    assert bard == [(3, 2), (10, 2)]
    bonus = classes["Bard"].subclasses[0].features[0]
    assert (bonus.name, bonus.choice_kind, bonus.choice_count) == (
        "Bonus Proficiencies",
        "skill",
        3,
    )


def test_module_passes_shape_checks():
    assert srd_module_errors(module) == []


def _rows(cls):
    return [("class", f.name, f.level) for f in cls.features], [
        ("sub", f.name, f.level) for f in cls.subclasses[0].features
    ]


def _snapshot(club):
    features = OptionFeature.objects.filter(club=club, edition="2024").order_by("id")
    subclasses = Subclass.objects.filter(club=club, edition="2024").order_by("id")
    return (
        list(features.values_list("id", "name", "level", "edition", "description")),
        list(subclasses.values_list("id", "name", "edition", "description")),
    )


@pytest.fixture
def club(db):
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_default_options(club)
    return club


@pytest.mark.django_db
def test_seed_2014_next_to_2024(club):
    seed_srd_features(club, editions=("2024",))
    before = _snapshot(club)
    assert before[0] and before[1]
    assert not OptionFeature.objects.filter(club=club, edition="2014").exists()

    report = seed_srd_features(club, editions=("2014",))
    assert not [
        line for line in report.conflicts if line.split(":")[1].split("/")[0].strip() in NAMES
    ]

    for name, cls in _by_name().items():
        class_rows, sub_rows = _rows(cls)
        own = OptionFeature.objects.filter(club=club, edition="2014")
        class_feats = own.filter(character_class__name=name).exclude(class_role="added")
        assert class_feats.count() == len(class_rows)
        assert {(f.name, f.level) for f in class_feats} == {(n, lv) for _, n, lv in class_rows}
        sub_feats = own.filter(subclass__character_class__name=name)
        assert {(f.name, f.level) for f in sub_feats} == {(n, lv) for _, n, lv in sub_rows}
        assert {f.subclass.name for f in sub_feats} == {SUBCLASS_NAMES[name]}
        subclass = Subclass.objects.get(
            club=club, character_class__name=name, name=SUBCLASS_NAMES[name], edition="2014"
        )
        assert subclass.edition == "2014"
        assert Subclass.objects.filter(club=club, character_class__name=name).count() == 2

    assert _snapshot(club) == before


@pytest.mark.django_db
def test_closed_gate_adds_none(club, monkeypatch):
    monkeypatch.setattr(srd_seed, "SEEDED_EDITIONS", ("2024",))
    seed_srd_features(club)
    assert not OptionFeature.objects.filter(club=club, edition="2014").exists()
    assert not Subclass.objects.filter(club=club, edition="2014").exists()
