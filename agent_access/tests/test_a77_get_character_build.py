"""A77: get_character returns a build block."""

import pytest

from character_build.models import CharacterChoice
from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
    Subclass,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A77")]


@pytest.fixture
def secret(gm_connection):
    return gm_connection[1]


@pytest.fixture
def fighter(club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    skills = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "acrobatics", "history"],
    )
    arche = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    OptionFeature.objects.create(
        club=club, character_class=cls, name="Saves", grants_saves=["strength"]
    )
    champ = Subclass.objects.create(club=club, character_class=cls, name="Champion")
    OptionFeature.objects.create(club=club, subclass=champ, name="Crit", level=3)
    return {"cls": cls, "skills": skills, "arche": arche, "champ": champ}


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter["cls"]
    character.level = 5
    character.strength = 16
    character.save()
    return character


def _build(call, secret, character):
    err, res = call(secret, "get_character", character_id=character.pk)
    assert not err
    return res["structuredContent"]


def test_level_5_fighter(call, secret, hero, fighter):
    CharacterChoice.objects.create(
        character=hero, feature=fighter["skills"], slot=0, skill="athletics"
    )
    data = _build(call, secret, hero)
    b = data["build"]
    assert b["total_level"] == 5
    assert b["level_is_blank"] is False
    assert b["proficiency_bonus"] == 3
    assert b["class_levels"] == [
        {
            "class_id": fighter["cls"].pk,
            "class_name": "Fighter",
            "level": 5,
            "subclass_id": None,
            "subclass_name": "",
        }
    ]
    athletics = next(s for s in b["skills"] if s["key"] == "athletics")
    assert athletics["modifier"] == 6
    assert athletics["proficient"] is True
    assert athletics["sources"] == ["Skills"]
    strength = next(s for s in b["saves"] if s["key"] == "strength")
    assert strength["proficient"] is True
    assert strength["modifier"] == 6
    skills_feature = next(f for f in b["features"] if f["name"] == "Skills")
    assert skills_feature["picks"] == [
        {"slot": 0, "value": "athletics", "value_text": "Athletics", "note": "", "parts": {}}
    ]
    pending = {(p["feature_id"], p["slot"]): p for p in b["pending_choices"]}
    assert (fighter["arche"].pk, 0) in pending
    assert pending[(fighter["arche"].pk, 0)]["allowed_count"] == 1
    assert pending[(fighter["skills"].pk, 1)]["allowed_count"] == 2
    assert "Crit" not in [f["name"] for f in b["features"]]


def test_subclass_pick_shows_features(call, secret, hero, fighter):
    CharacterChoice.objects.create(
        character=hero, feature=fighter["arche"], slot=0, subclass=fighter["champ"]
    )
    b = _build(call, secret, hero)["build"]
    assert b["class_levels"][0]["subclass_name"] == "Champion"
    assert b["class_levels"][0]["subclass_id"] == fighter["champ"].pk
    crit = next(f for f in b["features"] if f["name"] == "Crit")
    assert crit["source_type"] == "subclass"
    assert crit["feature_id"] is not None
    assert crit["feat_id"] is None
    assert fighter["arche"].pk not in [p["feature_id"] for p in b["pending_choices"]]


def test_blank_level(call, secret, character):
    b = _build(call, secret, character)["build"]
    assert b["level_is_blank"] is True
    assert b["total_level"] == 1
    assert b["proficiency_bonus"] == 2


def test_custom_class_keeps_species_and_background(call, secret, club, character, fighter):
    species = Species.objects.create(club=club, name="Elf")
    bg = Background.objects.create(club=club, name="Sage")
    OptionFeature.objects.create(club=club, species=species, name="Darkvision")
    OptionFeature.objects.create(club=club, background=bg, name="Researcher")
    character.species_option = species
    character.background_option = bg
    character.char_class = "Homebrew"
    character.save()
    b = _build(call, secret, character)["build"]
    assert b["class_levels"] == []
    assert sorted(f["name"] for f in b["features"]) == ["Darkvision", "Researcher"]
    assert {f["source_type"] for f in b["features"]} == {"species", "background"}


def test_blank_score_gives_null_modifier(call, secret, character):
    character.wisdom = None
    character.save()
    b = _build(call, secret, character)["build"]
    perception = next(s for s in b["skills"] if s["key"] == "perception")
    assert perception["modifier"] is None


def test_existing_keys_unchanged(call, secret, character):
    data = _build(call, secret, character)
    old = {
        "id", "name", "owner_display_name", "status", "died_on", "level", "char_class",
        "species", "background", "coins", "coins_formatted", "items", "history",
        "history_total", "has_more", "offset", "limit",
    }  # fmt: skip
    assert set(data) == old | {
        "build",
        "classes",
        "class_summary",
        "physical_description",
        "height_in",
        "weight_lb",
        "personality_traits",
        "ideals",
        "bonds",
        "flaws",
    }
