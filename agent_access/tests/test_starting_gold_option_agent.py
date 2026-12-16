"""Agents read and set the gold-instead-of-kit amount on starting entries (A82)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services import changes as changes_service
from agent_access.services.pending_update import update_pending
from agent_access.tokens import create_token
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A82")]

CLASS = "starting_class_entry"
BG = "starting_background_entry"


@pytest.fixture
def secret(se_club, se_connection):
    return create_token(se_connection.user, se_club, "Gold MCP")[1]


@pytest.fixture
def admin(se_club):
    user = User.objects.create_user("gold-admin@example.com", password="pw", display_name="A")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


def _class_entry(template, option, item, gold=None):
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=option,
        min_level=1,
        max_level=5,
        coins_cp=500,
        gold_option_cp=gold,
    )
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=item, quantity=1)
    return entry


def _bg_entry(template, option, item, gold=None):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=option, coins_cp=100, gold_option_cp=gold
    )
    StartingEquipmentBackgroundLine.objects.create(background_entry=entry, item=item, quantity=1)
    return entry


def _class_args(item, **kwargs):
    return {
        "class_name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "coins_cp": 500,
        "lines": [{"item_id": item.pk, "quantity": 1}],
        **kwargs,
    }


def _bg_args(item, **kwargs):
    return {
        "background": "Acolyte",
        "coins_cp": 100,
        "lines": [{"item_id": item.pk, "quantity": 1}],
        **kwargs,
    }


def _approve(call, secret, admin, tool, args):
    err, result = call(secret, tool, **args)
    assert not err, result
    change = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    return changes_service.approve(change, admin)


# --- read ---------------------------------------------------------------------


def test_read_returns_gold_option_or_null(
    secret, se_active_template, se_class_fighter, se_bg_acolyte, se_item_sword, call
):
    _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=5000)
    _bg_entry(se_active_template, se_bg_acolyte, se_item_sword)
    err, result = call(secret, "list_starting_equipment")
    assert not err
    data = result["structuredContent"]
    assert data["class_entries"][0]["gold_option_cp"] == 5000
    assert data["background_entries"][0]["gold_option_cp"] is None


# --- set / keep / clear -------------------------------------------------------


def test_class_set_gold_on_new_entry(secret, admin, se_active_template, se_item_sword, call):
    change = _approve(
        call,
        secret,
        admin,
        "propose_starting_class_entry",
        _class_args(se_item_sword, gold_option_cp=5000),
    )
    assert change.status == "approved"
    entry = StartingEquipmentClassEntry.objects.get(template=se_active_template)
    assert entry.gold_option_cp == 5000


def test_background_set_gold_on_new_entry(secret, admin, se_active_template, se_item_sword, call):
    _approve(
        call,
        secret,
        admin,
        "propose_starting_background_entry",
        _bg_args(se_item_sword, gold_option_cp=7500),
    )
    entry = StartingEquipmentBackgroundEntry.objects.get(template=se_active_template)
    assert entry.gold_option_cp == 7500


def test_class_omitted_keeps_amount(
    secret, admin, se_active_template, se_class_fighter, se_item_sword, call
):
    entry = _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=1500)
    _approve(
        call,
        secret,
        admin,
        "propose_starting_class_entry",
        _class_args(se_item_sword, coins_cp=900),
    )
    entry.refresh_from_db()
    assert entry.coins_cp == 900
    assert entry.gold_option_cp == 1500


def test_background_omitted_keeps_amount(
    secret, admin, se_active_template, se_bg_acolyte, se_item_sword, call
):
    entry = _bg_entry(se_active_template, se_bg_acolyte, se_item_sword, gold=1500)
    _approve(
        call,
        secret,
        admin,
        "propose_starting_background_entry",
        _bg_args(se_item_sword, coins_cp=200),
    )
    entry.refresh_from_db()
    assert entry.coins_cp == 200
    assert entry.gold_option_cp == 1500


def test_class_null_clears_amount(
    secret, admin, se_active_template, se_class_fighter, se_item_sword, call
):
    entry = _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=1500)
    _approve(
        call,
        secret,
        admin,
        "propose_starting_class_entry",
        _class_args(se_item_sword, gold_option_cp=None),
    )
    entry.refresh_from_db()
    assert entry.gold_option_cp is None


def test_background_null_clears_amount(
    secret, admin, se_active_template, se_bg_acolyte, se_item_sword, call
):
    entry = _bg_entry(se_active_template, se_bg_acolyte, se_item_sword, gold=1500)
    _approve(
        call,
        secret,
        admin,
        "propose_starting_background_entry",
        _bg_args(se_item_sword, gold_option_cp=None),
    )
    entry.refresh_from_db()
    assert entry.gold_option_cp is None


def test_omitted_key_is_not_stored_but_null_is(secret, se_active_template, se_item_sword, call):
    err, result = call(secret, "propose_starting_class_entry", **_class_args(se_item_sword))
    assert "gold_option_cp" not in result["structuredContent"]["payload"]
    err, result = call(
        secret, "propose_starting_class_entry", **_class_args(se_item_sword, gold_option_cp=None)
    )
    assert result["structuredContent"]["payload"]["gold_option_cp"] is None


def test_pugilist_example(secret, admin, se_club, se_active_template, se_item_sword, call):
    from character_options.models import CharacterClass

    CharacterClass.objects.create(club=se_club, name="Pugilist", is_active=True)
    _approve(
        call,
        secret,
        admin,
        "propose_starting_class_entry",
        _class_args(se_item_sword, class_name="Pugilist", coins_cp=3100, gold_option_cp=5000),
    )
    entry = StartingEquipmentClassEntry.objects.get(class_option__name="Pugilist")
    assert (entry.coins_cp, entry.gold_option_cp) == (3100, 5000)


# --- invalid ------------------------------------------------------------------


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "abc", 2147483648])
def test_invalid_value_refused(bad, se_club, se_active_template, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        get(CLASS).validate(se_club, _class_args(se_item_sword, gold_option_cp=bad))
    assert "gold_option_cp" in str(exc.value)
    with pytest.raises(ChangeInvalid):
        get(BG).validate(se_club, _bg_args(se_item_sword, gold_option_cp=bad))


@pytest.mark.parametrize("bad", [0, True])
def test_invalid_value_refused_through_mcp(bad, secret, se_active_template, se_item_sword, call):
    err, _ = call(
        secret, "propose_starting_class_entry", **_class_args(se_item_sword, gold_option_cp=bad)
    )
    assert err


def test_blank_and_digit_string_accepted_from_admin_form(
    se_club, se_active_template, se_item_sword
):
    kind = get(CLASS)
    assert (
        kind.validate(se_club, _class_args(se_item_sword, gold_option_cp=""))["gold_option_cp"]
        is None
    )
    assert (
        kind.validate(se_club, _class_args(se_item_sword, gold_option_cp="250"))["gold_option_cp"]
        == 250
    )


# --- bundle and pending update -------------------------------------------------


def test_bundle_child_carries_gold(secret, se_club, se_active_template, call):
    args = {
        "items": [{"temp_id": "$gear", "name": "Bundle gear", "value_cp": 10}],
        "starting_entries": [
            {
                "kind": CLASS,
                "class_name": "Fighter",
                "min_level": 2,
                "max_level": 4,
                "coins_cp": 0,
                "gold_option_cp": 4000,
                "lines": [{"item_ref": "$gear", "quantity": 1}],
            },
            {
                "kind": BG,
                "background": "Acolyte",
                "coins_cp": 0,
                "gold_option_cp": 3000,
                "lines": [{"item_ref": "$gear", "quantity": 1}],
            },
        ],
    }
    err, result = call(secret, "propose_bundle", **args)
    assert not err, result
    parent = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    gold = {
        c.kind: c.effective_payload.get("gold_option_cp")
        for c in ProposedChange.objects.filter(parent=parent)
        if c.kind in (CLASS, BG)
    }
    assert gold == {CLASS: 4000, BG: 3000}


def test_update_pending_changes_and_keeps_amount(se_connection, se_active_template, se_item_sword):
    change = changes_service.propose(
        se_connection, CLASS, _class_args(se_item_sword, gold_option_cp=100)
    )[0]
    updated, _ = update_pending(
        se_connection, change.pk, _class_args(se_item_sword, gold_option_cp=250)
    )
    assert updated.effective_payload["gold_option_cp"] == 250
    updated, _ = update_pending(se_connection, change.pk, _class_args(se_item_sword))
    assert "gold_option_cp" not in updated.effective_payload


# --- review diff and undo ------------------------------------------------------


def _diff(change, label="Gold instead of the kit"):
    row = next(r for r in get(change.kind).diff(change) if r.label == label)
    return row.before, row.after


def test_class_diff_preview_and_undo(
    se_connection, admin, se_active_template, se_class_fighter, se_item_sword
):
    entry = _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=1500)
    change = changes_service.propose(
        se_connection, CLASS, _class_args(se_item_sword, gold_option_cp=5000)
    )[0]
    assert _diff(change) == ("1,500 cp (15 gp)", "5,000 cp (50 gp)")
    template_name, ctx = preview_for(change)
    assert ctx["after_blocks"][0]["gold_text"].startswith("5,000 cp")
    assert ctx["before_blocks"][0]["gold_text"].startswith("1,500 cp")

    change = changes_service.approve(change, admin)
    entry.refresh_from_db()
    assert entry.gold_option_cp == 5000
    changes_service.undo(change, admin)
    entry.refresh_from_db()
    assert entry.gold_option_cp == 1500


def test_class_diff_omitted_shows_kept_amount(
    se_connection, se_active_template, se_class_fighter, se_item_sword
):
    _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=1500)
    change = changes_service.propose(se_connection, CLASS, _class_args(se_item_sword))[0]
    assert _diff(change) == ("1,500 cp (15 gp)", "1,500 cp (15 gp)")


def test_undo_restores_null_and_set(
    se_connection, admin, se_active_template, se_class_fighter, se_bg_acolyte, se_item_sword
):
    class_entry = _class_entry(se_active_template, se_class_fighter, se_item_sword)
    change = changes_service.propose(
        se_connection, CLASS, _class_args(se_item_sword, gold_option_cp=800)
    )[0]
    change = changes_service.approve(change, admin)
    changes_service.undo(change, admin)
    class_entry.refresh_from_db()
    assert class_entry.gold_option_cp is None

    bg_entry = _bg_entry(se_active_template, se_bg_acolyte, se_item_sword, gold=900)
    change = changes_service.propose(
        se_connection, BG, _bg_args(se_item_sword, gold_option_cp=None)
    )[0]
    assert _diff(change) == ("900 cp (9 gp)", "—")
    change = changes_service.approve(change, admin)
    bg_entry.refresh_from_db()
    assert bg_entry.gold_option_cp is None
    changes_service.undo(change, admin)
    bg_entry.refresh_from_db()
    assert bg_entry.gold_option_cp == 900


def test_undo_refused_when_gold_edited_after_approval(
    se_connection, admin, se_active_template, se_class_fighter, se_item_sword
):
    entry = _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=100)
    change = changes_service.propose(
        se_connection, CLASS, _class_args(se_item_sword, gold_option_cp=200)
    )[0]
    change = changes_service.approve(change, admin)
    entry.refresh_from_db()
    entry.gold_option_cp = 300
    entry.save()
    with pytest.raises(ChangeNotUndoable):
        changes_service.undo(change, admin)


def test_approve_refused_when_gold_changed_since_proposal(
    se_connection, admin, se_active_template, se_class_fighter, se_item_sword
):
    entry = _class_entry(se_active_template, se_class_fighter, se_item_sword, gold=100)
    change = changes_service.propose(
        se_connection, CLASS, _class_args(se_item_sword, gold_option_cp=200)
    )[0]
    entry.gold_option_cp = 300
    entry.save()
    with pytest.raises(ChangeInvalid):
        changes_service.approve(change, admin)
