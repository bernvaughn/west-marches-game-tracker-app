"""The SRD mark on starting equipment kit lists."""

import pytest
from django.urls import reverse

from items.models import Item
from starting_equipment.models import (
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U880")]

MARK = '<span class="wm-badge wm-badge--info">SRD</span>'


@pytest.fixture
def lines(club, class_entry, bg_entry):
    srd = Item.objects.create(club=club, name="Dagger", value_cp=200, is_srd=True)
    club_item = Item.objects.create(club=club, name="Wooden Shield", value_cp=100, is_srd=False)
    for item in (srd, club_item):
        StartingEquipmentClassLine.objects.create(class_entry=class_entry, item=item, quantity=1)
        StartingEquipmentBackgroundLine.objects.create(
            background_entry=bg_entry, item=item, quantity=1
        )


def _page(login, club_admin, name, club, template):
    kwargs = {"club_slug": club.slug}
    if name == "template_detail":
        kwargs["pk"] = template.pk
    else:
        kwargs["template_pk"] = template.pk
    return login(club_admin).get(reverse(f"starting_equipment:{name}", kwargs=kwargs))


@pytest.mark.parametrize(
    ("name", "marks"),
    [("template_detail", 2), ("class_entry_list", 1), ("background_entry_list", 1)],
)
def test_srd_mark_on_srd_kit_lines_only(name, marks, login, club_admin, club, template, lines):
    html = _page(login, club_admin, name, club, template).content.decode()
    assert "Dagger" in html and "Wooden Shield" in html
    assert html.count(MARK) == marks
