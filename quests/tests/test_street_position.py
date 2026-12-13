"""Quest street position: new quests append at the end of the street (U243/U244)."""

import pytest

from quests.models import Quest
from shops.models import Shop
from shops.town import town_fixtures

pytestmark = [pytest.mark.django_db, pytest.mark.story("U244")]


def test_new_quest_appends_after_last_place(club, other_club):
    Shop.objects.create(club=club, name="Shop", street_position=4)
    quest = Quest.objects.create(club=club, name="Wolf hunt")
    assert quest.street_position == 5
    assert quest.building == "guild_hall"
    town_fixtures(club)
    other = Quest.objects.create(club=other_club, name="Elsewhere")
    assert other.street_position == 0  # no leak between clubs


def test_explicit_street_position_wins(club):
    quest = Quest.objects.create(club=club, name="Placed", street_position=2)
    assert quest.street_position == 2


def test_building_field_choices(club):
    quest = Quest.objects.create(club=club, name="Caravan", building="caravan")
    assert quest.building == "caravan"
    assert Quest._meta.get_field("building").default == "guild_hall"
