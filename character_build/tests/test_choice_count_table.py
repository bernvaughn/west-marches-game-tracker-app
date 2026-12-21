"""A feature's pick count that follows the first column of its level table."""

import pytest
from django.core.exceptions import ValidationError

from character_build import build, choices
from character_options import rules
from character_options.models import CharacterClass, OptionFeature, Species, Subclass

STORY = "U852"
TABLE = {
    "columns": ["Masteries"],
    "rows": [
        {"level": 1, "values": ["3"]},
        {"level": 4, "values": ["4"]},
        {"level": 10, "values": ["5"]},
        {"level": 16, "values": ["6"]},
    ],
}


def _fields(**over):
    fields = {
        "choice_kind": "skill",
        "choice_count": 0,
        "choice_count_kind": "table",
        "choice_from": [],
        "level_table": TABLE,
    }
    fields.update(over)
    return fields


def _errors(**over):
    errors = {}
    rules._choice_errors(_fields(**over), errors)
    return errors


@pytest.mark.story(STORY)
def test_valid_table_count():
    assert _errors() == {}


@pytest.mark.story(STORY)
def test_unknown_count_kind():
    assert "choice_count_kind" in _errors(choice_count_kind="bogus")


@pytest.mark.story(STORY)
def test_table_needs_choice_kind():
    assert "choice_count_kind" in _errors(choice_kind="")


@pytest.mark.story(STORY)
def test_table_count_must_be_zero():
    assert "choice_count" in _errors(choice_count=2)


@pytest.mark.story(STORY)
def test_table_refuses_subclass():
    assert "choice_count_kind" in _errors(choice_kind="subclass")


@pytest.mark.story(STORY)
@pytest.mark.parametrize(
    "table",
    [
        None,
        {"columns": ["M"], "rows": []},
        {"columns": ["M"], "rows": [{"level": 1, "values": ["x"]}]},
        {"columns": ["M"], "rows": [{"level": 1, "values": ["11"]}]},
        {"columns": ["M"], "rows": [{"level": 1, "values": ["unlimited"]}]},
        {"columns": ["M"], "rows": [{"level": 1, "values": []}]},
    ],
)
def test_bad_table(table):
    assert "level_table" in _errors(level_table=table)


@pytest.mark.story(STORY)
def test_fixed_still_needs_count():
    assert "choice_count" in _errors(choice_count_kind="fixed")
    assert _errors(choice_count_kind="", choice_count=2) == {}


@pytest.mark.story(STORY)
def test_timed_choice_with_table_refused(club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature(
        club=club,
        character_class=cls,
        name="Mastery",
        level=1,
        choice_kind="skill",
        choice_count_kind="table",
        choice_timing="rest",
        state_name="Mastery",
        level_table=TABLE,
    )
    with pytest.raises(ValidationError):
        feature.full_clean()


@pytest.fixture
def fighter(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Mastery",
        level=1,
        choice_kind="skill",
        choice_count=0,
        choice_count_kind="table",
        level_table=TABLE,
    )
    character.class_option = cls
    character.level = 4
    character.save()
    return cls, feature


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_level_four_gives_four_slots(character, fighter):
    _cls, feature = fighter
    state = build.load_build(character)
    slots = [s for s in state.slots if s.feature.pk == feature.pk]
    assert len(slots) == 4
    assert {s.count for s in slots} == {4}
    choices.validate_pick(character, feature, 3, "athletics", build=state)
    with pytest.raises(ValidationError, match="That slot does not exist."):
        choices.validate_pick(character, feature, 4, "athletics", build=state)


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_level_ten_gives_five_slots(character, fighter):
    character.level = 10
    character.save()
    _cls, feature = fighter
    state = build.load_build(character)
    assert len([s for s in state.slots if s.feature.pk == feature.pk]) == 5


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_subclass_feature_reads_class_level(club, character, fighter):
    cls, _feature = fighter
    sub = Subclass.objects.create(club=club, character_class=cls, name="Champion")
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=1,
        choice_kind="subclass",
        choice_count=1,
    )
    sub_feature = OptionFeature.objects.create(
        club=club,
        subclass=sub,
        name="Sub mastery",
        level=1,
        choice_kind="skill",
        choice_count_kind="table",
        level_table=TABLE,
    )
    from character_build.models import CharacterChoice

    CharacterChoice.objects.create(character=character, feature=arch, slot=0, subclass=sub)
    state = build.load_build(character)
    assert len([s for s in state.slots if s.feature.pk == sub_feature.pk]) == 4


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_below_first_row_gives_no_slots(club):
    feature = OptionFeature(
        choice_count_kind="table", level_table={"rows": [{"level": 3, "values": ["2"]}]}
    )
    assert build.choice_count_at(feature, 2) == 0
    assert build.choice_count_at(feature, 3) == 2


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_species_feature_uses_total_level(club, character):
    species = Species.objects.create(club=club, name="Elf")
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Mastery",
        level=1,
        choice_kind="skill",
        choice_count_kind="table",
        level_table=TABLE,
    )
    character.species_option = species
    character.level = 10
    character.save()
    state = build.load_build(character)
    assert len([s for s in state.slots if s.feature.pk == feature.pk]) == 5
