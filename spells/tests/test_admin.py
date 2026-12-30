"""Test the spell grant admin FK widgets."""

import pytest
from django.contrib.admin.widgets import ForeignKeyRawIdWidget
from django.urls import reverse

from character_options.models import CharacterClass, FeatureOption, OptionFeature, Subclass
from spells.models import FeatureSpell, Spell


@pytest.mark.django_db
@pytest.mark.story("U2397")
def test_featurespell_admin_option_is_raw_id(site_admin, login, club):
    """The option field is a raw id input on the change form."""
    cls = CharacterClass.objects.create(club=club, name="Wizard")
    subclass = Subclass.objects.create(club=club, character_class=cls, name="Evoker")
    feature = OptionFeature.objects.create(
        club=club, subclass=subclass, name="Arcane Gift", level=3, edition="2014"
    )
    option = FeatureOption.objects.create(feature=feature, name="Bolt")
    spell = Spell.objects.create(club=club, name="Fire Bolt", level=0)
    grant = FeatureSpell.objects.create(feature=feature, option=option, spell=spell, level=3)
    client = login(site_admin)

    response = client.get(reverse("admin:spells_featurespell_changelist"))
    assert response.status_code == 200

    response = client.get(reverse("admin:spells_featurespell_change", args=[grant.pk]))
    assert response.status_code == 200
    widget = response.context["adminform"].form.fields["option"].widget
    assert isinstance(widget, ForeignKeyRawIdWidget)
    assert "vForeignKeyRawIdAdminField" in response.content.decode()
