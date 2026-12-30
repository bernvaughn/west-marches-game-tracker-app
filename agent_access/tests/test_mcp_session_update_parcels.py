"""U237601: a table update proposed through the connector may split a shared parcel."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.mcp.tools_session_update import (
    ParcelSplit,
    SessionCharacterLine,
    propose_session_update,
)
from agent_access.tokens import create_token
from ledger.models import LootParcel
from map.models import HexMap, Location, Tile
from play_sessions.models import PlaySession, SessionTable, TableUpdate
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U237601")]


def _ctx(user, club):
    conn = create_token(user, club, "Agent")[0]
    return AgentContext(connection=conn, user=user, club=club)


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Crypt", starts_at=timezone.now())


@pytest.fixture
def hero(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Hero")


@pytest.fixture
def hoard(club):
    return LootParcel.objects.create(club=club, name="Hoard", coins=100, kind="shared")


def _send(ctx, session, hero, splits, **kw):
    return propose_session_update(
        ctx,
        None,
        session.pk,
        kw.pop("key", "k1"),
        played=[hero.pk],
        characters=[SessionCharacterLine(character_id=hero.pk)],
        splits=[ParcelSplit(**s) for s in splits],
        **kw,
    )


def _split(parcel, character, coins):
    return [
        {
            "parcel_id": parcel.pk,
            "shares": [{"character_id": character.pk, "coins_cp": coins, "items": []}],
        }
    ]


def test_split_is_stored_and_shown(game_master, club, session, hero, hoard, gm_client):
    out = _send(_ctx(game_master, club), session, hero, _split(hoard, hero, 60))
    assert out["created"] is True
    update = TableUpdate.objects.get()
    assert update.payload["splits"] == _split(hoard, hero, 60)
    url = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    response = gm_client.get(url)
    assert response.status_code == 200
    assert "Hoard" in response.content.decode()


def test_share_larger_than_parcel_is_refused(game_master, club, session, hero, hoard):
    with pytest.raises(ToolError):
        _send(_ctx(game_master, club), session, hero, _split(hoard, hero, 101))
    assert not TableUpdate.objects.exists()


def test_guest_gm_cannot_share_to_own_character(club, session, hoard, player):
    SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    mine = Character.objects.create(
        club=club, owner=Membership.objects.get(user=player, club=club), name="Mine"
    )
    with pytest.raises(ToolError, match="your own character"):
        _send(_ctx(player, club), session, mine, _split(hoard, mine, 10))
    assert not TableUpdate.objects.exists()


@pytest.mark.story("U2384")
def test_propose_map_credit(game_master, club, session, hero, other_club):
    tile = Tile.objects.create(map=HexMap.objects.create(club=club, name="Map"), q=1, r=1)
    den = Location.objects.create(tile=tile, name="Wolf Den")
    other = Tile.objects.create(map=HexMap.objects.create(club=other_club, name="Other"), q=1, r=1)
    foreign = Location.objects.create(tile=other, name="Keep")
    ctx = _ctx(game_master, club)
    with pytest.raises(ToolError, match="not a location of this club"):
        _send(ctx, session, hero, [], locations=[foreign.pk])
    with pytest.raises(ToolError, match="credit_kind"):
        _send(ctx, session, hero, [], locations=[den.pk], credit_kind="visited")
    out = _send(ctx, session, hero, [], locations=[den.pk, den.pk], credit_kind="explored")
    assert out["payload"]["locations"] == [den.pk]
    assert out["payload"]["credit_kind"] == "explored"
    assert not den.credits.exists()
