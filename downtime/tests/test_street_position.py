"""Downtime action street position: new actions append at the end of the street (U243/U244)."""

import pytest

from downtime.models import DowntimeAction
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U244")]


def test_new_action_appends_after_last_place(club, other_club):
    Shop.objects.create(club=club, name="Shop", street_position=4)
    action = DowntimeAction.objects.create(club=club, name="Train")
    assert action.street_position == 5
    assert action.building == "inn"
    other = DowntimeAction.objects.create(club=other_club, name="Elsewhere")
    assert other.street_position == 0  # no leak between clubs


def test_explicit_street_position_wins(club):
    action = DowntimeAction.objects.create(club=club, name="Placed", street_position=2)
    assert action.street_position == 2


def test_building_field_choices(club):
    action = DowntimeAction.objects.create(club=club, name="Site", building="building_site")
    assert action.building == "building_site"
    assert DowntimeAction._meta.get_field("building").default == "inn"
