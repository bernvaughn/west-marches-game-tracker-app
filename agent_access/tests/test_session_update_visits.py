"""The agent tool `propose_session_update` carries `visited_tiles`."""

import pytest
from django.utils import timezone

from accounts.models import Membership
from agent_access.mcp.server import ToolError
from agent_access.mcp.tools_session_update import VisitedTile, propose_session_update
from agent_access.tests.test_tools_session_update import _ctx
from map.models import HexMap, TileVisit
from play_sessions.models import PlaySession, SessionAttendance, TableUpdate
from play_sessions.table_updates import approve_update, payload_to_wrapup_data
from play_sessions.tables import default_table
from player_characters.models import Character

pytestmark = [pytest.mark.story("STORYID"), pytest.mark.django_db]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Crypt", starts_at=timezone.now())


@pytest.fixture
def hero(club, player, session):
    owner = Membership.objects.get(user=player, club=club)
    char = Character.objects.create(club=club, owner=owner, name="Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, table=default_table(session)
    )
    return char


@pytest.fixture
def hex_map(club):
    return HexMap.objects.create(club=club, name="Wilds")


def _send(ctx, session, hero, tiles):
    return propose_session_update(
        ctx, None, session.pk, "k1", played=[hero.pk], visited_tiles=tiles
    )


def test_tiles_are_stored_and_visits_wait_for_the_gm(game_master, club, session, hero, hex_map):
    ctx = _ctx(game_master, club)
    out = _send(ctx, session, hero, [VisitedTile(map_id=hex_map.pk, q=1, r=2)])
    assert out["payload"]["visited_tiles"] == [{"map_id": hex_map.pk, "q": 1, "r": 2}]
    assert not TileVisit.objects.exists()
    update = TableUpdate.objects.get(pk=out["update_id"])
    approve_update(update, game_master, payload_to_wrapup_data(update.payload, update.table))
    assert TileVisit.objects.filter(map=hex_map, q=1, r=2, character=hero).exists()


def test_bad_map_is_refused(game_master, club, session, hero, other_club):
    foreign = HexMap.objects.create(club=other_club, name="Far")
    with pytest.raises(ToolError, match="not a map of this club"):
        _send(_ctx(game_master, club), session, hero, [VisitedTile(map_id=foreign.pk, q=0, r=0)])


def test_map_off_is_refused(game_master, club, session, hero, hex_map, club_features_off):
    club_features_off(club, "map")
    with pytest.raises(ToolError, match="map is off"):
        _send(_ctx(game_master, club), session, hero, [VisitedTile(map_id=hex_map.pk, q=0, r=0)])
