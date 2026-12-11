import datetime

import pytest

from map.models import LocationCredit, Tile, TileVisit
from map.services import (
    add_to_credit,
    add_found_marks,
    apply_credit,
    ensure_tile,
    prune_tile,
    record_visits,
    remove_from_credit,
)

pytestmark = pytest.mark.story("MAP_CONTRACT")


def test_record_visits_idempotent(hex_map, player_character, second_character):
    first = record_visits(hex_map, 1, 1, [player_character, second_character])
    assert len(first) == 2
    assert first[0].date == datetime.date.today()
    assert record_visits(hex_map, 1, 1, [player_character]) == []
    assert TileVisit.objects.count() == 2


def test_record_visits_explicit_date(hex_map, player_character):
    d = datetime.date(2024, 1, 2)
    (visit,) = record_visits(hex_map, 1, 1, [player_character], d)
    assert visit.date == d


def test_add_to_credit_records_visits(tile_location, hex_map, player_character):
    add_to_credit(tile_location, "discovered", [player_character])
    credit = LocationCredit.objects.get(location=tile_location, kind="discovered")
    assert list(credit.characters.all()) == [player_character]
    assert TileVisit.objects.filter(map=hex_map, q=1, r=0, character=player_character).exists()


def test_remove_from_credit(tile_location, hex_map, player_character, second_character):
    add_to_credit(tile_location, "explored", [player_character, second_character])
    remove_from_credit(tile_location, "explored", [player_character])
    assert LocationCredit.objects.filter(location=tile_location).exists()
    remove_from_credit(tile_location, "explored", [second_character])
    assert not LocationCredit.objects.filter(location=tile_location).exists()
    assert TileVisit.objects.count() == 2
    remove_from_credit(tile_location, "explored", [second_character])


def test_ensure_and_prune(hex_map, tile_location):
    tile = ensure_tile(hex_map, 5, 5)
    assert ensure_tile(hex_map, 5, 5) == tile
    assert prune_tile(tile) is True
    assert not Tile.objects.filter(pk=tile.pk).exists()
    assert prune_tile(tile_location.tile) is False


def test_safe_town_never_pruned(hex_map):
    town = Tile.objects.get(map=hex_map, q=0, r=0)
    assert prune_tile(town) is False
    assert Tile.objects.filter(pk=town.pk).exists()


@pytest.mark.django_db
class TestApplyCredit:
    """Tests for apply_credit function."""

    def test_visit_with_location(self, tile_location, hex_map, player_character, second_character):
        """Visit credit uses location's tile when location is provided."""
        result = apply_credit(
            "visit",
            [player_character, second_character],
            datetime.date(2024, 1, 1),
            location=tile_location,
        )
        assert len(result) == 2
        assert TileVisit.objects.filter(map=hex_map, q=1, r=0).count() == 2

    def test_visit_with_map_qr(self, hex_map, player_character):
        """Visit credit uses map/q/r when location is None."""
        result = apply_credit(
            "visit",
            [player_character],
            datetime.date(2024, 1, 1),
            hex_map=hex_map,
            q=2,
            r=3,
        )
        assert len(result) == 1
        assert TileVisit.objects.filter(map=hex_map, q=2, r=3).count() == 1

    def test_visit_skip_when_no_map(self, player_character):
        """Visit is skipped when neither location nor map/q/r provided."""
        result = apply_credit(
            "visit",
            [player_character],
            datetime.date(2024, 1, 1),
            location=None,
            hex_map=None,
            q=None,
            r=None,
        )
        assert result is None
        assert TileVisit.objects.count() == 0

    def test_discovered_skip_when_location_none(self, player_character):
        """Discovered credit is skipped when location is None."""
        result = apply_credit(
            "discovered",
            [player_character],
            datetime.date(2024, 1, 1),
            location=None,
        )
        assert result is None
        assert LocationCredit.objects.count() == 0

    def test_explored_skip_when_location_none(self, player_character):
        """Explored credit is skipped when location is None."""
        result = apply_credit(
            "explored",
            [player_character],
            datetime.date(2024, 1, 1),
            location=None,
        )
        assert result is None
        assert LocationCredit.objects.count() == 0

    def test_found_skip_when_location_none(self, player_character, game_master):
        """Found credit is skipped when location is None."""
        from accounts.models import Membership
        gm_membership = Membership.objects.get(user=game_master)
        result = apply_credit(
            "found",
            [player_character],
            datetime.date(2024, 1, 1),
            location=None,
            created_by=gm_membership,
        )
        assert result is None
        assert LocationCredit.objects.count() == 0

    def test_found_with_location_and_created_by(self, tile_location, player_character, game_master):
        """Found credit works with location and created_by."""
        from accounts.models import Membership
        gm_membership = Membership.objects.get(user=game_master)
        result = apply_credit(
            "found",
            [player_character],
            datetime.date(2024, 1, 1),
            location=tile_location,
            created_by=gm_membership,
        )
        assert len(result) == 1
        from map.models import FoundMark
        assert FoundMark.objects.filter(location=tile_location, character=player_character).exists()

    def test_unknown_kind_returns_none(self, player_character):
        """Unknown kind returns None."""
        result = apply_credit(
            "unknown",
            [player_character],
            datetime.date(2024, 1, 1),
        )
        assert result is None
