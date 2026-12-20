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
