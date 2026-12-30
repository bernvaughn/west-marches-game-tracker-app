"""Test the character build admin FK widgets."""

import pytest
from django.contrib.admin.widgets import ForeignKeyRawIdWidget
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature


@pytest.mark.django_db
@pytest.mark.story("U2397")
def test_characterchoice_admin_weapon_is_raw_id(site_admin, login, club, character, item):
    """The weapon field is a raw id input on the change form."""
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Weapon Mastery", level=1
    )
    choice = CharacterChoice.objects.create(
        character=character, feature=feature, slot=0, weapon=item
    )
    client = login(site_admin)

    response = client.get(reverse("admin:character_build_characterchoice_changelist"))
    assert response.status_code == 200

    response = client.get(reverse("admin:character_build_characterchoice_change", args=[choice.pk]))
    assert response.status_code == 200
    widget = response.context["adminform"].form.fields["weapon"].widget
    assert isinstance(widget, ForeignKeyRawIdWidget)
    assert "vForeignKeyRawIdAdminField" in response.content.decode()
