"""Tests for the Speed row in the Numbers section of the sheet."""

import pytest
from django.urls import reverse

from character_options.models import Species

STORY = "U832"


def page(client, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return client.get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_sheet_shows_species_speed(club, character, player, login):
    character.species_option = Species.objects.create(club=club, name="Dwarf", speed=30)
    character.save()
    body = page(login(player), club, character)
    assert "Speed:" in body and "30 ft" in body
    assert "Species: Dwarf" in body


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_blank_speed_is_explained(club, character, player, login):
    character.species_option = Species.objects.create(club=club, name="Dwarf")
    character.save()
    body = page(login(player), club, character)
    assert "The club has not set a speed for this species." in body


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_no_species_is_explained(club, character, player, login):
    assert "Choose a species to see a speed." in page(login(player), club, character)


def speed_feat(club, value=10):
    from character_build.tests import effect_factories

    return effect_factories._feat(
        club, "Speedy", [{"target": "speed", "amount": "fixed", "value": value}]
    )


@pytest.fixture
def speedy(club, character):
    from character_build.models import CharacterChoice
    from character_options.models import CharacterClass, OptionFeature

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.species_option = Species.objects.create(
        club=club, name="Dwarf", speed=30, speeds={"swim": "walk"}
    )
    character.save()
    CharacterChoice.objects.create(character=character, feature=slot, slot=0, feat=speed_feat(club))
    return character


@pytest.mark.django_db
@pytest.mark.story("U1374")
def test_feat_raises_speed_and_is_named(club, speedy, player, login):
    body = page(login(player), club, speedy)
    assert "40 ft" in body
    assert body.count("40 ft") >= 2
    assert "Speedy" in body
    assert "Features that change speed are not counted." not in body


@pytest.mark.django_db
@pytest.mark.story("U1374")
def test_speed_adjust_modal_opens(club, speedy, player, login):
    url = reverse("character_build:number_adjust", args=[club.slug, speedy.pk, "speed"])
    assert login(player).get(url, HTTP_HX_REQUEST="true").status_code == 200
