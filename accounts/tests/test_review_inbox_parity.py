import datetime

import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from agent_access.models import ProposedBatch, ProposedChange, ProposedItem, ProposedLine
from downtime.models import DowntimePointRequest
from map.models import HexMap, Location, MapRequest, Tile
from player_characters.models import Character
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U574"), pytest.mark.django_db]


def test_inbox_total_equals_approvals_badge(
    club, club_admin, game_master, player, club_admin_client, gm_connection
):
    owner = Membership.objects.get(user=player, club=club)
    Membership.objects.filter(user=club_admin, club=club).update(is_game_master=True)
    aria = Character.objects.create(club=club, owner=owner, name="Aria", species="Elfish")
    connection = gm_connection[0]
    Message.objects.create(club=club, sender=owner, body="Hello there")
    PlayerItem.objects.create(club=club, character=aria, name="Sword", quantity=1, review="open")
    batch = ProposedBatch.objects.create(
        club=club,
        connection=connection,
        user=game_master,
        date=datetime.date(2026, 5, 1),
        idempotency_key="k1",
    )
    ProposedLine.objects.create(batch=batch, character=aria, coins=250, note="Gold")
    ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="shop_create",
        status="pending",
        payload={"name": "Test Shop"},
    )
    ProposedItem.objects.create(club=club, connection=connection, name="Moon Gem", value_cp=50)
    DowntimePointRequest.objects.create(club=club, requested_by=owner, points=3, note="Good")
    hex_map = HexMap.objects.create(club=club, name="The Marches")
    tile = Tile.objects.create(map=hex_map, q=1, r=0)
    location = Location.objects.create(tile=tile, name="Tower", color="red", symbol="T")
    MapRequest.objects.create(
        club=club,
        kind=MapRequest.Kind.DISCOVERED,
        location=location,
        tile=tile,
        map=hex_map,
        q=1,
        r=0,
        requested_by=owner,
    )
    resp = club_admin_client.get(reverse("accounts:review_inbox", args=[club.slug]))
    kinds = {a.label for a in resp.context["approvals"]}
    assert len(kinds) == len(resp.context["approvals"]) == 8
    assert resp.context["approvals_total"] == resp.context["total"] == 8
