"""Species movement in the play copy and on the printable table sheet."""

import re

import pytest
from django.urls import reverse

from character_options.models import Species
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U849")]


@pytest.fixture
def genasi(club, character):
    character.species_option = Species.objects.create(
        club=club,
        name="Water Genasi",
        speed=30,
        sizes=["small", "medium"],
        speeds={"climb": 0, "swim": "walk"},
    )
    character.size = "small"
    character.save()
    return character


@pytest.mark.parametrize("walk", [30, None])
def test_new_copy_stores_movement(genasi, walk):
    species = genasi.species_option
    species.speed = walk
    species.save()
    copy = factories.make_play_copy(genasi)
    ref = copy.snapshot["reference"]
    assert ref["size"] == "Small"
    assert ref["speeds"] == [{"label": "Swim", "feet": walk}, {"label": "Climb", "feet": 0}]


def test_table_sheet_prints_movement(login, club, player, genasi):
    url = reverse("play_tracker:table_sheet", args=[club.slug, genasi.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    body = response.content.decode()
    assert re.search(
        r"<span>Speed\s*(?:<span.*?</span></span>)?\s*</span> <strong>30 ft</strong>", body, re.S
    )
    assert "<span>Swim</span> <strong>30 ft</strong>" in body
    assert "<span>Climb</span> <strong>0 ft</strong>" in body
    assert "<span>Size</span> <strong>Small</strong>" in body


@pytest.mark.parametrize("old_copy", [False, True])
def test_play_copy_renders_movement_when_available(login, club, player, genasi, old_copy):
    copy = factories.make_play_copy(genasi)
    if old_copy:
        ref = copy.snapshot["reference"]
        ref.pop("size", None)
        ref.pop("speeds", None)
        copy.save()
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    body = response.content.decode()
    assert ("<dt>Size</dt><dd>Small</dd>" in body) is not old_copy
    assert ("<dt>Swim</dt><dd>30 ft</dd>" in body) is not old_copy
