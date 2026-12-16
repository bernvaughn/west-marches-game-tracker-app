"""Test bulk activate and deactivate actions on character option admins."""

import pytest
from django.urls import reverse

from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)

NAMES = [
    "species",
    "characterclass",
    "background",
    "subclass",
    "feat",
    "optionfeature",
    "featureoption",
]


@pytest.fixture
def rows(club):
    """One row of each model."""
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(club=club, character_class=fighter, name="Style")
    return {
        "species": Species.objects.create(club=club, name="Elf"),
        "characterclass": fighter,
        "background": Background.objects.create(club=club, name="Sage"),
        "subclass": Subclass.objects.create(club=club, character_class=fighter, name="Champion"),
        "feat": Feat.objects.create(club=club, name="Alert"),
        "optionfeature": feature,
        "featureoption": FeatureOption.objects.create(feature=feature, name="Archery"),
    }


@pytest.mark.django_db
@pytest.mark.story("U331")
@pytest.mark.parametrize("name", NAMES)
def test_pages_load_with_actions(site_admin, login, rows, name):
    """Changelist offers both actions and the change form loads."""
    client = login(site_admin)
    response = client.get(reverse(f"admin:character_options_{name}_changelist"))
    assert response.status_code == 200
    assert b"activate_selected" in response.content
    assert b"deactivate_selected" in response.content
    url = reverse(f"admin:character_options_{name}_change", args=[rows[name].pk])
    assert client.get(url).status_code == 200


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_optionfeature_list_shows_is_active(site_admin, login, rows):
    """The OptionFeature changelist has an is_active column."""
    client = login(site_admin)
    response = client.get(reverse("admin:character_options_optionfeature_changelist"))
    assert b"column-is_active" in response.content


def _post(client, name, action, pks):
    url = reverse(f"admin:character_options_{name}_changelist")
    return client.post(url, {"action": action, "_selected_action": pks}, follow=True)


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_species_actions(site_admin, login, club):
    """Species can be deactivated and activated in bulk."""
    a, b, c = (Species.objects.create(club=club, name=n) for n in "ABC")
    client = login(site_admin)
    response = _post(client, "species", "deactivate_selected", [a.pk, b.pk])
    assert "Deactivated 2." in response.content.decode()
    for obj in (a, b, c):
        obj.refresh_from_db()
    assert (a.is_active, b.is_active, c.is_active) == (False, False, True)
    response = _post(client, "species", "activate_selected", [a.pk, b.pk])
    assert "Activated 2." in response.content.decode()
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.is_active and b.is_active


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_featureoption_actions(site_admin, login, rows):
    """Feature options can be deactivated and activated in bulk."""
    feature = rows["optionfeature"]
    a, b = (FeatureOption.objects.create(feature=feature, name=n) for n in "AB")
    keep = rows["featureoption"]
    client = login(site_admin)
    response = _post(client, "featureoption", "deactivate_selected", [a.pk, b.pk])
    assert "Deactivated 2." in response.content.decode()
    for obj in (a, b, keep):
        obj.refresh_from_db()
    assert (a.is_active, b.is_active, keep.is_active) == (False, False, True)
    response = _post(client, "featureoption", "activate_selected", [a.pk, b.pk])
    assert "Activated 2." in response.content.decode()
    a.refresh_from_db()
    assert a.is_active
