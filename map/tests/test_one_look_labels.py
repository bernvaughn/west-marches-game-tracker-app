"""One look W: "Colour" and "GM notes" labels."""

import pytest

from agent_access.field_help import FIELD_HELP
from items.tag_forms import ItemTagForm
from map.forms import LocationForm
from play_sessions.models import PlaySession
from play_sessions.recap_forms import RecapForm
from shops.forms.manage import ShopForm

pytestmark = [pytest.mark.django_db, pytest.mark.story("U661")]


def test_location_form_says_gm_notes():
    assert LocationForm().fields["gm_notes"].label == "GM notes"


def test_colour_labels():
    assert ItemTagForm.base_fields["color"].label == "Color"
    assert ShopForm.base_fields["color"].label == "Color"
    assert FIELD_HELP["color"][0] == "Color"
    assert dict(LocationForm.base_fields["color"].choices)["grey"] == "Gray"


def test_session_and_recap_gm_notes():
    assert PlaySession._meta.get_field("gm_notes").verbose_name == "GM notes"
    assert RecapForm().fields["gm_notes"].label == "GM notes"
