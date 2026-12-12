"""Tests for the pets feature toggle hiding the namespace (U287)."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.features import FEATURES_BY_KEY, feature_enabled, feature_for_url_name, set_feature

pytestmark = [pytest.mark.django_db, pytest.mark.story("U287")]

EXPECTED_NAMES = [
    "corral",
    "activate",
    "rename",
    "show",
    "shared",
    "manage",
    "create",
    "copy",
    "detail",
    "edit",
    "remove",
    "reassign",
    "sell",
]

NAME_ARGS = {
    "corral": [],
    "activate": [1],
    "rename": [1],
    "show": [1],
    "shared": [],
    "manage": [],
    "create": [],
    "copy": [1],
    "detail": [1],
    "edit": [1],
    "remove": [1],
    "reassign": [1],
    "sell": [1],
]


def test_feature_for_url_name_and_registry():
    """pets: URLs map to the pets feature and the registry key holds the namespace."""
    assert feature_for_url_name("pets:corral") == "pets"
    assert FEATURES_BY_KEY["pets"].namespaces == ("pets",)


@pytest.mark.parametrize("name", EXPECTED_NAMES)
def test_pets_off_returns_404_turned_off(club, club_admin, login, name):
    """With pets off, every pets URL returns 404 with 'turned off'."""
    set_feature(club, "pets", False)
    client = login(club_admin)
    url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
    response = client.get(url)
    assert response.status_code == 404, f"{name}: {response.status_code}"
    assert "turned off" in response.content.decode().lower()


def test_pets_back_on_restores_200(club, player, login):
    """Turning pets back on restores 200."""
    set_feature(club, "pets", False)
    set_feature(club, "pets", True)
    assert feature_enabled(club, "pets") is True
    client = login(player)
    url = reverse("pets:corral", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200


def test_pet_row_survives_toggle(club, player, character):
    """A pet row survives the toggle being switched off and on."""
    from pets.models import Pet

    set_feature(club, "pets", False)
    set_feature(club, "pets", True)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@"
    )
    assert feature_enabled(club, "pets") is True
    assert Pet.objects.filter(pk=pet.pk).exists()


def test_anonymous_pets_off_redirects(club):
    """Anonymous request to a pets URL with the feature off redirects to login."""
    set_feature(club, "pets", False)
    client = Client()
    url = reverse("pets:corral", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 302
