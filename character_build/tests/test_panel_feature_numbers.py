"""Tests for the uses and level lines in the features panel."""

import pytest
from django.urls import reverse

from character_build import panel_features
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Species, Subclass
from player_characters.models import CharacterAddedClass

TABLE = {
    "columns": ["Energy dice"],
    "rows": [{"level": 1, "values": ["d6"]}, {"level": 5, "values": ["6d8"]}],
}


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter
    character.level = 5
    character.save()
    return character


def feat(club, **kwargs):
    kwargs.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, **kwargs)


def first(hero):
    ctx = panel_features.context(None, hero)
    return ctx["groups"][0].features[0]


def set_level(hero, level):
    hero.level = level
    hero.save()


@pytest.mark.django_db
@pytest.mark.story("U449")
@pytest.mark.parametrize("level", [1, 5])
def test_fixed_uses(club, hero, fighter, level):
    feat(club, character_class=fighter, name="F", uses_kind="fixed", uses_count=3, recharge="long")
    set_level(hero, level)
    assert first(hero).uses_text == "3 uses, long rest"


@pytest.mark.django_db
@pytest.mark.story("U449")
def test_proficiency_uses(club, hero, fighter):
    feat(club, character_class=fighter, name="F", uses_kind="proficiency")
    set_level(hero, 4)
    assert first(hero).uses_text == "2 uses"
    set_level(hero, 5)
    assert first(hero).uses_text == "3 uses"


@pytest.mark.django_db
@pytest.mark.story("U449")
def test_ability_uses(club, hero, fighter):
    feat(club, character_class=fighter, name="F", uses_kind="ability", uses_ability="wisdom")
    hero.wisdom = 14
    hero.save()
    assert first(hero).uses_text == "2 uses"
    hero.wisdom = 8
    hero.save()
    assert first(hero).uses_text == "1 use"


@pytest.mark.django_db
@pytest.mark.story("U449")
def test_blank_ability_score(club, hero, fighter):
    feat(club, character_class=fighter, name="F", uses_kind="ability", uses_ability="wisdom")
    hero.wisdom = None
    hero.save()
    assert first(hero).uses_text == "Uses: Wisdom modifier (at least 1)"


@pytest.mark.django_db
@pytest.mark.story("U449")
def test_recharge_only(club, hero, fighter):
    feat(club, character_class=fighter, name="F", recharge="long")
    assert first(hero).uses_text == "Long rest"


@pytest.mark.django_db
@pytest.mark.story("U450")
def test_multiclass_uses_own_class_level(club, character, fighter):
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    table = {
        "columns": ["Dice"],
        "rows": [{"level": 1, "values": ["one"]}, {"level": 2, "values": ["two"]}],
    }
    feat(club, character_class=wizard, name="Arcane", level=1, level_table=table)
    character.class_option = fighter
    character.level = 5
    character.save()
    CharacterAddedClass.objects.create(
        character=character, character_class=wizard, levels=2, position=1
    )
    ctx = panel_features.context(None, character)
    wiz = next(f for g in ctx["groups"] for f in g.features if f.name == "Arcane")
    assert wiz.level_text == "Dice: two"


@pytest.mark.django_db
@pytest.mark.story("U450")
def test_subclass_and_species_levels(club, hero, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    species = Species.objects.create(club=club, name="Elf")
    arch = feat(club, character_class=fighter, name="Archetype", level=3)
    arch.choice_kind = "subclass"
    arch.choice_count = 1
    arch.save()
    feat(club, subclass=sub, name="Crit", level=1, level_table=TABLE)
    CharacterChoice.objects.create(character=hero, feature=arch, slot=0, subclass=sub)
    feat(club, species=species, name="Trance", level=1, level_table=TABLE)
    hero.species_option = species
    hero.save()
    ctx = panel_features.context(None, hero)
    found = {f.name: f.level_text for g in ctx["groups"] for f in g.features}
    assert found["Crit"] == "Energy dice: 6d8"
    assert found["Trance"] == "Energy dice: 6d8"


@pytest.mark.django_db
@pytest.mark.story("U449")
def test_blank_feature_unchanged(club, hero, fighter, login, player):
    feat(club, character_class=fighter, name="Plain", description="Text")
    view = first(hero)
    assert view.uses_text == "" and view.level_text == ""
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    html = login(player).get(url).content.decode()
    assert "wm-build-numbers" not in html
    assert "Plain" in html


@pytest.mark.django_db
@pytest.mark.story("U450")
def test_lines_render_outside_details(club, hero, fighter, login, player):
    feat(
        club,
        character_class=fighter,
        name="Surge",
        description="Text",
        uses_kind="fixed",
        uses_count=3,
        recharge="long",
        level_table=TABLE,
    )
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    html = login(player).get(url).content.decode()
    assert html.count("3 uses, long rest") == 1
    assert html.count("Energy dice: 6d8") == 1
    item = html[html.index("Surge") :]
    assert item.index("3 uses, long rest") < item.index("<details")
    assert "no-print wm-build-numbers" not in html
