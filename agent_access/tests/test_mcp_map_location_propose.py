"""Map proposals through the connector and the GM review inbox."""

import datetime

import pytest
from django.urls import reverse

from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from map.models import Encounter, HexMap, Location

pytestmark = [pytest.mark.django_db, pytest.mark.story("U242101")]


@pytest.fixture
def world(club):
    return HexMap.objects.create(club=club, name="Wilds")


@pytest.fixture
def tower(world):
    return Location.objects.create(tile=world.tiles.first(), name="Tower", is_starter=True)


@pytest.fixture
def propose(call, gm_connection):
    def send(tool, **args):
        err, result = call(gm_connection[1], tool, **args)
        assert not err, result
        return ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])

    return send


@pytest.fixture
def approve(login, game_master, club):
    client = login(game_master)

    def review(change, summary, detail):
        inbox = client.get(reverse("agent_access:changes", args=[club.slug]))
        assert summary in inbox.content.decode()
        args = [club.slug, change.pk]
        page = client.get(reverse("agent_access:change_detail", args=args))
        assert detail in page.content.decode()
        assert "Wilds, tile (" in page.content.decode()
        url = reverse("agent_access:change_approve", args=args)
        assert client.post(url, {"revision": change.revision}).status_code == 302
        change.refresh_from_db()
        assert change.approved_by == game_master
        return change.target

    return review


def test_location(propose, approve, world, game_master):
    change = propose(
        "propose_location",
        map_id=world.pk,
        q=3,
        r=-1,
        name="Keep",
        target_band="1-2",
        player_notes="Walls",
        gm_notes="Trap",
    )
    assert not world.tiles.filter(q=3, r=-1).exists()
    loc = approve(change, "Keep · Wilds, tile (3, -1)", "Levels 1-2")
    assert (loc.tile.map, loc.tile.q, loc.tile.r) == (world, 3, -1)
    assert (loc.name, loc.player_notes, loc.gm_notes) == ("Keep", "Walls", "Trap")
    changes.undo(change, game_master)
    assert not world.tiles.filter(q=3, r=-1).exists()


def test_update(propose, approve, tower, game_master):
    change = propose("propose_location_update", location_id=tower.pk, name="Fort", gm_notes="Trap")
    tower.refresh_from_db()
    assert tower.name == "Tower"
    loc = approve(change, "Tower: Name, GM notes", "Trap")
    assert loc.name == "Fort" and not loc.is_starter
    changes.undo(change, game_master)
    tower.refresh_from_db()
    assert tower.is_starter and tower.name == "Tower" and tower.gm_notes == ""


def test_encounter(propose, approve, tower, game_master):
    change = propose("propose_encounter", location_id=tower.pk, text="Giant", date="2026-02-01")
    assert not tower.encounters.exists()
    encounter = approve(change, "Encounter at Tower: Giant", "Giant")
    assert encounter.description == "Giant" and encounter.date == datetime.date(2026, 2, 1)
    changes.undo(change, game_master)
    assert not tower.encounters.exists()


@pytest.mark.parametrize(
    "tool,args",
    [
        ("propose_location", dict(map_id=1, q=0, r=1, name="Keep")),
        ("propose_location_update", dict(location_id=1, name="Keep")),
        ("propose_encounter", dict(location_id=1, text="Giant")),
    ],
)
def test_player_refused(player, club, tool, args):
    from agent_access.mcp import tools_map_locations
    from agent_access.mcp.server import AgentContext, ToolError

    conn, _ = create_token(player, club, "Player")
    ctx = AgentContext(connection=conn, user=player, club=club)
    with pytest.raises(ToolError, match="Only a GM"):
        getattr(tools_map_locations, tool)(ctx, None, **args)
    assert not ProposedChange.objects.exists()


def test_discovery(call, gm_connection, describe_via_mcp):
    from map.models import BANDS

    secret = gm_connection[1]
    err, result = call(secret, "describe_mcp", topic="map")
    assert not err
    for tool in ("propose_location", "propose_location_update", "propose_encounter"):
        assert tool in result["content"][0]["text"]
    _, data = describe_via_mcp(secret)
    assert data["allowed_values"]["bands"] == [key for key, _ in BANDS]


