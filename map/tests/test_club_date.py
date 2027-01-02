from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from map.services import add_found_marks, add_to_credit, record_visits


@pytest.mark.story("U2504")
@pytest.mark.parametrize(
    "zone, moment, expected",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
)
def test_map_dates(
    club, hex_map, tile_location, character, login, game_master, player, zone, moment, expected
):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        gm = login(game_master)
        member = login(player)
        for client, name, args in [
            (gm, "visits", [hex_map.pk, 1, 0]),
            (gm, "encounter_create", [tile_location.pk]),
            (member, "request_visit", [hex_map.pk]),
        ]:
            page = client.get(reverse(f"map:{name}", args=[club.slug, *args]))
            assert page.status_code == 200
            assert page.context["form"]["date"].value() == expected
        assert record_visits(hex_map, 1, 0, [character])[0].date == expected
        assert add_to_credit(tile_location, "discovered", [character]).date == expected
        assert add_found_marks(tile_location, [character])[0].date == expected


@pytest.mark.story("U2504")
def test_map_queries(
    club, hex_map, tile_location, character, login, game_master, player, django_assert_num_queries
):
    gm = login(game_master)
    member = login(player)
    for client, name, args, count in [
        (gm, "visits", [hex_map.pk, 1, 0], 16),
        (gm, "encounter_create", [tile_location.pk], 15),
        (member, "request_visit", [hex_map.pk], 13),
    ]:
        url = reverse(f"map:{name}", args=[club.slug, *args])
        client.get(url)
        with django_assert_num_queries(count):
            assert client.get(url).status_code == 200
