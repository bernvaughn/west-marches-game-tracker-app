"""Tests for the SRD multiclass traits and the first class marking."""

import pytest

from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from character_options.services import seed_default_options
from character_options.srd import (
    classes_barbarian_bard_cleric,
    classes_druid_fighter_monk,
    classes_paladin_ranger_rogue,
    classes_sorcerer_warlock_wizard,
    multiclass_traits,
)
from character_options.srd_seed import seed_srd_features

NAMES = [
    "Barbarian",
    "Bard",
    "Cleric",
    "Druid",
    "Fighter",
    "Monk",
    "Paladin",
    "Ranger",
    "Rogue",
    "Sorcerer",
    "Warlock",
    "Wizard",
]
MODULES = (
    classes_barbarian_bard_cleric,
    classes_druid_fighter_monk,
    classes_paladin_ranger_rogue,
    classes_sorcerer_warlock_wizard,
)


def _core_features():
    for module in MODULES:
        for cls in module.CLASSES:
            for feature in cls.features:
                yield cls, feature


@pytest.mark.story("U354")
def test_twelve_classes_one_added_feature_each():
    assert [c.name for c in multiclass_traits.CLASSES] == NAMES
    for cls in multiclass_traits.CLASSES:
        assert cls.subclasses == ()
        (feature,) = cls.features
        assert feature.name == f"Multiclass {cls.name} Traits"
        assert feature.level == 1
        assert feature.class_role == "added"
        assert feature.grants_saves == ()
        assert len(feature.description) <= rules.SRD_SUMMARY_MAX


@pytest.mark.story("U355")
def test_skill_choices():
    by_name = {c.name: c.features[0] for c in multiclass_traits.CLASSES}
    core = {c.name: f for c, f in _core_features() if f.name == f"Core {c.name} Traits"}
    for name in ("Bard", "Ranger", "Rogue"):
        assert by_name[name].choice_kind == "skill"
        assert by_name[name].choice_count == 1
    assert by_name["Bard"].choice_from == ()
    for name in ("Ranger", "Rogue"):
        assert by_name[name].choice_from == core[name].choice_from
    for name in set(NAMES) - {"Bard", "Ranger", "Rogue"}:
        assert by_name[name].choice_kind == ""
        assert by_name[name].choice_count == 0


@pytest.mark.story("U354")
def test_core_traits_are_first_in_the_data():
    for cls, feature in _core_features():
        expected = "first" if feature.name == f"Core {cls.name} Traits" else "any"
        assert feature.class_role == expected, feature.name


@pytest.mark.story("U354")
@pytest.mark.story("U355")
def test_seeding_a_club(club):
    seed_default_options(club)
    report = seed_srd_features(club)
    assert report.conflicts == []
    for name in NAMES:
        char_class = CharacterClass.objects.for_club(club).get(name__iexact=name)
        roles = dict(
            OptionFeature.objects.for_club(club)
            .filter(character_class=char_class, level=1)
            .values_list("name", "class_role")
        )
        assert roles[f"Multiclass {name} Traits"] == "added"
        assert roles[f"Core {name} Traits"] == "first"


@pytest.mark.story("U355")
def test_existing_club_is_marked_and_second_run_adds_nothing(club):
    seed_default_options(club)
    seed_srd_features(club)
    core = OptionFeature.objects.for_club(club).filter(name="Core Fighter Traits").get()
    OptionFeature.objects.filter(pk=core.pk).update(class_role="any")
    report = seed_srd_features(club)
    core.refresh_from_db()
    assert core.class_role == "first"
    assert report.marked_first == 1
    assert report.total_added == 0
    again = seed_srd_features(club)
    assert again.total_added == 0
    assert again.marked_first == 0


@pytest.mark.story("U355")
def test_dry_run_leaves_core_traits_alone(club):
    seed_default_options(club)
    seed_srd_features(club)
    core = OptionFeature.objects.for_club(club).filter(name="Core Fighter Traits").get()
    OptionFeature.objects.filter(pk=core.pk).update(class_role="any")
    report = seed_srd_features(club, apply=False)
    core.refresh_from_db()
    assert core.class_role == "any"
    assert report.marked_first == 1
