"""U1004: a guest GM's agent files their table's update."""

import json

import pytest
from django.test import RequestFactory
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.mcp.server import GUEST_TOOLS
from agent_access.oauth.forms import ConsentForm
from agent_access.oauth.permissions import ClubAdminOrGameMasterDCRPermission
from agent_access.tokens import create_token
from ledger.models import LedgerEntry
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.table_access import can_finalize_table
from player_characters.models import Character

pytestmark = [pytest.mark.story("U1004"), pytest.mark.django_db]

H = {"HTTP_HOST": "testserver"}


@pytest.fixture
def guest(club):
    user = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Crypt", starts_at=timezone.now())


@pytest.fixture
def table(session, guest):
    return SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True)


@pytest.fixture
def secret(guest, club, table):
    return create_token(guest, club, "Guest agent")[1]


@pytest.fixture
def hero(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Hero")


def _rpc(mcp_raw, secret, method, params):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return mcp_raw(secret, body, headers=H)


def _text(result):
    return " ".join(c.get("text", "") for c in result.get("content", []))


def _propose_args(session, hero, **kw):
    return {
        "session_id": session.pk,
        "idempotency_key": "k1",
        "played": [hero.pk],
        "characters": [{"character_id": hero.pk, "xp": 10}],
        "recap": "We won.",
        **kw,
    }


def test_guest_can_whoami_and_other_tools_refuse(call, secret):
    assert call(secret, "whoami")[0] is False
    is_error, result = call(secret, "list_characters")
    assert is_error and "guest GM's connection can only use" in _text(result)


def test_other_session_and_other_table_refuse(call, secret, club, session, table, hero):
    other = PlaySession.objects.create(club=club, title="B", starts_at=timezone.now())
    is_error, result = call(secret, "get_session", session_id=other.pk)
    assert is_error and "session of their own table" in _text(result)
    assert call(secret, "get_session", session_id=session.pk)[0] is False
    foreign = SessionTable.objects.create(session=other)
    is_error, result = call(
        secret, "propose_session_update", **_propose_args(session, hero, table_id=foreign.pk)
    )
    assert is_error and "only propose an update for their own table" in _text(result)


def test_describe_mcp_lists_only_allowed_tools(mcp_raw, secret):
    response = _rpc(
        mcp_raw, secret, "tools/call", {"name": "describe_mcp", "arguments": {}}
    ).json()["result"]
    index = json.loads(_text(response))
    names = {n for topic in index["topics"] for n in topic["tools"]}
    assert names and names <= GUEST_TOOLS


def test_plain_player_is_refused(mcp_raw, player, club, session):
    secret = create_token(player, club, "Player agent")[1]
    assert _rpc(mcp_raw, secret, "tools/list", {}).status_code == 401


def test_done_table_stops_the_connection(mcp_raw, secret, table, session, guest):
    SessionWrapup.objects.create(session=session, table=table, created_by=guest)
    assert _rpc(mcp_raw, secret, "tools/list", {}).status_code == 401


def test_removed_guest_stops_the_connection(mcp_raw, secret, table, game_master):
    table.gm = game_master
    table.gm_is_guest = False
    table.save()
    assert _rpc(mcp_raw, secret, "tools/list", {}).status_code == 401


def test_guest_update_needs_a_real_gm(call, secret, session, table, hero, guest, game_master):
    counts = lambda: (  # noqa: E731
        LedgerEntry.objects.count(),
        SessionAttendance.objects.count(),
        SessionWrapup.objects.count(),
    )
    before = counts()
    is_error, result = call(secret, "propose_session_update", **_propose_args(session, hero))
    assert not is_error
    assert result["structuredContent"]["needs_real_gm"] is True
    update = TableUpdate.objects.get()
    assert update.status == "pending" and update.table == table
    assert can_finalize_table(guest, table) is False
    assert can_finalize_table(game_master, table) is True
    assert counts() == before


def test_oauth_club_choice_and_dcr_permission(guest, player, club, table):
    assert list(ConsentForm(user=guest).fields["club"].queryset) == [club]
    assert list(ConsentForm(user=player).fields["club"].queryset) == []
    permission = ClubAdminOrGameMasterDCRPermission()

    def allowed(user):
        request = RequestFactory().post("/o/register/", HTTP_AUTHORIZATION="Bearer x")
        request.user = user
        return permission.has_permission(request)

    assert allowed(guest) is True
    assert allowed(player) is False


def test_gm_connection_keeps_every_tool(call, game_master, club):
    secret = create_token(game_master, club, "GM agent")[1]
    assert call(secret, "list_characters")[0] is False


def test_guest_connection_can_withdraw_its_own_update(call, secret, session, hero):
    _, result = call(secret, "propose_session_update", **_propose_args(session, hero))
    update_id = result["structuredContent"]["update_id"]
    is_error, result = call(secret, "withdraw_session_update", update_id=update_id)
    assert not is_error
    assert TableUpdate.objects.get().status == "withdrawn"
