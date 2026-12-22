"""Tests for the character build core."""

import pytest
from django.urls import reverse

from character_build import build, panel_skills
from character_build.models import CharacterChoice, ProficiencyMark
from character_build.templatetags import character_build_tags
from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)


@pytest.fixture
def fighter(club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "acrobatics", "history", "perception"],
    )
    OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Saves",
        level=1,
        grants_saves=["strength", "constitution"],
    )
    return cls


@pytest.fixture
def champion(club, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    OptionFeature.objects.create(club=club, subclass=sub, name="Crit", level=3)
    OptionFeature.objects.create(club=club, subclass=sub, name="Survivor", level=7)
    return sub


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter
    character.level = 5
    character.armor_class = 15
    character.strength = 16
    character.dexterity = 10
    character.intelligence = 10
    character.save()
    return character


def names(rows):
    return [r.name for r in rows]


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_levels_and_bonus(hero, character):
    assert build.proficiency_bonus(5) == 3
    assert build.total_level(hero) == 5
    assert [cl.level for cl in build.class_levels(hero)] == [5]
    hero.level = None
    assert build.total_level(hero) == 1
    assert build.proficiency_bonus(build.total_level(hero)) == 2


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_custom_class_has_no_class_features(character, fighter):
    assert build.class_levels(character) == []
    assert build.active_features(character) == []


@pytest.mark.django_db
@pytest.mark.story("U329")
def test_subclass_features_after_pick_and_by_level(club, hero, champion):
    assert "Crit" not in names(build.active_features(hero))
    feature = OptionFeature.objects.get(name="Archetype")
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, subclass=champion)
    rows = build.active_features(hero)
    assert "Crit" in names(rows)
    assert "Survivor" not in names(rows)
    assert build.chosen_subclass(hero, hero.class_option) == champion
    assert [r.source_kind for r in rows][:2] == ["class", "class"]


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_species_features_by_total_level(club, hero):
    species = Species.objects.create(club=club, name="Elf")
    bg = Background.objects.create(club=club, name="Sage")
    OptionFeature.objects.create(club=club, species=species, name="Trance", level=1)
    OptionFeature.objects.create(club=club, species=species, name="Late", level=6)
    OptionFeature.objects.create(club=club, background=bg, name="Researcher", level=1)
    hero.species_option = species
    hero.background_option = bg
    hero.save()
    assert {"Trance", "Researcher"} <= set(names(build.active_features(hero)))
    assert "Late" not in names(build.active_features(hero))
    hero.level = 6
    assert "Late" in names(build.active_features(hero))


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_pending_and_inactive_picks(club, hero, champion):
    skills = OptionFeature.objects.get(name="Skills")
    pending = build.pending_choices(hero)
    assert len(pending) == 4 - 1  # two skill slots and the subclass slot
    CharacterChoice.objects.create(character=hero, feature=skills, slot=0, skill="history")
    assert len(build.pending_choices(hero)) == 2
    skills.is_active = False
    skills.save()
    assert all(s.feature.name != "Skills" for s in build.choice_slots(hero))
    assert CharacterChoice.objects.filter(feature=skills).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_option_feature_without_options_is_not_pending(club, hero, fighter):
    feat = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Style", choice_kind="option", choice_count=1
    )
    assert all(s.feature != feat for s in build.pending_choices(hero))
    FeatureOption.objects.create(feature=feat, name="Archery")
    assert any(s.feature == feat for s in build.pending_choices(hero))


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_skill_rows_with_grants_picks_expertise_and_marks(club, hero, fighter):
    OptionFeature.objects.filter(name="Saves").update(grants_skills=["athletics"])
    rows = {r.key: r for r in build.skill_rows(hero)}
    assert len(rows) == 18
    assert rows["athletics"].modifier == 6 and rows["athletics"].sources == ("Saves",)
    assert rows["acrobatics"].modifier == 0 and not rows["acrobatics"].proficient
    skills = OptionFeature.objects.get(name="Skills")
    CharacterChoice.objects.create(character=hero, feature=skills, slot=0, skill="history")
    ProficiencyMark.objects.create(character=hero, kind="skill", key="athletics", level="expertise")
    rows = {r.key: r for r in build.skill_rows(hero)}
    assert rows["history"].proficient and rows["history"].modifier == 3
    assert rows["athletics"].expertise and rows["athletics"].modifier == 9
    assert "Marked by hand" in rows["athletics"].sources


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_save_rows_and_blank_score(hero, fighter):
    rows = {r.key: r for r in build.save_rows(hero)}
    assert len(rows) == 6
    assert rows["strength"].proficient and rows["strength"].modifier == 6
    assert rows["strength"].modifier_text == "+6"
    blank = {r.key: r for r in build.skill_rows(hero)}["acrobatics"]
    hero.dexterity = None
    blank = {r.key: r for r in build.skill_rows(hero)}["acrobatics"]
    assert blank.modifier is None and blank.modifier_text == "—"


@pytest.mark.django_db
def test_query_budget(hero, champion, django_assert_max_num_queries):
    with django_assert_max_num_queries(10):
        state = build.load_build(hero)
        build.active_features(hero, build=state)
        build.pending_choices(hero, build=state)
        build.save_rows(hero, build=state)
        build.skill_rows(hero, build=state)


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_sheet_hooks_render_nothing_then_the_stub(hero, club, login, player, monkeypatch):
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    assert login(player).get(url).status_code == 200
    monkeypatch.setattr(panel_skills, "context", lambda request, character: {})
    monkeypatch.setattr(
        character_build_tags, "render_to_string", lambda name, ctx, request=None: "HOOK-" + name
    )
    response = login(player).get(url)
    assert response.status_code == 200
    assert "HOOK-character_build/_panel_skills.html" in response.content.decode()
