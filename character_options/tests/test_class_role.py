"""Tests for the feature class role and the Core Traits marking helper."""

import pytest
from django.core.exceptions import ValidationError

from character_options import rules
from character_options.class_roles import mark_first_class_traits, mark_first_class_traits_in
from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
    Subclass,
)

# Provisional: Round 57 (Stories) has not merged yet. Swap for its id.
STORY = pytest.mark.story("R57-first-class-traits")

BASE = {"name": "Core Fighter Traits", "level": 1}


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def core(club, cls, name=None, **extra):
    extra.setdefault("is_srd", True)
    return OptionFeature.objects.create(
        club=club, character_class=cls, name=name or f"Core {cls.name} Traits", **extra
    )


@STORY
def test_roles_are_declared():
    assert rules.CLASS_ROLE_KEYS == {"any", "first", "added"}


@pytest.mark.django_db
@STORY
def test_role_allowed_on_a_class_feature(club, fighter):
    for role in ("first", "added", "any"):
        assert rules.validate_feature(club, fighter, {**BASE, "class_role": role}) == {}


@pytest.mark.django_db
@STORY
def test_missing_role_means_any(club, fighter):
    assert rules.validate_feature(club, fighter, BASE) == {}


@pytest.mark.django_db
@STORY
def test_role_refused_off_a_class(club):
    sources = [
        Species.objects.create(club=club, name="Elf"),
        Background.objects.create(club=club, name="Sage"),
        Subclass.objects.create(
            club=club,
            character_class=CharacterClass.objects.create(club=club, name="Rogue"),
            name="Thief",
        ),
    ]
    for source in sources:
        errors = rules.validate_feature(club, source, {**BASE, "class_role": "first"})
        assert "class_role" in errors, source
        assert rules.validate_feature(club, source, {**BASE, "class_role": "any"}) == {}


@STORY
def test_unknown_role_is_an_error():
    assert rules.feature_field_errors({**BASE, "class_role": "bogus"})["class_role"]


@pytest.mark.django_db
@STORY
def test_full_clean_refuses_role_on_species(club):
    elf = Species.objects.create(club=club, name="Elf")
    feature = OptionFeature(club=club, species=elf, name="Trance", level=1, class_role="added")
    with pytest.raises(ValidationError):
        feature.full_clean()


@pytest.mark.django_db
@STORY
def test_mark_marks_only_srd_core_traits(club, fighter):
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    hit = core(club, fighter)
    archived = core(club, wizard, is_active=False)
    skipped = [
        core(club, fighter, "Fighter Traits"),
        core(club, fighter, "Core Wizard Traits"),
        core(club, fighter, "Core Fighter Traits Extra"),
        core(club, CharacterClass.objects.create(club=club, name="Cleric"), is_srd=False),
    ]
    elf = Species.objects.create(club=club, name="Elf")
    species_row = OptionFeature.objects.create(
        club=club, species=elf, name="Core Elf Traits", is_srd=True
    )
    assert mark_first_class_traits() == 2
    for row in (hit, archived):
        row.refresh_from_db()
        assert row.class_role == "first"
    for row in skipped:
        row.refresh_from_db()
        assert row.class_role == "any"
    species_row.refresh_from_db()
    assert species_row.class_role == "any"


@pytest.mark.django_db
@STORY
def test_mark_ignores_case_and_keeps_other_roles(club, fighter):
    lower = core(club, fighter, "core fighter traits")
    other = CharacterClass.objects.create(club=club, name="Wizard")
    added = core(club, other, class_role="added")
    assert mark_first_class_traits_in(OptionFeature) == 1
    lower.refresh_from_db()
    added.refresh_from_db()
    assert lower.class_role == "first"
    assert added.class_role == "added"


@pytest.mark.django_db
@STORY
def test_mark_is_idempotent(club, fighter):
    core(club, fighter)
    assert mark_first_class_traits() == 1
    assert mark_first_class_traits() == 0


@pytest.mark.django_db
@STORY
def test_mark_can_limit_to_one_club(club, other_club, fighter):
    mine = core(club, fighter)
    theirs = core(other_club, CharacterClass.objects.create(club=other_club, name="Fighter"))
    assert mark_first_class_traits(club=club) == 1
    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert (mine.class_role, theirs.class_role) == ("first", "any")
