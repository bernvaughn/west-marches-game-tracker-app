"""A101: agents read and propose item armor data and read the worn marks."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.previews import _item_from_fields
from agent_access.services import changes
from agent_access.summary import change_summary
from agent_access.tokens import create_token
from character_ac.models import CharacterAc
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from items import armor
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("A101")]


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("armor-agent@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def conn(admin_token):
    return admin_token[0]


@pytest.fixture
def secret(admin_token):
    return admin_token[1]


def _approved(conn, kind, raw):
    change, _ = changes.propose(conn, kind, raw)
    return changes.approve(change, conn.user)


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _call(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


def test_create_saves_armor_fields(conn, club):
    change = _approved(
        conn, "item_create", {"name": "Hide", "armor_base_ac": 13, "armor_dex": "max2"}
    )
    item = Item.objects.get(pk=change.applied["item_id"])
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (13, "max2", None)


def test_create_takes_dex_label(conn):
    change = _approved(
        conn,
        "item_create",
        {"name": "Hide", "armor_base_ac": "13", "armor_dex": "Dexterity, at most 2 (medium)"},
    )
    assert Item.objects.get(pk=change.applied["item_id"]).armor_dex == "max2"


def test_update_dex_without_base_is_refused_like_the_form(club):
    Item.objects.create(club=club, name="Plain")
    errors = _errors(club, "item_update", {"name": "Plain", "armor_dex": "max2"})
    assert errors["armor_dex"] == armor.armor_errors(None, "max2", None)["armor_dex"]


def test_bad_values_are_refused(club):
    assert "ac_bonus" in _errors(club, "item_create", {"name": "A", "ac_bonus": 0})
    errors = _errors(club, "item_create", {"name": "A", "armor_base_ac": 31, "armor_dex": "full"})
    assert "armor_base_ac" in errors
    assert "armor_base_ac" in _errors(club, "item_create", {"name": "A", "armor_base_ac": "x"})
    assert "armor_dex" in _errors(
        club, "item_create", {"name": "A", "armor_base_ac": 12, "armor_dex": "bogus"}
    )


def test_update_sets_and_clears(conn, club):
    make_armor(club, "Hide", 12, "max2", 1)
    _approved(conn, "item_update", {"name": "Hide", "armor_base_ac": 14})
    item = Item.objects.get(name="Hide")
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (14, "max2", 1)
    _approved(
        conn,
        "item_update",
        {"name": "Hide", "armor_base_ac": "", "armor_dex": "", "ac_bonus": ""},
    )
    item.refresh_from_db()
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (None, "", None)


def test_update_undo_restores_armor(conn, club):
    make_armor(club, "Hide", 12, "max2")
    change = _approved(conn, "item_update", {"name": "Hide", "armor_base_ac": 15})
    changes.undo(change, conn.user)
    assert Item.objects.get(name="Hide").armor_base_ac == 12


def test_create_undo_with_old_snapshot(conn):
    change = _approved(conn, "item_create", {"name": "Old"})
    for key in ("armor_base_ac", "armor_dex", "ac_bonus"):
        change.applied["fields"].pop(key)
    change.save()
    changes.undo(change, conn.user)
    assert not Item.objects.filter(name="Old").exists()


def test_diff_summary_and_preview_show_words(conn, club):
    change, _ = changes.propose(
        conn, "item_create", {"name": "Hide", "armor_base_ac": 13, "armor_dex": "max2"}
    )
    rows = {r.label: r for r in get_kind("item_create").diff(change)}
    assert rows["AC"].after == "AC 13 + Dex (max 2)"
    assert change_summary(change) == "Hide (AC 13 + Dex (max 2))"
    item = _item_from_fields({"armor_base_ac": 13, "armor_dex": "max2"})
    assert armor.describe(item) == "AC 13 + Dex (max 2)"

    make_shield(club, "Buckler", 1)
    upd, _ = changes.propose(conn, "item_update", {"name": "Buckler", "ac_bonus": 2})
    rows = {r.label: r for r in get_kind("item_update").diff(upd)}
    assert rows["AC"].before == "AC bonus +1"
    assert rows["AC"].after == "AC bonus +2"
    assert change_summary(upd) == "Buckler: AC → AC bonus +2"


def test_get_item_and_search_items_return_armor(mcp, secret, club):
    item = make_armor(club, "Hide", 12, "max2", 1)
    data = _call(mcp, secret, "get_item", item_id=item.pk)
    assert (data["armor_base_ac"], data["armor_dex"], data["ac_bonus"]) == (12, "max2", 1)
    assert data["armor"] == "AC 12 + Dex (max 2), +1 magic"
    row = _call(mcp, secret, "search_items", query="Hide")["items"][0]
    assert row["armor_base_ac"] == 12 and row["armor"] == data["armor"]
    compact = _call(mcp, secret, "search_items", query="Hide", compact=True)["items"][0]
    assert "armor_base_ac" not in compact


def test_propose_item_tool(mcp, secret):
    res = _call(mcp, secret, "propose_item", name="Hide", armor_base_ac=13, armor_dex="max2")
    assert res["proposed_change_id"]


def test_get_character_worn_and_detail(mcp, secret, club, character):
    mail = make_armor(club, "Chain mail", 16, "none")
    shield = make_shield(club)
    give(character, mail)
    mark(character, mail, "armor")
    mark(character, shield, "shield")
    set_method(character, CharacterAc.Method.WORKED)
    build = _call(mcp, secret, "get_character", character_id=character.pk)["build"]
    assert build["ac_method"] == "worked"
    worn = {w["item_name"]: w for w in build["worn"]}
    assert worn["Chain mail"]["counts"] is True and worn["Chain mail"]["role"] == "armor"
    assert worn["Shield"]["counts"] is False
    ac = next(n for n in build["sheet_numbers"] if n["target"] == "ac")
    assert "detail" in ac["base"]


def test_get_character_worn_has_no_n_plus_one(mcp, secret, club, character):
    first = make_armor(club, "A1", 12, "full")
    mark(character, first, "armor")
    with CaptureQueriesContext(connection) as one:
        _call(mcp, secret, "get_character", character_id=character.pk)
    for n in range(2):
        bonus = make_shield(club, f"S{n}", 1)
        mark(character, bonus, "bonus")
    with CaptureQueriesContext(connection) as three:
        _call(mcp, secret, "get_character", character_id=character.pk)
    assert len(three) == len(one)
