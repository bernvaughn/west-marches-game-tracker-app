"""Size tests for the shared item picker: page must not grow with the catalogue."""

import pytest
from django import forms
from django.urls import reverse

from items.models import Item
from items.widgets import ItemPickerWidget

pytestmark = [pytest.mark.django_db, pytest.mark.story("U566")]


class SixPickerForm(forms.Form):
    """A form with six item pickers, like the new quest form."""

    item_1 = forms.Field(widget=ItemPickerWidget(), required=False)
    item_2 = forms.Field(widget=ItemPickerWidget(), required=False)
    item_3 = forms.Field(widget=ItemPickerWidget(), required=False)
    item_4 = forms.Field(widget=ItemPickerWidget(), required=False)
    item_5 = forms.Field(widget=ItemPickerWidget(), required=False)
    item_6 = forms.Field(widget=ItemPickerWidget(), required=False)


def _create_items(club, count):
    for i in range(count):
        Item.objects.create(club=club, name=f"Item {i:04d}", value_cp=100)


def test_six_picker_form_same_size_at_50_and_1000_items(club):
    """A six-picker form renders the same HTML size at 50 and 1,000 items."""
    _create_items(club, 50)

    form = SixPickerForm()
    for field in form.fields.values():
        field.widget.club = club
    html_50 = form.as_p()

    Item.objects.bulk_create(
        Item(club=club, name=f"Item {i:04d}", value_cp=100) for i in range(50, 1000)
    )

    form = SixPickerForm()
    for field in form.fields.values():
        field.widget.club = club
    html_1000 = form.as_p()

    assert len(html_50) == len(html_1000)


def test_new_quest_form_under_120_kb_at_1000_items(club, club_admin_client):
    """The new quest form is under 120 KB at 1,000 items."""
    _create_items(club, 1000)

    url = reverse("quests:create", args=[club.slug])
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    # Six pickers render six search inputs.
    assert html.count('type="search"') >= 6
    assert len(response.content) < 120_000
