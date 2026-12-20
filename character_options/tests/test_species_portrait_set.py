"""Tests for linking species to a portrait set."""

import io
import zipfile

import pytest
from django.core import serializers
from django.urls import reverse

from character_options.models import Background, CharacterClass, Species
from core.club_export import build_export

pytestmark = pytest.mark.story("U816")


@pytest.mark.django_db
@pytest.mark.parametrize("headers", [{}, {"HX-Request": "true"}])
def test_admin_can_set_and_clear_species_portrait_set(club, club_admin, login, headers):
    client = login(club_admin)
    create = reverse("character_options:create", args=[club.slug, "species"])
    response = client.get(create, headers=headers)
    assert response.status_code == 200
    assert b'name="portrait_set"' in response.content
    assert b"Same name as the species" in response.content

    data = {"name": "Wood Elf", "portrait_set": "elf"}
    success = 204 if headers else 302
    assert client.post(create, data, headers=headers).status_code == success
    species = Species.objects.get(club=club, name="Wood Elf")
    assert species.portrait_set_key == "elf"

    edit = reverse("character_options:edit", args=[club.slug, "species", species.pk])
    assert b'<option value="elf" selected>Elf</option>' in client.get(edit, headers=headers).content

    assert client.post(edit, {**data, "portrait_set": "unknown"}, headers=headers).status_code == (
        400 if headers else 200
    )
    species.refresh_from_db()
    assert species.portrait_set == "elf"

    for portrait_set in ("dwarf", ""):
        assert (
            client.post(edit, {**data, "portrait_set": portrait_set}, headers=headers).status_code
            == success
        )
        species.refresh_from_db()
        assert species.portrait_set == portrait_set
        assert species.portrait_set_key == (portrait_set or None)


@pytest.mark.django_db
@pytest.mark.parametrize("kind,model", [("classes", CharacterClass), ("backgrounds", Background)])
def test_other_option_forms_omit_portrait_set(club, club_admin, login, kind, model):
    client = login(club_admin)
    option = model.objects.create(club=club, name="Custom option")
    for route, args in [("create", []), ("edit", [option.pk])]:
        url = reverse(f"character_options:{route}", args=[club.slug, kind, *args])
        for headers in ({}, {"HX-Request": "true"}):
            response = client.get(url, headers=headers)
            assert response.status_code == 200
            assert b'name="portrait_set"' not in response.content


@pytest.mark.parametrize(
    "name,link,expected",
    [
        ("Wood Elf", "elf", "elf"),
        ("Dwarf", "elf", "elf"),
        ("Dwarf", "", "dwarf"),
        ("Aasimar", "", "aasimar"),
        ("Owlin", "", None),
    ],
)
def test_portrait_set_key_prefers_link_then_name(name, link, expected):
    assert Species(name=name, portrait_set=link).portrait_set_key == expected


@pytest.mark.django_db
def test_exported_species_preserves_portrait_set(club, other_club):
    Species.objects.create(club=club, name="Wood Elf", portrait_set="elf")

    with zipfile.ZipFile(io.BytesIO(build_export(club))) as archive:
        (exported,) = serializers.deserialize(
            "json", archive.read("data/character_options.species.json").decode()
        )
    exported.object.pk = None
    exported.object.club = other_club
    exported.save()

    restored = Species.objects.get(club=other_club, name="Wood Elf")
    assert restored.portrait_set == "elf"
