"""Tile visits through the connector and the review inbox."""

from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from agent_access.change_kinds.base import ChangeInvalid
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.mcp.tools_map_locations import propose_visits
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from map.models import HexMap
from map.services import record_visits
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2426")]


@pytest.fixture
def world(club):
    return HexMap.objects.create(club=club, name="Wilds")


def test_propose_visits(call, gm_connection, club, login, club_admin, world, character):
    def companion(name):
        return Character.objects.create(club=club, owner=character.owner, name=name)

    basil, cleo, dora = companion("Basil"), companion("Cleo"), companion("Dora")
    [original] = record_visits(world, 3, -1, [character])
    err, result = call(
        gm_connection[1],
        "propose_visits",
        map_id=world.pk,
        q=3,
        r=-1,
        character_ids=[character.pk, basil.pk, cleo.pk, dora.pk],
        date="2026-02-01",
        note="After the game",
    )
    assert not err, result
    change = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    assert change.payload["character_ids"] == [basil.pk, cleo.pk, dora.pk]
    assert change.note == "After the game"
    assert list(world.visits.all()) == [original]

    client = login(club_admin)
    inbox = client.get(reverse("agent_access:changes", args=[club.slug]))
    assert "Visits to Wilds (3, -1): 3 characters" in inbox.content.decode()
    args = [club.slug, change.pk]
    detail = client.get(reverse("agent_access:change_detail", args=args)).content.decode()
    for value in ("Wilds, tile (3, -1)", "Basil, Cleo, Dora", "2026-02-01"):
        assert value in detail

    [concurrent] = record_visits(world, 3, -1, [basil])
    url = reverse("agent_access:change_approve", args=args)
    assert client.post(url, {"revision": change.revision}).status_code == 302
    change.refresh_from_db()
    assert change.approved_by == club_admin
    created = world.visits.filter(character__in=[cleo, dora], q=3, r=-1, date=date(2026, 2, 1))
    assert created.count() == 2
    assert set(change.applied["visit_ids"]) == set(created.values_list("pk", flat=True))
    created.first().delete()
    changes.undo(change, club_admin)
    assert set(world.visits.all()) == {original, concurrent}


def test_player_refused(player, club, world, character):
    connection, _ = create_token(player, club, "Player")
    ctx = AgentContext(connection=connection, user=player, club=club)
    with pytest.raises(ToolError, match="Only a GM"):
        propose_visits(ctx, None, world.pk, 1, 2, [character.pk])
    assert not ProposedChange.objects.exists()


def test_discovery(call, gm_connection):
    err, result = call(gm_connection[1], "describe_mcp", topic="map")
    assert not err
    assert "propose_visits" in result["content"][0]["text"]


def test_default_date_and_repeat(call, gm_connection, world, character, game_master):
    from play_sessions.core import to_club_local

    args = dict(map_id=world.pk, q=0, r=0, character_ids=[character.pk])
    today = to_club_local(world.club, timezone.now()).date()
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert not err, result
    change = ProposedChange.objects.get()
    assert change.payload["date"] == today.isoformat()
    changes.approve(change, game_master)
    assert world.visits.get().date == today
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert err
    assert (
        "Every character already has a visit recorded on this tile." in result["content"][0]["text"]
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"character_ids": []},
        {"character_ids": [1, 1]},
        {"date": "2026-02-30"},
        {"date": "20260201"},
        {"q": 2**32},
    ],
)
def test_invalid(call, gm_connection, world, character, fields):
    args = dict(map_id=world.pk, q=0, r=0, character_ids=[character.pk])
    err, result = call(gm_connection[1], "propose_visits", **{**args, **fields})
    assert err, result
    assert not ProposedChange.objects.exists()


def test_recheck_character(call, gm_connection, world, character, game_master):
    args = dict(map_id=world.pk, q=0, r=0, character_ids=[character.pk])
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert not err, result
    character.archived_at = timezone.now()
    character.save()
    with pytest.raises(ChangeInvalid):
        changes.approve(ProposedChange.objects.get(), game_master)
    assert not world.visits.exists()
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert err, result


def test_character_limit(call, gm_connection, world, character):
    others = Character.objects.bulk_create(
        [Character(club=world.club, owner=character.owner, name=f"Hero {i}") for i in range(100)]
    )
    args = dict(map_id=world.pk, q=1, r=2, character_ids=[c.pk for c in others])
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert not err, result
    assert len(ProposedChange.objects.get().payload["character_ids"]) == 100
    args["character_ids"].append(character.pk)
    err, result = call(gm_connection[1], "propose_visits", **args)
    assert err, result
    assert ProposedChange.objects.count() == 1


def test_foreign_map_and_character(
    call, gm_connection, world, character, other_club, other_club_gm_connection
):
    foreign_owner = other_club_gm_connection[0].user.memberships.get(club=other_club)
    outsider = Character.objects.create(club=other_club, owner=foreign_owner, name="Guest")
    err, result = call(
        gm_connection[1], "propose_visits", map_id=world.pk, q=1, r=2, character_ids=[outsider.pk]
    )
    assert err, result
    foreign = HexMap.objects.create(club=other_club, name="Elsewhere")
    err, result = call(
        gm_connection[1],
        "propose_visits",
        map_id=foreign.pk,
        q=1,
        r=2,
        character_ids=[character.pk],
    )
    assert err, result
