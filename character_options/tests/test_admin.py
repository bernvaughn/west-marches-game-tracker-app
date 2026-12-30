"""Test character_options admin changelists and change forms."""

import pytest
from django.urls import reverse

from character_options.models import Background, CharacterClass, Species


@pytest.mark.django_db
def test_species_admin_changelist_and_change(site_admin, login, club):
    """Species changelist and change form load."""
    species = Species.objects.create(club=club, name="Elf", is_active=True, sort_order=1)
    client = login(site_admin)

    # Changelist
    url = reverse("admin:character_options_species_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Elf" in response.content

    # Change form
    url = reverse("admin:character_options_species_change", args=[species.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_characterclass_admin_changelist_and_change(site_admin, login, club):
    """CharacterClass changelist and change form load."""
    char_class = CharacterClass.objects.create(
        club=club, name="Fighter", is_active=True, sort_order=1
    )
    client = login(site_admin)

    # Changelist
    url = reverse("admin:character_options_characterclass_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Fighter" in response.content

    # Change form
    url = reverse("admin:character_options_characterclass_change", args=[char_class.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_background_admin_changelist_and_change(site_admin, login, club):
    """Background changelist and change form load."""
    background = Background.objects.create(club=club, name="Soldier", is_active=True, sort_order=1)
    client = login(site_admin)

    # Changelist
    url = reverse("admin:character_options_background_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Soldier" in response.content

    # Change form
    url = reverse("admin:character_options_background_change", args=[background.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_species_admin_list_display(site_admin, login, club):
    """Species admin shows correct fields in changelist."""
    Species.objects.create(club=club, name="Dwarf", is_active=False, sort_order=5)
    client = login(site_admin)

    url = reverse("admin:character_options_species_changelist")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Dwarf" in content
    assert "False" in content or "No" in content  # is_active
    assert "5" in content  # sort_order


@pytest.mark.django_db
def test_characterclass_admin_list_display(site_admin, login, club):
    """CharacterClass admin shows correct fields in changelist."""
    CharacterClass.objects.create(club=club, name="Wizard", is_active=True, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_characterclass_changelist")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Wizard" in content
    assert "True" in content or "Yes" in content  # is_active
    assert "2" in content  # sort_order


@pytest.mark.django_db
def test_background_admin_list_display(site_admin, login, club):
    """Background admin shows correct fields in changelist."""
    Background.objects.create(club=club, name="Noble", is_active=True, sort_order=3)
    client = login(site_admin)

    url = reverse("admin:character_options_background_changelist")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Noble" in content
    assert "True" in content or "Yes" in content  # is_active
    assert "3" in content  # sort_order


@pytest.mark.django_db
def test_species_admin_date_hierarchy(site_admin, login, club):
    """Species admin changelist has date_hierarchy on created."""
    Species.objects.create(club=club, name="Elf", is_active=True, sort_order=1)
    client = login(site_admin)

    url = reverse("admin:character_options_species_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["cl"].date_hierarchy == "created"


@pytest.mark.django_db
def test_species_admin_list_filter_club_and_is_active(site_admin, login, club):
    """Species admin changelist filters by club and is_active."""
    from accounts.models import Club

    club_b = Club.objects.create(name="Club B", slug="club-b")
    Species.objects.create(club=club, name="Elf", is_active=True, sort_order=1)
    Species.objects.create(club=club_b, name="Orc", is_active=False, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_species_changelist")
    response = client.get(url)
    assert response.status_code == 200
    field_paths = [spec.field_path for spec in response.context["cl"].filter_specs]
    assert "club" in field_paths
    assert "is_active" in field_paths


@pytest.mark.django_db
def test_species_admin_search_name(site_admin, login, club):
    """Species admin changelist search filters on name."""
    Species.objects.create(club=club, name="Alpha Elf", is_active=True, sort_order=1)
    Species.objects.create(club=club, name="Beta Human", is_active=True, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_species_changelist")
    response = client.get(url, {"q": "Alpha"})
    assert response.status_code == 200
    assert response.context["cl"].result_count == 1
    content = response.content.decode()
    assert "Alpha Elf" in content
    assert "Beta Human" not in content


@pytest.mark.django_db
def test_characterclass_admin_date_hierarchy(site_admin, login, club):
    """CharacterClass admin changelist has date_hierarchy on created."""
    CharacterClass.objects.create(club=club, name="Fighter", is_active=True, sort_order=1)
    client = login(site_admin)

    url = reverse("admin:character_options_characterclass_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["cl"].date_hierarchy == "created"


@pytest.mark.django_db
def test_characterclass_admin_list_filter_club_and_is_active(site_admin, login, club):
    """CharacterClass admin changelist filters by club and is_active."""
    from accounts.models import Club

    club_b = Club.objects.create(name="Club B", slug="club-b")
    CharacterClass.objects.create(club=club, name="Fighter", is_active=True, sort_order=1)
    CharacterClass.objects.create(club=club_b, name="Rogue", is_active=False, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_characterclass_changelist")
    response = client.get(url)
    assert response.status_code == 200
    field_paths = [spec.field_path for spec in response.context["cl"].filter_specs]
    assert "club" in field_paths
    assert "is_active" in field_paths


@pytest.mark.django_db
def test_characterclass_admin_search_name(site_admin, login, club):
    """CharacterClass admin changelist search filters on name."""
    CharacterClass.objects.create(club=club, name="Alpha Fighter", is_active=True, sort_order=1)
    CharacterClass.objects.create(club=club, name="Beta Wizard", is_active=True, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_characterclass_changelist")
    response = client.get(url, {"q": "Alpha"})
    assert response.status_code == 200
    assert response.context["cl"].result_count == 1
    content = response.content.decode()
    assert "Alpha Fighter" in content
    assert "Beta Wizard" not in content


@pytest.mark.django_db
def test_background_admin_date_hierarchy(site_admin, login, club):
    """Background admin changelist has date_hierarchy on created."""
    Background.objects.create(club=club, name="Soldier", is_active=True, sort_order=1)
    client = login(site_admin)

    url = reverse("admin:character_options_background_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["cl"].date_hierarchy == "created"


@pytest.mark.django_db
def test_background_admin_list_filter_club_and_is_active(site_admin, login, club):
    """Background admin changelist filters by club and is_active."""
    from accounts.models import Club

    club_b = Club.objects.create(name="Club B", slug="club-b")
    Background.objects.create(club=club, name="Soldier", is_active=True, sort_order=1)
    Background.objects.create(club=club_b, name="Sage", is_active=False, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_background_changelist")
    response = client.get(url)
    assert response.status_code == 200
    field_paths = [spec.field_path for spec in response.context["cl"].filter_specs]
    assert "club" in field_paths
    assert "is_active" in field_paths


@pytest.mark.django_db
def test_background_admin_search_name(site_admin, login, club):
    """Background admin changelist search filters on name."""
    Background.objects.create(club=club, name="Alpha Noble", is_active=True, sort_order=1)
    Background.objects.create(club=club, name="Beta Acolyte", is_active=True, sort_order=2)
    client = login(site_admin)

    url = reverse("admin:character_options_background_changelist")
    response = client.get(url, {"q": "Alpha"})
    assert response.status_code == 200
    assert response.context["cl"].result_count == 1
    content = response.content.decode()
    assert "Alpha Noble" in content
    assert "Beta Acolyte" not in content


def test_every_character_options_model_is_in_the_admin():
    """New character_options models must be registered, or named here with a reason."""
    from django.apps import apps
    from django.contrib import admin as django_admin

    left_out_on_purpose = set()
    registered = {m.__name__ for m in django_admin.site._registry}
    missing = (
        {m.__name__ for m in apps.get_app_config("character_options").get_models()}
        - registered
        - left_out_on_purpose
    )
    assert not missing, (
        f"Register these character_options models in character_options/admin.py: {sorted(missing)}"
    )


@pytest.mark.django_db
@pytest.mark.story("U2397")
def test_subclass_admin_class_fields_are_autocomplete(site_admin, login, club):
    """Both class fields on a subclass use the autocomplete widget."""
    from django.contrib.admin.widgets import AutocompleteSelect

    from character_options.models import Subclass

    cls = CharacterClass.objects.create(club=club, name="Wizard")
    subclass = Subclass.objects.create(
        club=club, character_class=cls, spell_list_class=cls, name="Evoker"
    )
    client = login(site_admin)

    response = client.get(reverse("admin:character_options_subclass_changelist"))
    assert response.status_code == 200

    response = client.get(reverse("admin:character_options_subclass_change", args=[subclass.pk]))
    assert response.status_code == 200
    form = response.context["adminform"].form
    for name in ("character_class", "spell_list_class"):
        assert isinstance(form.fields[name].widget.widget, AutocompleteSelect)
    html = response.content.decode()
    assert "admin-autocomplete" in html
    assert 'id="id_character_class"' in html
    assert 'id="id_spell_list_class"' in html


@pytest.mark.django_db
@pytest.mark.story("U2397")
def test_admin_system_checks_pass():
    """Django reports no admin errors."""
    from django.core.checks import run_checks

    assert [m for m in run_checks() if m.id.startswith("admin.")] == []
