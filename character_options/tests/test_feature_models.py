"""Tests for subclass, feat, feature and option models and feature rules."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from character_build.models import CharacterChoice, CharacterChoiceChange
from character_options import rules
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import delete_blockers, pick_usage
from player_characters.models import ABILITIES

ABILITY_KEYS = {key for key, _short, _label in ABILITIES}


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def elf(club):
    return Species.objects.create(club=club, name="Elf")


def make_feature(club, source_field, source, name="Second Wind", **extra):
    return OptionFeature.objects.create(club=club, name=name, **{source_field: source}, **extra)


@pytest.mark.story("U323")
def test_skills_and_saves():
    assert len(rules.SKILLS) == 18
    assert len(rules.SKILL_KEYS) == 18
    assert {ability for _k, _l, ability in rules.SKILLS} <= ABILITY_KEYS
    assert [key for key, _label in rules.SAVES] == [key for key, _s, _l in ABILITIES]


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_feature_needs_exactly_one_source(club, fighter, elf):
    with pytest.raises(IntegrityError), transaction.atomic():
        OptionFeature.objects.create(club=club, name="Orphan")
    with pytest.raises(IntegrityError), transaction.atomic():
        OptionFeature.objects.create(club=club, name="Both", species=elf, character_class=fighter)
    assert make_feature(club, "species", elf, "Fey Ancestry").source == elf


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_feature_name_unique_per_source_ignoring_case(club, fighter, elf):
    make_feature(club, "character_class", fighter, "Second Wind")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_feature(club, "character_class", fighter, "second wind")
    make_feature(club, "species", elf, "Second Wind")
    make_feature(club, "character_class", fighter, "Action Surge")


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_feature_level_and_choice_count_limits(club, fighter):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_feature(club, "character_class", fighter, "Too high", level=21)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_feature(club, "character_class", fighter, "Too many", choice_count=11)


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_subclass_name_unique_per_class_ignoring_case(club, fighter):
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    with pytest.raises(IntegrityError), transaction.atomic():
        Subclass.objects.create(club=club, character_class=fighter, name="champion")
    Subclass.objects.create(club=club, character_class=wizard, name="Champion")


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_feat_name_unique_per_club(club, other_club):
    Feat.objects.create(club=club, name="Alert", category="origin")
    with pytest.raises(IntegrityError), transaction.atomic():
        Feat.objects.create(club=club, name="ALERT")
    Feat.objects.create(club=other_club, name="Alert")


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_validate_feature_returns_every_error(club, elf):
    errors = rules.validate_feature(
        club,
        elf,
        {
            "name": "",
            "level": 25,
            "grants_skills": ["nope"],
            "grants_saves": ["nope"],
            "choice_kind": "skill",
            "choice_count": 0,
            "choice_from": ["nope"],
        },
    )
    assert set(errors) == {
        "name",
        "level",
        "grants_skills",
        "grants_saves",
        "choice_count",
        "choice_from",
    }


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_validate_feature_accepts_valid_fields(club, elf):
    fields = {
        "name": "Keen Senses",
        "level": 1,
        "grants_skills": ["perception"],
        "choice_kind": "skill",
        "choice_count": 1,
        "choice_from": ["insight", "perception"],
    }
    assert rules.validate_feature(club, elf, fields) == {}


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_validate_feature_duplicate_name_and_instance(club, fighter):
    feature = make_feature(club, "character_class", fighter, "Second Wind")
    fields = {"name": "SECOND WIND", "level": 1}
    assert "name" in rules.validate_feature(club, fighter, fields)
    assert rules.validate_feature(club, fighter, fields, instance=feature) == {}


@pytest.mark.django_db
@pytest.mark.story("U328")
def test_subclass_choice_only_on_class_feature(club, fighter, elf):
    fields = {"name": "Pick", "level": 3, "choice_kind": "subclass", "choice_count": 1}
    assert "choice_kind" in rules.validate_feature(club, elf, fields)
    assert rules.validate_feature(club, fighter, fields) == {}
    subclass = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    assert "choice_kind" in rules.validate_feature(club, subclass, fields)


@pytest.mark.django_db
@pytest.mark.story("U328")
def test_one_active_subclass_choice_per_class(club, fighter):
    feature = make_feature(
        club, "character_class", fighter, "Fighter Subclass", level=3,
        choice_kind="subclass", choice_count=1,
    )  # fmt: skip
    fields = {"name": "Other Pick", "level": 3, "choice_kind": "subclass", "choice_count": 1}
    assert "choice_kind" in rules.validate_feature(club, fighter, fields)
    assert rules.validate_feature(club, fighter, {**fields, "is_active": False}) == {}
    feature.is_active = False
    feature.save()
    assert rules.validate_feature(club, fighter, fields) == {}


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_validate_feature_rejects_other_club_source(club, other_club):
    foreign = Species.objects.create(club=other_club, name="Dwarf")
    errors = rules.validate_feature(club, foreign, {"name": "Stonecunning", "level": 1})
    assert "source" in errors


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_feature_clean_uses_validate_feature(club, elf):
    from django.core.exceptions import ValidationError

    feature = OptionFeature(club=club, species=elf, name="X", level=1, grants_skills=["bad"])
    with pytest.raises(ValidationError) as exc:
        feature.clean()
    assert "grants_skills" in exc.value.message_dict


@pytest.fixture
def pick_setup(club, character, fighter):
    feature = make_feature(
        club, "character_class", fighter, "Skills", choice_kind="skill", choice_count=1,
        choice_from=["athletics"],
    )  # fmt: skip
    return feature


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_delete_blockers_allows_unused_class_with_features(club, fighter, pick_setup):
    assert delete_blockers("classes", fighter) is None
    fighter.delete()
    assert not OptionFeature.objects.filter(pk=pick_setup.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_delete_blockers_refuses_pick_on_class_feature(character, fighter, pick_setup):
    CharacterChoice.objects.create(
        character=character, feature=pick_setup, slot=0, skill="athletics"
    )
    assert "1 recorded pick" in delete_blockers("classes", fighter)
    assert pick_usage(pick_setup) == (1, 0)


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_delete_blockers_refuses_pick_on_subclass(club, character, fighter):
    subclass = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    chooser = make_feature(
        club, "character_class", fighter, "Subclass", level=3, choice_kind="subclass",
        choice_count=1,
    )  # fmt: skip
    CharacterChoice.objects.create(character=character, feature=chooser, subclass=subclass)
    assert "recorded pick" in delete_blockers("classes", fighter)
    assert pick_usage(subclass) == (1, 0)


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_delete_blockers_refuses_history_only(club, character, fighter, pick_setup):
    CharacterChoiceChange.objects.create(
        character=character, feature=pick_setup, action="cleared", old_value="Athletics"
    )
    assert pick_usage(fighter) == (0, 1)
    assert "pick history" in delete_blockers("classes", fighter)


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_pick_usage_for_feat_option_and_other_sources(club, character, fighter):
    bg = Background.objects.create(club=club, name="Sage")
    feat = Feat.objects.create(club=club, name="Alert")
    feature = make_feature(
        club, "background", bg, "Origin Feat", choice_kind="feat", choice_count=1
    )
    option_feature = make_feature(
        club, "character_class", fighter, "Style", choice_kind="option", choice_count=1
    )
    option = FeatureOption.objects.create(feature=option_feature, name="Archery")
    CharacterChoice.objects.create(character=character, feature=feature, feat=feat)
    CharacterChoice.objects.create(character=character, feature=option_feature, option=option)
    assert pick_usage(feat) == (1, 0)
    assert pick_usage(option) == (1, 0)
    assert pick_usage(bg) == (1, 0)
    assert pick_usage(option_feature) == (1, 0)


@pytest.mark.story("U333")
def test_feature_field_errors_check_tools():
    base = {"name": "Tool Proficiency", "level": 1}
    assert rules.feature_field_errors({**base, "grants_tools": ["herbalism_kit"]}) == {}
    assert "grants_tools" in rules.feature_field_errors({**base, "grants_tools": ["nope"]})
    dup = rules.feature_field_errors({**base, "grants_tools": ["lute", "lute"]})
    assert "duplicates" in dup["grants_tools"]
    assert rules.tool_label("lute") == "Lute (Musical Instrument)"


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_feature_model_defaults_tools_and_cleans(club, elf):
    f = OptionFeature.objects.create(club=club, species=elf, name="X", level=1)
    assert f.grants_tools == []
    f.grants_tools = ["nope"]
    with pytest.raises(ValidationError):
        f.clean()
