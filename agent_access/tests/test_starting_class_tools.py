"""Tests for the starting class entry MCP tools (A43, A44)."""

from types import SimpleNamespace

import pytest

from accounts.models import Membership, User
from agent_access.mcp.tools_starting_class import (
    propose_starting_class_entry,
    propose_starting_class_entry_remove,
)
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.tokens import create_token
from starting_equipment.models import StartingEquipmentClassEntry, StartingEquipmentClassLine

pytestmark = pytest.mark.django_db

ENTRY = "starting_class_entry"
REMOVE = "starting_class_entry_remove"


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP")
    return secret


@pytest.fixture
def se_admin(se_club):
    user = User.objects.create_user("se-admin@example.com", password="pw", display_name="SE Admin")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


def _args(se_item_sword=None, **kwargs):
    args = {
        "class_name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "coins_cp": 500,
    }
    if se_item_sword is not None and "lines" not in kwargs:
        args["lines"] = [{"item_id": se_item_sword.pk, "quantity": 1}]
    args.update(kwargs)
    return args


def _make_entry(template, class_option, min_level=1, max_level=5, coins_cp=500, lines=None):
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=class_option,
        min_level=min_level,
        max_level=max_level,
        coins_cp=coins_cp,
    )
    for line in lines or []:
        StartingEquipmentClassLine.objects.create(
            class_entry=entry,
            item_id=line["item_id"],
            quantity=line.get("quantity", 1),
            is_choice=bool(line.get("choice_group")),
            choice_group=line.get("choice_group", ""),
        )
    return entry


# --- happy path ---------------------------------------------------------------


def test_propose_tool_happy_path_via_mcp(
    se_club, se_secret, se_active_template, se_item_sword, se_admin, call
):
    err, result = call(se_secret, "propose_starting_class_entry", **_args(se_item_sword))
    assert not err
    content = result["structuredContent"]
    assert content["created"] is True
    assert content["kind"] == ENTRY
    assert content["status"] == "pending"
    assert content["payload"]["class_name"] == "Fighter"
    assert content["payload"]["template_id"] == se_active_template.pk
    assert content["payload"]["entry_id"] is None
    assert content["review_url"]

    change = ProposedChange.objects.get(pk=content["proposed_change_id"])
    changes_service.approve(change, se_admin)
    entry = StartingEquipmentClassEntry.objects.get(
        template=se_active_template, min_level=1, max_level=5
    )
    assert entry.coins_cp == 500
    assert entry.lines.count() == 1


def test_propose_tool_replaces_matched_entry(
    se_club, se_secret, se_active_template, se_class_fighter, se_item_sword, se_item_armor, call
):
    entry = _make_entry(se_active_template, se_class_fighter, lines=[{"item_id": se_item_sword.pk}])
    err, result = call(
        se_secret,
        "propose_starting_class_entry",
        **_args(se_item_armor, entry_id=entry.pk, coins_cp=900),
    )
    assert not err
    payload = result["structuredContent"]["payload"]
    assert payload["entry_id"] == entry.pk
    assert payload["coins_cp"] == 900


def test_propose_tool_error_text_for_unknown_class(
    se_club, se_secret, se_active_template, se_item_sword, call
):
    err, result = call(
        se_secret,
        "propose_starting_class_entry",
        **_args(se_item_sword, class_name="Dragon Knight"),
    )
    assert err
    assert 'no active class "Dragon Knight"' in result["content"][0]["text"]


def test_propose_tool_error_for_bad_range(
    se_club, se_secret, se_active_template, se_item_sword, call
):
    err, result = call(
        se_secret, "propose_starting_class_entry", **_args(se_item_sword, min_level=9, max_level=2)
    )
    assert err
    assert "at most max_level" in result["content"][0]["text"]


def test_propose_tool_error_for_overlap(
    se_club, se_secret, se_active_template, se_class_fighter, se_item_sword, call
):
    _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    err, result = call(
        se_secret,
        "propose_starting_class_entry",
        **_args(se_item_sword, min_level=3, max_level=8),
    )
    assert err
    text = result["content"][0]["text"]
    assert "levels 3-8" in text
    assert "levels 1-5" in text


# --- idempotency, cap, limits ---------------------------------------------------


