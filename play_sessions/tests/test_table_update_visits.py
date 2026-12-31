"""A table update carries the tiles the table visited. Applying it records the visits."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model

from accounts.models import Membership
from map.models import HexMap, TileVisit
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    TableUpdate,
)
from play_sessions.table_updates import (
    PayloadError,
    approve_update,
    payload_to_wrapup_data,
    validate_payload,
)
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("STORYID")]
User = get_user_model()


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def guest(club):
    user = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def table(session, guest):
    return SessionTable.objects.create(session=session, name="Cellar", gm=guest, gm_is_guest=True)


@pytest.fixture
def cast(club, session, table, player):
    member = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    out = []
    for name in ("Aria", "Bo"):
        char = Character.objects.create(club=club, owner=member, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
        out.append(char)
    return out


@pytest.fixture
def hex_map(club):
    return HexMap.objects.create(club=club, name="Wilds")


def payload(cast, *tiles):
    return {
        "played": [c.pk for c in cast],
        "characters": [],
        "recap": "Won.",
        "visited_tiles": list(tiles),
    }


def tile(hex_map, q=1, r=2):
    return {"map_id": hex_map.pk, "q": q, "r": r}


def errors_of(data, table, user):
    with pytest.raises(PayloadError) as info:
        validate_payload(data, table, user)
    return info.value.errors


def test_valid_tiles_are_kept_and_duplicates_dropped(table, guest, cast, hex_map):
    data = payload(cast, tile(hex_map), tile(hex_map), tile(hex_map, 3, 4))
    cleaned = validate_payload(data, table, guest)
    assert cleaned["visited_tiles"] == [tile(hex_map), tile(hex_map, 3, 4)]


def test_no_tiles_leaves_the_key_out(table, guest, cast):
    assert "visited_tiles" not in validate_payload(payload(cast), table, guest)


@pytest.mark.parametrize(
    "bad",
    [
        {"map_id": "x", "q": 1, "r": 1},
        {"map_id": 1, "q": 1},
        {"map_id": 1, "q": 1.5, "r": 1},
        "tile",
    ],
)
def test_bad_tile_shapes_are_refused(table, guest, cast, bad):
    errors = errors_of(payload(cast, bad), table, guest)
    assert "visited_tiles" in errors[0]


def test_unknown_keys_are_refused(table, guest, cast, hex_map):
    errors = errors_of(payload(cast, {**tile(hex_map), "z": 1}), table, guest)
    assert "unknown keys z" in errors[0]


def test_more_than_fifty_tiles_are_refused(table, guest, cast, hex_map):
    tiles = [tile(hex_map, q, 0) for q in range(51)]
    assert "at most 50" in errors_of(payload(cast, *tiles), table, guest)[0]


def test_other_club_and_archived_maps_are_refused(table, guest, cast, hex_map, other_club):
    foreign = HexMap.objects.create(club=other_club, name="Far")
    old = HexMap.objects.create(club=hex_map.club, name="Old", archived=True)
    errors = errors_of(payload(cast, tile(foreign), tile(old)), table, guest)
    assert len(errors) == 2
    assert all("is not a map of this club" in e for e in errors)


def test_map_off_refuses_visits(table, guest, cast, hex_map, club, club_features_off):
    club_features_off(club, "map")
    errors = errors_of(payload(cast, tile(hex_map)), table, guest)
    assert "map is off" in errors[0]


def test_guest_update_records_no_visit_until_applied(
    table, guest, cast, hex_map, game_master
):
    cleaned = validate_payload(payload(cast, tile(hex_map)), table, guest)
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest, payload=cleaned
    )
    assert not TileVisit.objects.exists()
    approve_update(update, game_master, payload_to_wrapup_data(cleaned, table))
    visits = TileVisit.objects.filter(map=hex_map, q=1, r=2)
    assert {v.character_id for v in visits} == {c.pk for c in cast}


def test_apply_skips_existing_visits(table, guest, cast, hex_map, game_master):
    TileVisit.objects.create(map=hex_map, q=1, r=2, character=cast[0], date=datetime(2024, 1, 1))
    cleaned = validate_payload(payload(cast, tile(hex_map)), table, guest)
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest, payload=cleaned
    )
    approve_update(update, game_master, payload_to_wrapup_data(cleaned, table))
    assert TileVisit.objects.filter(map=hex_map).count() == 2
