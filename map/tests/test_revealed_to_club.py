import pytest

from map.models import Location

pytestmark = [pytest.mark.story("U526"), pytest.mark.django_db]


def test_location_is_not_revealed_by_default(tile_location):
    tile_location.refresh_from_db()
    assert tile_location.revealed_to_club is False


def test_field_has_db_default_and_label():
    field = Location._meta.get_field("revealed_to_club")
    assert field.db_default is False
    assert field.default is False
    assert field.verbose_name == "Shown to the whole club"
