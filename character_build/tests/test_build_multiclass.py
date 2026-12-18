"""Tests for features, picks and subclasses per class level (multiclassing)."""

import pytest
from django.urls import reverse

from character_build import build, panel_features
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters.models import CharacterAddedClass


def _feature(club, **kw):
    return OptionFeature.objects.create(club=club, **kw)


def _class(club, name, saves):
    cls = CharacterClass.objects.create(club=club, name=name)
    _feature(
        club,
        character_class=cls,
        name=f"Core {name} Traits",
        level=1,
        class_role="first",
        grants_saves=saves,
    )
    _feature(
        club, character_class=cls, name=f"Multiclass {name} Traits", level=1, class_role="added"
    )
    _feature(club, character_class=cls, name=f"{name} Two", level=2)
    _feature(club, character_class=cls, name=f"{name} Three", level=3)
    _feature(
        club,
        character_class=cls,
        name=f"{name} Path",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    _feature(
        club,
        character_class=cls,
        name=f"{name} Skills",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["history", "arcana"],
        class_role="any",
    )
    sub = Subclass.objects.create(club=club, character_class=cls, name=f"{name} Sub")
    _feature(club, subclass=sub, name=f"{name} Sub One", level=3)
    _feature(club, subclass=sub, name=f"{name} Sub Four", level=4)
    return cls, sub


@pytest.fixture
def fighter(club):
    return _class(club, "Fighter", ["strength", "constitution"])


@pytest.fixture
def wizard(club):
    return _class(club, "Wizard", ["intelligence", "wisdom"])


@pytest.fixture
def hero(character, fighter, wizard):
    """Fighter 3 / Wizard 2."""
    character.class_option = fighter[0]
    character.char_class = "Fighter"
    character.level = 5
    character.save()
    CharacterAddedClass.objects.create(
        character=character, character_class=wizard[0], levels=2, position=1
    )
    return character


def names(state):
    return {f.name for f in state.features}


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_class_levels(hero, fighter, wizard):
    levels = build.class_levels(hero)
    assert [(cl.character_class.name, cl.level, cl.is_first) for cl in levels] == [
        ("Fighter", 3, True),
        ("Wizard", 2, False),
    ]


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_custom_first_class_keeps_added_row(character, wizard):
    character.char_class = "Homebrew"
    character.level = 3
    character.save()
    CharacterAddedClass.objects.create(
        character=character, character_class=wizard[0], levels=1, position=1
    )
    assert [cl.character_class.name for cl in build.class_levels(character)] == ["Wizard"]


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_features_follow_each_class_level(hero):
    found = names(build.load_build(hero))
    assert {"Fighter Two", "Fighter Three", "Wizard Two"} <= found
    assert "Wizard Three" not in found


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_subclass_per_class(hero, fighter, wizard):
    hero.level = 6
    hero.save()
    CharacterAddedClass.objects.filter(character=hero).update(levels=3)
    state = build.load_build(hero)
    for cls, sub in (fighter, wizard):
        feature = OptionFeature.objects.get(character_class=cls, choice_kind="subclass")
        CharacterChoice.objects.create(character=hero, feature=feature, slot=0, subclass=sub)
    state = build.load_build(hero)
    found = names(state)
    assert {"Fighter Sub One", "Wizard Sub One"} <= found
    assert not {"Fighter Sub Four", "Wizard Sub Four"} & found


@pytest.mark.django_db
@pytest.mark.story("U354")
def test_class_roles(hero):
    found = names(build.load_build(hero))
    assert "Core Fighter Traits" in found
    assert "Multiclass Fighter Traits" not in found
    assert "Multiclass Wizard Traits" in found
    assert "Core Wizard Traits" not in found


@pytest.mark.django_db
@pytest.mark.story("U354")
def test_saves_from_first_class_only(hero):
    proficient = {r.key for r in build.save_rows(hero) if r.proficient}
    assert proficient == {"strength", "constitution"}


@pytest.mark.django_db
@pytest.mark.story("U354")
def test_bonus_uses_total_level(hero):
    assert build.load_build(hero).total == 5
    assert build.proficiency_bonus(build.load_build(hero).total) == 3


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_removed_class_picks_stay_hidden(hero, wizard):
    feature = OptionFeature.objects.get(character_class=wizard[0], name="Wizard Skills")
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, skill="arcana")
    assert any(s.pick for s in build.choice_slots(hero) if s.feature == feature)
    CharacterAddedClass.objects.filter(character=hero).delete()
    hero.level = 3
    hero.save()
    hero = type(hero).objects.get(pk=hero.pk)
    assert all(s.feature != feature for s in build.choice_slots(hero))
    assert "arcana" not in build.proficiencies(hero).skills
    assert CharacterChoice.objects.filter(feature=feature).exists()


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_query_budget(hero, django_assert_max_num_queries):
    with django_assert_max_num_queries(10):
        build.load_build(hero)


def _choices_url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_choices_page_groups_by_class_level(club, hero, player, login):
    html = login(player).get(_choices_url(club, hero)).content.decode()
    assert "Fighter level 1" in html and "Wizard level 1" in html
    assert "Wizard level 3" not in html


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_choices_page_single_class_unchanged(club, character, fighter, player, login):
    character.class_option = fighter[0]
    character.level = 2
    character.save()
    html = login(player).get(_choices_url(club, character)).content.decode()
    assert "Level 1" in html
    assert "Fighter level" not in html


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_panel_says_class_level(hero):
    ctx = panel_features.context(None, hero)
    labels = {f.name: f.level_label for g in ctx["groups"] for f in g.features}
    assert labels["Wizard Two"] == "Wizard level 2"
    assert labels["Fighter Two"] == "Fighter level 2"


@pytest.mark.django_db
@pytest.mark.story("U353")
def test_panel_single_class_says_level(character, fighter):
    character.class_option = fighter[0]
    character.level = 2
    character.save()
    ctx = panel_features.context(None, character)
    labels = {f.name: f.level_label for g in ctx["groups"] for f in g.features}
    assert labels["Fighter Two"] == "Level 2"
