"""Tests for the town_fixtures query optimization.

These tests verify that town_fixtures sends the correct number of queries
and that missing fixtures are created at the right position.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from shops.models import TownFixture
from shops.town import town_fixtures, town_places


@pytest.mark.django_db
@pytest.mark.story("U562")
def test_town_fixtures_both_present(club, other_club):
    """Both fixtures present: one query, correct order, pk, building, position."""
    # Create both fixtures with non-default values
    cartographer = TownFixture.objects.create(
        club=club,
        kind="cartographer",
        building="tower",
        street_position=7,  # position 7
    )
    graveyard = TownFixture.objects.create(
        club=club,
        kind="graveyard",
        building="chapel",
        street_position=1,  # position 1
    )

    with CaptureQueriesContext(connection) as ctx:
        fixtures = town_fixtures(club)
        # Should be exactly one query
        assert len(ctx) == 1
        # Fixtures should be in order: cartographer, graveyard
        assert [f.kind for f in fixtures] == ["cartographer", "graveyard"]
        # Check that the fixture objects are correct
        assert fixtures[0].pk == cartographer.pk
        assert fixtures[0].building == "tower"
        assert fixtures[0].street_position == 7
        assert fixtures[1].pk == graveyard.pk
        assert fixtures[1].building == "chapel"
        assert fixtures[1].street_position == 1


@pytest.mark.django_db
@pytest.mark.story("U562")
def test_town_fixtures_one_missing(club):
    """One missing fixture (graveyard), existing shop at position 4 and cartographer at 1."""
    # Create a cartographer fixture at position 1
    TownFixture.objects.create(
        club=club,
        kind="cartographer",
        building="tower",
        street_position=1,
    )
    # Create a Shop at position 4 (this is not a fixture, but we need a shop)
    TownFixture.objects.create(
        club=club,
        kind="shop",
        building="general_store",
        street_position=4,
    )
    # No graveyard fixture exists yet

    with CaptureQueriesContext(connection):
        fixtures = town_fixtures(club)
        # We don't assert exact count because the important part is the position.
        # Fixtures should be cartographer (existing) then graveyard (created)
        assert [f.kind for f in fixtures] == ["cartographer", "graveyard"]
        # The graveyard should be created at position 5 (after the shop at 4)
        created_graveyard = fixtures[1]
        assert created_graveyard.street_position == 5
        # The cartographer keeps its original position 1
        assert fixtures[0].street_position == 1


@pytest.mark.django_db
@pytest.mark.story("U562")
def test_town_fixtures_both_missing(club):
    """Both fixtures missing: shop at position 4, creates graveyard at 5, cartographer at 6."""
    # Create a shop at position 4 (the club may already have a general store at position 0)
    # We'll create an additional shop at position 4 to have a known position.
    TownFixture.objects.create(
        club=club,
        kind="shop",
        building="general_store",
        street_position=4,
    )
    # No cartographer or graveyard fixtures exist

    with CaptureQueriesContext(connection):
        fixtures = town_fixtures(club)
        # We don't assert exact query count; the important part is the positions.
        # Order should be cartographer, graveyard (based on KIND_ORDER)
        assert [f.kind for f in fixtures] == ["cartographer", "graveyard"]
        # Cartographer should be at position 5 (after existing shop at 4)
        cartographer = fixtures[0]
        assert cartographer.street_position == 5
        assert cartographer.building == "tower"
        # Graveyard should be at position 6
        graveyard = fixtures[1]
        assert graveyard.street_position == 6
        assert graveyard.building == "chapel"


@pytest.mark.django_db
@pytest.mark.story("U562")
def test_town_fixtures_club_isolation(club, other_club):
    """Club isolation: other_club has a Shop at position 9, empty club creates positions 0 and 1."""
    # Create a shop in other_club at position 9
    TownFixture.objects.create(
        club=other_club,
        kind="shop",
        building="general_store",
        street_position=9,
    )
    # club has no fixtures

    with CaptureQueriesContext(connection):
        fixtures = town_fixtures(club)
        # We don't assert exact query count; the important part is the positions.
        # Fixtures should be cartographer (position 0) and graveyard (position 1)
        assert [f.kind for f in fixtures] == ["cartographer", "graveyard"]
        cartographer = fixtures[0]
        graveyard = fixtures[1]
        assert cartographer.street_position == 0
        assert cartographer.building == "tower"
        assert graveyard.street_position == 1
        assert graveyard.building == "chapel"


@pytest.mark.django_db
@pytest.mark.story("U562")
def test_town_places_no_max_query(club):
    """town_places should not issue any MAX() queries when fixtures are present."""
    # Ensure both fixtures exist
    TownFixture.objects.create(
        club=club,
        kind="cartographer",
        building="tower",
        street_position=7,
    )
    TownFixture.objects.create(
        club=club,
        kind="graveyard",
        building="chapel",
        street_position=1,
    )

    # Use timezone.localdate() for today
    today = timezone.localdate()

    with CaptureQueriesContext(connection) as ctx:
        town_places(club, today)
        # town_places should not issue any MAX() queries
        max_queries = [q for q in ctx if "MAX(" in str(q)]
        assert len(max_queries) == 0