def test_stale_edit(propose, tower, game_master):
    change = propose("propose_location_update", location_id=tower.pk, player_notes="New")
    tower.gm_notes = "Later"
    tower.save()
    with pytest.raises(ChangeInvalid, match="changed"):
        changes.approve(change, game_master)
    tower.refresh_from_db()
    assert tower.player_notes == ""


@pytest.mark.parametrize("link", ["encounter", "credit", "mark", "parcel", "edit"])
def test_cannot_remove_used_location(propose, world, game_master, link, character):
    change = propose("propose_location", map_id=world.pk, q=1, r=0, name="Mill")
    loc = changes.approve(change, game_master).target
    from ledger.models import LootParcel
    from map.models import FoundMark, LocationCredit

    if link == "encounter":
        Encounter.objects.create(location=loc, description="Dragon")
    elif link == "credit":
        LocationCredit.objects.create(location=loc, kind=LocationCredit.Kind.DISCOVERED)
    elif link == "mark":
        FoundMark.objects.create(location=loc, character=character)
    elif link == "parcel":
        LootParcel.objects.create(club=world.club, location=loc, name="Chest", coins=10)
    else:
        loc.symbol = "star"
        loc.save()
    with pytest.raises(ChangeNotUndoable):
        changes.undo(change, game_master)
    assert Location.objects.filter(pk=loc.pk).exists()


@pytest.mark.parametrize(
    "tool,fields",
    [
        ("propose_location_update", {"gm_notes": "New"}),
        ("propose_encounter", {"text": "Dragon"}),
    ],
)
def test_undo_preserves_later_edits(propose, tower, game_master, tool, fields):
    change = propose(tool, location_id=tower.pk, **fields)
    obj = changes.approve(change, game_master).target
    if isinstance(obj, Location):
        obj.revealed_to_club = True
    else:
        obj.description = "Wyrm"
    obj.save()
    with pytest.raises(ChangeNotUndoable):
        changes.undo(change, game_master)


def test_archived_and_other_club(call, gm_connection, world, other_club):
    world.archived = True
    world.save()
    foreign = HexMap.objects.create(club=other_club, name="Foreign")
    for m in (world, foreign):
        loc = Location.objects.create(tile=m.tiles.first(), name="Secret")
        for tool, args in (
            ("propose_location", dict(map_id=m.pk, q=1, r=2, name="Keep")),
            ("propose_location_update", dict(location_id=loc.pk, name="Fort")),
            ("propose_encounter", dict(location_id=loc.pk, text="Dragon")),
        ):
            err, result = call(gm_connection[1], tool, **args)
            assert err and "Secret" not in str(result)
    assert not ProposedChange.objects.exists()


@pytest.mark.parametrize(
    "tool,fields",
    [
        ("propose_location_update", {}),
        ("propose_location_update", {"name": " "}),
        ("propose_location_update", {"target_band": "unknown"}),
        ("propose_location_update", {"gm_notes": "x" * 5001}),
        ("propose_location_update", {"player_notes": "x" * 5001}),
        ("propose_location_update", {"name": "Keep", "q": 1}),
        ("propose_encounter", {"text": " "}),
        ("propose_encounter", {"text": "x" * 5001}),
        ("propose_encounter", {"text": "Dragon", "date": "2026-02-29"}),
    ],
)
def test_invalid(call, gm_connection, tower, tool, fields):
    err, _ = call(gm_connection[1], tool, location_id=tower.pk, **fields)
    assert err
    assert not ProposedChange.objects.exists()


def test_admin_can_approve_undated_encounter(propose, tower, club_admin):
    change = propose("propose_encounter", location_id=tower.pk, text="Storm")
    encounter = changes.approve(change, club_admin).target
    assert encounter.date is None
    changes.undo(change, club_admin)
    assert not tower.encounters.exists()


def test_approval_checks_map_again(propose, world, game_master):
    change = propose("propose_location", map_id=world.pk, q=2, r=0, name="Keep")
    world.archived = True
    world.save()
    with pytest.raises(ChangeInvalid):
        changes.approve(change, game_master)
    assert not world.tiles.filter(q=2, r=0).exists()
