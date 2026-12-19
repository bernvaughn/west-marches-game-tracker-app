"""Tests for the read-only get_play_copy agent tool."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.mcp.tools_describe import TOPICS
from agent_access.tokens import create_token
from play_tracker.tests import factories
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


def err(mcp, secret, **args):
    status, result = mcp(secret, "get_play_copy", **args)
    assert status == 200 and result.get("isError"), result
    return result["content"][0]["text"]


def secret_for(user, club):
    return create_token(user, club, "Agent")[1]


@pytest.fixture
def owner(club, game_master):
    """The GM owns the characters; only GMs can open an agent connection."""
    return Membership.objects.get(user=game_master, club=club)


@pytest.fixture
def wiz(club, owner):
    char = factories.wizard(club, owner)
    factories.feature_with_uses(char, "long", count=3)
    return char


@pytest.mark.story("A106")
def test_owner_reads_newest_copy(mcp, club, game_master, wiz):
    factories.make_play_copy(wiz)
    newest = factories.make_play_copy(wiz, name="Newest")
    box = newest.snapshot["boxes"][0]
    newest.state["spent"] = {box["key"]: 1}
    newest.notes = "Watch the ogre"
    newest.conditions = ["Prone"]
    newest.save()
    data = sc(mcp, secret_for(game_master, club), "get_play_copy", character_id=wiz.pk)
    assert data["id"] == newest.pk
    assert data["display_name"] == "Newest"
    assert data["snapshot"] == newest.snapshot
    assert data["state"]["spent"] == {box["key"]: 1}
    row = next(b for b in data["boxes"] if b["key"] == box["key"])
    assert (row["count"], row["spent"], row["left"]) == (box["count"], 1, box["count"] - 1)
    assert len(data["boxes"]) == len(newest.snapshot["boxes"])
    assert data["notes"] == "Watch the ogre"
    assert data["conditions"] == ["Prone"]
    assert data["read_only"] is False


@pytest.mark.story("A106")
def test_by_id_and_other_copies(mcp, club, game_master, wiz):
    now = timezone.now()
    old = factories.make_play_copy(wiz)
    mid = factories.make_play_copy(wiz)
    new = factories.make_play_copy(wiz)
    for copy, days in ((old, 3), (mid, 2), (new, 1)):
        copy.started_at = now - timedelta(days=days)
        copy.save()
    data = sc(
        mcp,
        secret_for(game_master, club),
        "get_play_copy",
        character_id=wiz.pk,
        play_copy_id=mid.pk,
    )
    assert data["id"] == mid.pk
    assert [o["id"] for o in data["other_copies"]] == [new.pk, old.pk]


@pytest.mark.story("A106")
def test_other_gm_and_site_admin_can_read(mcp, club, wiz, site_admin):
    other_gm = User.objects.create_user("gm2@example.com", password="pw", display_name="G2")
    Membership.objects.create(user=other_gm, club=club, is_game_master=True, is_club_admin=True)
    copy = factories.make_play_copy(wiz)
    for user in (other_gm, site_admin):
        data = sc(mcp, secret_for(user, club), "get_play_copy", character_id=wiz.pk)
        assert data["id"] == copy.pk


@pytest.mark.story("A106")
def test_every_failure_gives_the_same_error(
    mcp, club, other_club, game_master, wiz, owner, monkeypatch
):
    copy = factories.make_play_copy(wiz)
    gone = factories.make_play_copy(wiz)
    gone.soft_delete()
    other_char = Character.objects.create(club=club, owner=owner, name="Other")
    other_copy = factories.make_play_copy(other_char)
    empty = Character.objects.create(club=club, owner=owner, name="Empty")
    foreign_owner = Membership.objects.create(
        user=User.objects.create_user("f@example.com", password="pw", display_name="F"),
        club=other_club,
    )
    foreign = Character.objects.create(club=other_club, owner=foreign_owner, name="F")
    factories.make_play_copy(foreign)
    mine = secret_for(game_master, club)
    texts = {
        err(mcp, mine, character_id=999999),
        err(mcp, mine, character_id=foreign.pk),
        err(mcp, mine, character_id=wiz.pk, play_copy_id=gone.pk),
        err(mcp, mine, character_id=wiz.pk, play_copy_id=other_copy.pk),
        err(mcp, mine, character_id=empty.pk),
        err(mcp, mine, character_id=wiz.pk, play_copy_id=999999),
    }
    monkeypatch.setattr("agent_access.mcp.tools_play_copies.can_view_inventory", lambda u, c: False)
    texts.add(err(mcp, mine, character_id=wiz.pk))
    assert len(texts) == 1
    assert "No play copy" in texts.pop()
    assert copy.pk


@pytest.mark.story("A106")
def test_deleted_copies_are_skipped(mcp, club, game_master, wiz):
    keep = factories.make_play_copy(wiz)
    gone = factories.make_play_copy(wiz)
    gone.soft_delete()
    data = sc(mcp, secret_for(game_master, club), "get_play_copy", character_id=wiz.pk)
    assert data["id"] == keep.pk
    assert data["other_copies"] == []


@pytest.mark.story("A106")
def test_read_only_flag_for_dead_character(mcp, club, game_master, wiz):
    factories.make_play_copy(wiz)
    wiz.died_on = timezone.localdate()
    wiz.save()
    data = sc(mcp, secret_for(game_master, club), "get_play_copy", character_id=wiz.pk)
    assert data["read_only"] is True


@pytest.mark.story("A106")
def test_tool_is_read_only_and_alone(mcp_raw, gm_connection):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    tools = {t["name"]: t for t in mcp_raw(gm_connection[1], body).json()["result"]["tools"]}
    assert tools["get_play_copy"]["annotations"]["readOnlyHint"] is True
    assert [n for n in tools if "play_copy" in n] == ["get_play_copy"]


@pytest.mark.story("A106")
def test_listed_in_characters_topic():
    assert "get_play_copy" in TOPICS["characters"][2]