def test_idempotency_key_replays(se_club, se_secret, se_active_template, se_item_sword, call):
    args = _args(se_item_sword, idempotency_key="class-1")
    err, first = call(se_secret, "propose_starting_class_entry", **args)
    assert not err
    assert first["structuredContent"]["created"] is True
    err, second = call(se_secret, "propose_starting_class_entry", **args)
    assert not err
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["proposed_change_id"]
        == first["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.filter(kind=ENTRY).count() == 1


def test_pending_cap_refuses_21st(se_club, se_connection, se_active_template, se_item_sword, call):
    connection, secret = create_token(se_connection.user, se_club, "Cap agent")
    for i in range(20):
        ProposedChange.objects.create(
            club=se_club,
            connection=connection,
            kind=ENTRY,
            payload={"class_name": "Fighter", "min_level": 1, "max_level": 5, "i": i},
            status=ProposedChange.Status.PENDING,
        )
    err, result = call(secret, "propose_starting_class_entry", **_args(se_item_sword))
    assert err
    assert "at most 20 pending" in result["content"][0]["text"].lower()


def test_note_too_long_refused(se_club, se_secret, se_active_template, se_item_sword, call):
    err, result = call(
        se_secret,
        "propose_starting_class_entry",
        **_args(se_item_sword, note="x" * 2001),
    )
    assert err
    assert "note must be at most 2000 characters" in result["content"][0]["text"]


def test_idempotency_key_too_long_refused(
    se_club, se_secret, se_active_template, se_item_sword, call
):
    err, result = call(
        se_secret,
        "propose_starting_class_entry",
        **_args(se_item_sword, idempotency_key="k" * 201),
    )
    assert err
    assert "idempotency_key must be at most 200 characters" in result["content"][0]["text"]


def test_tool_descriptions_say_coins_are_copper():
    assert "in copper" in propose_starting_class_entry.__doc__
    assert "coins_cp" in propose_starting_class_entry.__doc__


# --- remove tool ----------------------------------------------------------------


def test_remove_tool_happy_path_via_mcp(
    se_club, se_secret, se_active_template, se_class_fighter, se_item_sword, se_admin, call
):
    entry = _make_entry(se_active_template, se_class_fighter, lines=[{"item_id": se_item_sword.pk}])
    err, result = call(
        se_secret, "propose_starting_class_entry_remove", entry_id=entry.pk, idempotency_key="rm-1"
    )
    assert not err
    content = result["structuredContent"]
    assert content["created"] is True
    assert content["kind"] == REMOVE
    assert content["payload"]["class_name"] == "Fighter"
    assert content["payload"]["template_id"] == se_active_template.pk

    err, again = call(
        se_secret, "propose_starting_class_entry_remove", entry_id=entry.pk, idempotency_key="rm-1"
    )
    assert not err
    assert again["structuredContent"]["created"] is False

    change = ProposedChange.objects.get(pk=content["proposed_change_id"])
    changes_service.approve(change, se_admin)
    assert not StartingEquipmentClassEntry.objects.filter(pk=entry.pk).exists()
    changes_service.undo(change, se_admin)
    assert StartingEquipmentClassEntry.objects.filter(template=se_active_template).exists()


def test_remove_tool_unknown_entry_error(se_club, se_secret, call):
    err, result = call(se_secret, "propose_starting_class_entry_remove", entry_id=9999)
    assert err
    assert "No class entry with id 9999 in this club" in result["content"][0]["text"]


def test_remove_tool_note_too_long(se_club, se_secret, se_class_fighter, se_active_template, call):
    entry = _make_entry(se_active_template, se_class_fighter)
    err, result = call(
        se_secret,
        "propose_starting_class_entry_remove",
        entry_id=entry.pk,
        note="y" * 2001,
    )
    assert err
    assert "note must be at most 2000 characters" in result["content"][0]["text"]


# --- direct function call ---------------------------------------------------------


def test_propose_tool_called_directly(se_club, se_connection, se_active_template, se_item_sword):
    ctx = SimpleNamespace(club=se_club, connection=se_connection)
    result = propose_starting_class_entry(
        ctx, SimpleNamespace(), **_args(se_item_sword, note="hello")
    )
    change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    assert change.kind == ENTRY
    assert change.note == "hello"
    assert change.payload["template_id"] == se_active_template.pk


def test_remove_tool_called_directly(se_club, se_connection, se_active_template, se_class_fighter):
    entry = _make_entry(se_active_template, se_class_fighter)
    ctx = SimpleNamespace(club=se_club, connection=se_connection)
    result = propose_starting_class_entry_remove(ctx, SimpleNamespace(), entry_id=entry.pk)
    change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    assert change.kind == REMOVE
    assert change.payload["entry_id"] == entry.pk
