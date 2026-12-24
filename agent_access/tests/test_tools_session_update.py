"""U995: an agent proposes a table's whole update."""

import pytest
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.mcp.tools_session_update import (
    SessionCharacterLine,
    propose_session_update,
    withdraw_session_update,
)
from agent_access.mcp.tools_sessions import get_session
from agent_access.tokens import create_token
from items.models import Item
from ledger.models import LedgerEntry
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionAward,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.tables import default_table
from player_characters.models import Character

pytestmark = [pytest.mark.story("U995"), pytest.mark.django_db]


def _ctx(user, club):
    conn = create_token(user, club, "Agent")[0]
    return AgentContext(connection=conn, user=user, club=club)


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Crypt", starts_at=timezone.now())


@pytest.fixture
def gm_ctx(game_master, club):
    return _ctx(game_master, club)


@pytest.fixture
def hero(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Hero")


def _propose(ctx, session, hero, key="k1", **kw):
    kw.setdefault("played", [hero.pk])
    kw.setdefault("characters", [{"character_id": hero.pk, "xp": 10}])
    kw.setdefault("recap", "We won.")
    kw["characters"] = [SessionCharacterLine(**c) for c in kw["characters"]]
    return propose_session_update(ctx, None, session.pk, key, **kw)


def test_gm_proposes_for_default_table_and_writes_nothing_else(gm_ctx, session, hero):
    counts = lambda: (  # noqa: E731
        SessionAttendance.objects.count(),
        SessionAward.objects.count(),
        SessionWrapup.objects.count(),
        LedgerEntry.objects.count(),
    )
    before = counts()
    out = _propose(gm_ctx, session, hero)
    assert out["created"] is True and out["state"] == "waiting"
    assert out["status"] == "pending" and out["review_url"].endswith(
        f"/sessions/{session.pk}/table-updates/{out['update_id']}/"
    )
    update = TableUpdate.objects.get()
    assert update.source == "agent" and update.connection == gm_ctx.connection
    assert counts() == before
    session.refresh_from_db()
    assert session.recap == "" and default_table(session).recap == ""


def test_own_table_is_used_without_table_id(gm_ctx, session, hero, game_master):
    mine = SessionTable.objects.create(session=session, gm=game_master)
    out = _propose(gm_ctx, session, hero)
    assert out["table_id"] == mine.pk


def test_repeat_key_returns_first(gm_ctx, session, hero):
    first = _propose(gm_ctx, session, hero)
    again = _propose(gm_ctx, session, hero, recap="Different")
    assert again["created"] is False and again["update_id"] == first["update_id"]
    assert TableUpdate.objects.count() == 1


def test_second_pending_is_refused(gm_ctx, session, hero):
    first = _propose(gm_ctx, session, hero)
    with pytest.raises(ToolError, match=f"id {first['update_id']}"):
        _propose(gm_ctx, session, hero, key="k2")


def test_access_refusals(gm_ctx, session, hero, club, other_club, player, other_player):
    other_gm = User.objects.create_user("gm2@example.com", password="pw", display_name="GM2")
    Membership.objects.create(user=other_gm, club=club, is_game_master=True)
    table = SessionTable.objects.create(session=session, gm=other_player)
    with pytest.raises(ToolError, match="cannot run"):
        _propose(_ctx(player, club), session, hero)
    other_gm_ctx = _ctx(other_gm, club)
    with pytest.raises(ToolError, match="cannot run"):
        _propose(other_gm_ctx, session, hero, table_id=table.pk)
    other = PlaySession.objects.create(club=club, title="B", starts_at=timezone.now())
    foreign_table = default_table(other)
    with pytest.raises(ToolError, match="No table"):
        _propose(gm_ctx, session, hero, table_id=foreign_table.pk)
    far = PlaySession.objects.create(club=other_club, title="F", starts_at=timezone.now())
    with pytest.raises(ToolError, match="No session"):
        _propose(gm_ctx, far, hero)


def test_done_table_is_refused(gm_ctx, session, hero, game_master):
    table = default_table(session)
    SessionWrapup.objects.create(session=session, table=table, created_by=game_master)
    with pytest.raises(ToolError, match="wrapped up"):
        _propose(gm_ctx, session, hero)


def test_bad_payload_makes_no_row(gm_ctx, session, hero):
    with pytest.raises(ToolError, match="not in played"):
        _propose(gm_ctx, session, hero, played=[])
    with pytest.raises(ToolError, match="not an item"):
        _propose(
            gm_ctx,
            session,
            hero,
            characters=[{"character_id": hero.pk, "items": [{"item_id": 999999}]}],
        )
    retired = Item.objects.create(club=hero.club, name="Old", value_cp=1, retired=True)
    with pytest.raises(ToolError, match="not an item"):
        _propose(
            gm_ctx,
            session,
            hero,
            key="k2",
            characters=[{"character_id": hero.pk, "items": [{"item_id": retired.pk}]}],
        )
    assert TableUpdate.objects.count() == 0


def test_guest_gm(club, session, hero, player, other_player):
    table = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    ctx = _ctx(player, club)
    mine = Character.objects.create(
        club=club, owner=Membership.objects.get(user=player, club=club), name="Mine"
    )
    with pytest.raises(ToolError, match="your own character"):
        _propose(
            ctx,
            session,
            mine,
            characters=[{"character_id": mine.pk, "xp": 5}],
            table_id=table.pk,
        )
    out = _propose(
        ctx,
        session,
        mine,
        key="k2",
        characters=[],
        table_id=table.pk,
    )
    assert out["needs_real_gm"] is True


def test_get_session_tables(gm_ctx, session, hero):
    default = default_table(session)
    default.recap = "Table recap"
    default.save()
    SessionAttendance.objects.create(session=session, character=hero, played=True)
    first = _propose(gm_ctx, session, hero)
    data = get_session(gm_ctx, session.pk)
    assert data["recap"] == ""
    row = data["tables"][0]
    assert row["is_default"] and row["state"] == "waiting" and row["recap"] == "Table recap"
    assert row["pending_update_id"] == first["update_id"]
    assert row["characters"] == [{"character_id": hero.pk, "character_name": "Hero"}]


def test_registered_and_described(call, gm_connection, gm_ctx, session, hero):
    secret = gm_connection[1]
    err, res = call(
        secret,
        "propose_session_update",
        session_id=session.pk,
        idempotency_key="live",
        played=[hero.pk],
    )
    assert not err, res
    assert res["structuredContent"]["created"] is True
    text = str(describe_mcp(gm_ctx, tool="propose_session_update"))
    assert "propose_session_update" in text


@pytest.mark.story("U995")
def test_dead_and_retired_characters_are_refused(gm_ctx, session, hero):
    hero.died_on = timezone.now().date()
    hero.save()
    with pytest.raises(ToolError, match=r"Hero \(\d+\) is dead, so they cannot be in played"):
        _propose(gm_ctx, session, hero)
    hero.died_on = None
    hero.archived_at = timezone.now()
    hero.save()
    with pytest.raises(ToolError, match=r"Hero \(\d+\) is retired, so they cannot be in played"):
        _propose(gm_ctx, session, hero, key="k2")
    assert TableUpdate.objects.count() == 0


@pytest.mark.story("U995")
def test_unknown_keys_are_refused_with_allowed_keys(gm_ctx, session, hero):
    with pytest.raises(ToolError) as exc:
        _propose(gm_ctx, session, hero, characters=[{"character_id": hero.pk, "exp": 1, "gold": 2}])
    assert "unknown keys exp, gold" in str(exc.value)
    assert "character_id, xp, points, coins_cp, items" in str(exc.value)
    line = {"character_id": hero.pk, "items": [{"item_id": 1, "qty": 2}]}
    with pytest.raises(ToolError) as exc:
        _propose(gm_ctx, session, hero, characters=[line])
    assert "unknown keys qty" in str(exc.value) and "item_id, quantity" in str(exc.value)
    assert TableUpdate.objects.count() == 0


@pytest.mark.story("U995")
def test_future_and_cancelled_sessions_are_refused(gm_ctx, session, hero):
    session.starts_at = timezone.now() + timezone.timedelta(days=3)
    session.save()
    with pytest.raises(ToolError, match="has not started yet"):
        _propose(gm_ctx, session, hero)
    session.starts_at = timezone.now()
    session.cancelled = True
    session.save()
    with pytest.raises(ToolError, match="cancelled"):
        _propose(gm_ctx, session, hero)


@pytest.mark.story("U995")
def test_review_url_opens_for_the_gm(client, gm_ctx, game_master, session, hero):
    out = _propose(gm_ctx, session, hero)
    client.force_login(game_master)
    assert client.get(out["review_url"]).status_code == 200
    assert out["note"] == ""


@pytest.mark.story("U995")
def test_describe_lists_line_keys(gm_ctx):
    out = describe_mcp(gm_ctx, tool="propose_session_update")
    tool = out["tool"]
    field = next(f for f in tool["fields"] if f["name"] == "characters")
    names = {f["name"]: f for f in field["items_fields"]}
    assert set(names) == {"character_id", "xp", "points", "coins_cp", "items"}
    assert names["xp"]["type"] == "integer" and names["character_id"]["required"] is True
    assert names["xp"]["description"]
    inner = {f["name"]: f["type"] for f in names["items"]["items_fields"]}
    assert inner == {"item_id": "integer", "quantity": "integer"}


def _other_ctx(game_master, club):
    return _ctx(game_master, club)


def test_replace_own_pending_keeps_the_update_id(gm_ctx, session, hero):
    first = _propose(gm_ctx, session, hero)
    again = _propose(
        gm_ctx,
        session,
        hero,
        key="k2",
        replace=True,
        characters=[{"character_id": hero.pk, "xp": 99}],
        recap="New",
    )
    assert again["update_id"] == first["update_id"] and again["replaced"] is True
    assert again["created"] is False
    update = TableUpdate.objects.get()
    assert update.payload["recap"] == "New" and update.idempotency_key == "k2"
    assert update.payload["characters"][0]["xp"] == 99


def test_replace_without_pending_creates(gm_ctx, session, hero):
    result = _propose(gm_ctx, session, hero, replace=True)
    assert result["created"] is True and "replaced" not in result


def test_pending_refusal_mentions_replace(gm_ctx, session, hero):
    _propose(gm_ctx, session, hero)
    with pytest.raises(ToolError, match="replace true"):
        _propose(gm_ctx, session, hero, key="k2")


def test_other_connection_cannot_replace_or_withdraw(gm_ctx, session, hero, game_master, club):
    first = _propose(gm_ctx, session, hero)
    other = _other_ctx(game_master, club)
    with pytest.raises(ToolError, match="sent by someone else"):
        _propose(other, session, hero, key="x", replace=True, recap="Hijack")
    with pytest.raises(ToolError, match="No pending update"):
        withdraw_session_update(other, None, first["update_id"])
    update = TableUpdate.objects.get()
    assert update.status == "pending" and update.payload["recap"] == "We won."


def test_withdraw_own_pending_then_send_again(gm_ctx, session, hero):
    first = _propose(gm_ctx, session, hero)
    result = withdraw_session_update(gm_ctx, None, first["update_id"])
    assert result["status"] == "withdrawn"
    update = TableUpdate.objects.get()
    assert update.status == "withdrawn" and update.decided_at is not None
    with pytest.raises(ToolError, match="No pending update"):
        withdraw_session_update(gm_ctx, None, first["update_id"])
    assert _propose(gm_ctx, session, hero, key="k2")["created"] is True


def test_decided_update_cannot_be_withdrawn(gm_ctx, session, hero):
    first = _propose(gm_ctx, session, hero)
    TableUpdate.objects.update(status="rejected")
    with pytest.raises(ToolError, match="No pending update"):
        withdraw_session_update(gm_ctx, None, first["update_id"])


def test_sent_back_update_can_be_sent_again(gm_ctx, session, hero):
    _propose(gm_ctx, session, hero)
    TableUpdate.objects.update(status="returned", note="Fix the xp.")
    again = _propose(gm_ctx, session, hero, key="k2")
    assert again["created"] is True and TableUpdate.objects.count() == 2


def test_unknown_top_level_argument_is_refused(call, gm_connection, session, hero):
    secret = gm_connection[1]
    err, res = call(
        secret,
        "propose_session_update",
        session_id=session.pk,
        idempotency_key="k",
        played=[hero.pk],
        loot="x",
    )
    text = res["content"][0]["text"]
    assert err
    assert "loot" in text
    assert "session_id, idempotency_key, played, characters, recap, table_id, replace" in text
    assert "mcp_ctx" not in text
    assert TableUpdate.objects.count() == 0


def test_unknown_argument_on_replace_leaves_pending_update(
    call, gm_connection, gm_ctx, session, hero
):
    secret = gm_connection[1]
    first = _propose(gm_ctx, session, hero, key="one")
    assert first["created"] is True
    err, res = call(
        secret,
        "propose_session_update",
        session_id=session.pk,
        idempotency_key="two",
        played=[hero.pk],
        replace=True,
        bogus=1,
    )
    assert err and "bogus" in res["content"][0]["text"]
    update = TableUpdate.objects.get()
    assert update.idempotency_key == "one"


def test_unknown_argument_on_withdraw_leaves_update_pending(
    call, gm_connection, gm_ctx, session, hero
):
    secret = gm_connection[1]
    first = _propose(gm_ctx, session, hero)
    err, res = call(secret, "withdraw_session_update", update_id=first["update_id"], why="x")
    text = res["content"][0]["text"]
    assert err and "why" in text and "update_id" in text
    assert TableUpdate.objects.get().status == TableUpdate.Status.PENDING
