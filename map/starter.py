"""Starter content for a new club."""

from map import services
from map.models import HexMap, Location

LOCATIONS = [
    (
        0,
        -1,
        "The Old Watchtower",
        "A stone tower on the ridge. Nobody has kept watch there for years.",
    ),
    (1, 0, "The Mill", "A water mill on the river. The farmers bring their grain here."),
    (
        -1,
        1,
        "Barrow Hill",
        "A grassy hill with old burial mounds. People keep away after dark.",
    ),
]


def seed_starter_map(club):
    hex_map = HexMap.objects.create(club=club, name="The Town", is_starter=True)
    for q, r, name, notes in LOCATIONS:
        Location.objects.create(
            tile=services.ensure_tile(hex_map, q, r),
            name=name,
            player_notes=notes,
            is_starter=True,
        )
    return hex_map
