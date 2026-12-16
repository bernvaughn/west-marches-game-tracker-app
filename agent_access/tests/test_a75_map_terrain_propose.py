"""A75: propose terrain for many map tiles."""

import pytest
from django.urls import reverse

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from map.models import HexMap, Tile

pytestmark = [pytest.mark.story("A75"), pytest.mark.django_db]


@pytest.fixture
def hex_map(club):
    return HexMap.objects.create(club=club, name="Wilds")


def tile_list(*rows):
    return [{"q": q, "r": r, "terrain": t} for q, r, t in rows]


def propose(mcp, secret, hex_map, tiles, **kw):
    return mcp(secret, "propose_map_terrain", map_id=hex_map.pk, tiles=tiles, **kw)


def make_change(club, connection, hex_map, tiles):
    kind = get_kind("map_terrain")
    cleaned = kind.validate(club, {"map_id": hex_map.pk, "tiles": tiles})
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="map_terrain",
        payload=cleaned,
        before=kind.snapshot(club, cleaned),
        status="pending",
    )


def terrain_at(hex_map, q, r):
    tile = Tile.objects.filter(map=hex_map, q=q, r=r).first()
    return tile.terrain if tile else None


def test_propose_approve_undo(mcp, gm_connection, club, club_admin, hex_map):
    Tile.objects.create(map=hex_map, q=1, r=0, terrain="plains")
    tiles = tile_list((3, 0, "forest"), (1, 0, "water"))
    _, res = propose(mcp, gm_connection[1], hex_map, tiles)
    assert not res.get("isError")
    change = ProposedChange.objects.get()
    assert change.kind == "map_terrain"
    assert terrain_at(hex_map, 3, 0) is None
    approve(change, club_admin)
    assert terrain_at(hex_map, 3, 0) == "forest"
    assert terrain_at(hex_map, 1, 0) == "water"
    change.refresh_from_db()
    undo(change, club_admin)
    assert terrain_at(hex_map, 3, 0) is None
    assert terrain_at(hex_map, 1, 0) == "plains"


def test_validate_collects_every_error(club, other_club, hex_map):
    kind = get_kind("map_terrain")
    foreign = HexMap.objects.create(club=other_club, name="Theirs")
    tiles = [
        {"q": 0, "r": 0, "terrain": "lava"},
        {"q": 1, "r": 1, "terrain": "forest"},
        {"q": 1, "r": 1, "terrain": "water"},
        {"q": "x", "r": 0, "terrain": ""},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(club, {"map_id": foreign.pk, "tiles": tiles})
    errors = exc.value.errors
    assert {"map_id", "tiles[0].terrain", "tiles[2]", "tiles[3].q"} <= set(errors)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(club, {"map_id": 99999, "tiles": []})
    assert {"map_id", "tiles"} <= set(exc.value.errors)
    many = [{"q": i, "r": 0, "terrain": "forest"} for i in range(201)]
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(club, {"map_id": hex_map.pk, "tiles": many})
    assert "At most 200" in exc.value.errors["tiles"]


def test_validate_tool_reports_all(mcp, gm_connection, hex_map):
    tiles = tile_list((4, 0, "lava"), (3, 0, "forest"), (3, 0, "water"))
    _, res = mcp(
        gm_connection[1],
        "validate",
        kind="map_terrain",
        payload={"map_id": hex_map.pk, "tiles": tiles},
    )
    text = str(res)
    assert "tiles[0].terrain" in text and "tiles[2]" in text


def test_apply_refuses_when_tile_changed(gm_connection, club, club_admin, hex_map):
    change = make_change(club, gm_connection[0], hex_map, tile_list((3, 0, "forest")))
    Tile.objects.create(map=hex_map, q=3, r=0, terrain="swamp")
    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)


def test_undo_refuses_when_tile_changed(gm_connection, club, club_admin, hex_map):
    change = make_change(club, gm_connection[0], hex_map, tile_list((3, 0, "forest")))
    approve(change, club_admin)
    Tile.objects.filter(map=hex_map, q=3, r=0).update(terrain="hills")
    change.refresh_from_db()
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)


def test_admin_edit_adding_position_applies_and_undoes(gm_connection, club, club_admin, hex_map):
    change = make_change(club, gm_connection[0], hex_map, tile_list((3, 0, "forest")))
    payload = dict(change.payload)
    payload["tiles"] = payload["tiles"] + tile_list((2, 2, "desert"))
    change.edited_payload = payload
    change.save()
    approve(change, club_admin)
    assert terrain_at(hex_map, 2, 2) == "desert"
    change.refresh_from_db()
    undo(change, club_admin)
    assert terrain_at(hex_map, 2, 2) is None
    assert terrain_at(hex_map, 3, 0) is None


def test_detail_page_shows_labels(gm_connection, club, club_admin_client, hex_map):
    Tile.objects.create(map=hex_map, q=1, r=1, terrain="water")
    change = make_change(club, gm_connection[0], hex_map, tile_list((3, 0, "forest"), (1, 1, "")))
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    html = club_admin_client.get(url).content.decode()
    assert "(3, 0)" in html and "(1, 1)" in html
    assert "Forest" in html and "Water" in html
    assert ">forest<" not in html


def test_feature_toggle_and_describe(
    mcp, describe_via_mcp, gm_connection, club, hex_map, club_features_off
):
    secret = gm_connection[1]
    _, data = describe_via_mcp(secret)
    assert "map_terrain" in {k["key"] for k in data["kinds"]}
    assert "terrains" in data["allowed_values"]
    assert "max_terrain_tiles" in data["limits"]
    club_features_off(club, "map")
    _, res = propose(mcp, secret, hex_map, tile_list((3, 0, "forest")))
    assert res.get("isError")
    _, data = describe_via_mcp(secret)
    assert "map_terrain" not in {k["key"] for k in data["kinds"]}
    refused, res = describe_via_mcp(secret, topic="map")
    assert refused and "turned off" in res["content"][0]["text"]
    refused, res = describe_via_mcp(secret, tool="propose_map_terrain")
    assert refused and "turned off" in res["content"][0]["text"]
    _, res = mcp(
        secret,
        "validate",
        kind="map_terrain",
        payload={"map_id": hex_map.pk, "tiles": tile_list((3, 0, "forest"))},
    )
    assert "turned off" in str(res)


def test_idempotency_key(mcp, gm_connection, hex_map):
    tiles = tile_list((3, 0, "forest"))
    _, first = propose(mcp, gm_connection[1], hex_map, tiles, idempotency_key="k1")
    _, second = propose(mcp, gm_connection[1], hex_map, tiles, idempotency_key="k1")
    assert ProposedChange.objects.count() == 1
    assert second["structuredContent"]["created"] is False
    assert first["structuredContent"]["created"] is True
