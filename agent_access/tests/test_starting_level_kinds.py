"""Tests for the level grant and level remove change kinds and tools (A47)."""

from types import SimpleNamespace

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.change_kinds import get
from agent_access.change_kinds import starting_level_grant as grant_module
from agent_access.change_kinds import starting_level_remove as remove_module
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.mcp.tools_starting_level import propose_starting_level_remove
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services import changes as changes_service
from agent_access.tokens import create_token
from items.models import Item
from starting_equipment.models import StartingEquipmentLevelCoins, StartingEquipmentTemplate

pytestmark = pytest.mark.django_db

GRANT = "starting_level_grant"
REMOVE = "starting_level_remove"


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP")
    return secret


@pytest.fixture
def se_admin(se_club):
    user = User.objects.create_user("se-admin@example.com", password="pw", display_name="SE Admin")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


@pytest.fixture
def se_retired_bag(se_club):
    """Retired coin bag item."""
    return Item.objects.create(
        club=se_club,
        name="Old Coin Bag",
        value_cp=0,
        is_container=True,
        coins_min_cp=10,
        coins_max_cp=100,
        retired=True,
    )


def _propose(connection, raw, kind=GRANT, **kwargs):
    return changes_service.propose(connection, kind, raw, **kwargs)[0]


def _raw(**kwargs):
    raw = {"min_level": 4, "max_level": 8, "coins_cp": 500}
    raw.update(kwargs)
    return raw


def _rows(template):
    return list(StartingEquipmentLevelCoins.objects.filter(template=template).order_by("level"))


def _row_dicts(template):
    return [
        {"level": row.level, "coins_cp": row.coins_cp, "coin_bag_id": row.coin_bag_id}
        for row in _rows(template)
    ]


def _make_rows(template, min_level, max_level, coins_cp, bag=None):
    StartingEquipmentLevelCoins.objects.bulk_create(
        [
            StartingEquipmentLevelCoins(
                template=template, level=level, coins_cp=coins_cp, coin_bag=bag
            )
            for level in range(min_level, max_level + 1)
        ]
    )


# --- validate ---------------------------------------------------------------


def test_validate_ok_stores_template_band_and_bag(se_club, se_active_template, se_coin_bag):
    kind = get(GRANT)
    cleaned = kind.validate(se_club, _raw(template="", coin_bag_item_id=se_coin_bag.pk))
    assert cleaned == {
        "template_id": se_active_template.pk,
        "template_name": se_active_template.name,
        "active_template_id": se_active_template.pk,
        "min_level": 4,
        "max_level": 8,
        "coins_cp": 500,
        "coin_bag_item_id": se_coin_bag.pk,
    }
    assert kind.snapshot(se_club, cleaned) == {"min_level": 4, "max_level": 8, "rows": []}


def test_validate_accepts_template_id_for_admin_edit_replay(
    se_club, se_active_template, se_inactive_template
):
    kind = get(GRANT)
    cleaned = kind.validate(
        se_club,
        {
            "template_id": se_inactive_template.pk,
            "template_name": "ignored",
            "active_template_id": se_active_template.pk,
            "min_level": 2,
            "max_level": 3,
            "coins_cp": 100,
            "coin_bag_item_id": None,
        },
    )
    assert cleaned["template_id"] == se_inactive_template.pk
    assert cleaned["template_name"] == se_inactive_template.name
    assert cleaned["active_template_id"] == se_active_template.pk


@pytest.mark.parametrize(
    "min_level,max_level",
    [(1, 5), (2, 21), (0, 4), (5, 4), (True, 5), ("5", 8), (5, 8.5)],
)
def test_bad_levels_refused(se_club, se_active_template, min_level, max_level):
    kind = get(GRANT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(se_club, _raw(min_level=min_level, max_level=max_level))
    message = str(exc.value)
    assert "level" in message


def test_min_level_above_max_level_refused(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(min_level=8, max_level=4))
    assert "above max_level" in str(exc.value)


def test_no_coins_and_no_bag_refused(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coins_cp=0))
    assert "coins_cp above 0 or a coin bag" in str(exc.value)


def test_bag_only_grant_accepted(se_club, se_active_template, se_coin_bag):
    cleaned = get(GRANT).validate(se_club, _raw(coins_cp=0, coin_bag_item_id=se_coin_bag.pk))
    assert cleaned["coins_cp"] == 0
    assert cleaned["coin_bag_item_id"] == se_coin_bag.pk


@pytest.mark.parametrize("coins_cp", [-1, True, "500", 2147483648])
def test_bad_coins_refused(se_club, se_active_template, coins_cp):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coins_cp=coins_cp))
    assert "coins_cp" in str(exc.value)


def test_unknown_field_refused(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(bogus=1))
    assert "Unknown fields: bogus" in str(exc.value)


# --- coin bag validation ----------------------------------------------------


def test_plain_item_refused_as_bag(se_club, se_active_template, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coin_bag_item_id=se_item_sword.pk))
    assert "not a coin bag" in str(exc.value)
    assert "Longsword" in str(exc.value)


def test_retired_bag_refused(se_club, se_active_template, se_retired_bag):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coin_bag_item_id=se_retired_bag.pk))
    assert "retired" in str(exc.value)


def test_other_club_bag_refused_as_unknown(se_club, se_active_template, se_other_club):
    other_bag = Item.objects.create(
        club=se_other_club,
        name="Other Bag",
        value_cp=0,
        is_container=True,
        coins_min_cp=1,
        coins_max_cp=10,
    )
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coin_bag_item_id=other_bag.pk))
    assert "Unknown item id" in str(exc.value)


def test_unknown_bag_id_refused(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(coin_bag_item_id=999999))
    assert "Unknown item id" in str(exc.value)


# --- band cut rules ----------------------------------------------------------


@pytest.mark.parametrize(
    "min_level,max_level",
    [(4, 8), (3, 6), (2, 3), (5, 9)],
)
def test_grant_cutting_through_a_band_refused_naming_both_bands(
    se_club, se_active_template, min_level, max_level
):
    _make_rows(se_active_template, 2, 5, 500)
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(min_level=min_level, max_level=max_level))
    message = str(exc.value)
    assert "cut through the existing band 2-5" in message
    assert f"Proposed levels {min_level}-{max_level}" in message
    assert "500 cp" in message


@pytest.mark.parametrize(
    "min_level,max_level",
    [(2, 5), (2, 8), (10, 12), (2, 20)],
)
def test_whole_bands_and_free_levels_accepted(se_club, se_active_template, min_level, max_level):
    _make_rows(se_active_template, 2, 5, 500)
    cleaned = get(GRANT).validate(se_club, _raw(min_level=min_level, max_level=max_level))
    assert cleaned["min_level"] == min_level


# --- apply / undo -----------------------------------------------------------


def test_apply_writes_one_row_per_level(se_club, se_connection, se_active_template, se_admin):
    change = _propose(se_connection, _raw())
    assert change.before == {"min_level": 4, "max_level": 8, "rows": []}
    change = changes_service.approve(change, se_admin)
    assert _row_dicts(se_active_template) == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(4, 9)
    ]
    assert change.status == ProposedChange.Status.APPROVED
    assert change.target == se_active_template
    assert change.applied["rows"] == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(4, 9)
    ]
    assert change.applied["before_rows"] == []


def test_apply_replaces_whole_band_and_fills_free_levels(
    se_club, se_connection, se_active_template, se_admin, se_coin_bag
):
    _make_rows(se_active_template, 2, 5, 500)
    _make_rows(se_active_template, 7, 8, 900)
    change = _propose(
        se_connection,
        _raw(min_level=2, max_level=8, coins_cp=1200, coin_bag_item_id=se_coin_bag.pk),
    )
    changes_service.approve(change, se_admin)
    assert _row_dicts(se_active_template) == [
        {"level": level, "coins_cp": 1200, "coin_bag_id": se_coin_bag.pk} for level in range(2, 9)
    ]


def test_apply_refuses_when_a_row_edited_since_proposal(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 4, 8, 500)
    change = _propose(se_connection, _raw(coins_cp=900))
    StartingEquipmentLevelCoins.objects.filter(template=se_active_template, level=6).update(
        coins_cp=700
    )
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_apply_refuses_when_a_row_added_since_proposal(
    se_club, se_connection, se_active_template, se_admin
):
    change = _propose(se_connection, _raw())
    _make_rows(se_active_template, 5, 5, 100)
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_apply_refuses_when_a_row_deleted_since_proposal(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 4, 8, 500)
    change = _propose(se_connection, _raw(coins_cp=900))
    StartingEquipmentLevelCoins.objects.filter(template=se_active_template, level=5).delete()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_undo_removes_created_rows(se_club, se_connection, se_active_template, se_admin):
    change = _propose(se_connection, _raw())
    changes_service.approve(change, se_admin)
    assert len(_rows(se_active_template)) == 5
    change = changes_service.undo(change, se_admin)
    assert _rows(se_active_template) == []
    assert change.status == ProposedChange.Status.REVERSED


def test_undo_restores_replaced_rows(se_club, se_connection, se_active_template, se_admin):
    _make_rows(se_active_template, 4, 8, 500)
    change = _propose(se_connection, _raw(coins_cp=900))
    changes_service.approve(change, se_admin)
    changes_service.undo(change, se_admin)
    assert _row_dicts(se_active_template) == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(4, 9)
    ]


def test_undo_refuses_after_a_row_edited(se_club, se_connection, se_active_template, se_admin):
    change = _propose(se_connection, _raw())
    changes_service.approve(change, se_admin)
    StartingEquipmentLevelCoins.objects.filter(template=se_active_template, level=4).update(
        coins_cp=1
    )
    with pytest.raises(ChangeNotUndoable) as exc:
        changes_service.undo(change, se_admin)
    assert "changed after it was approved" in str(exc.value)


def test_undo_refused_when_not_approved(se_club, se_connection, se_active_template):
    change = _propose(se_connection, _raw())
    with pytest.raises(ChangeNotUndoable):
        get(GRANT).undo(change, None)


# --- diff and preview --------------------------------------------------------


def test_diff_shows_before_and_after_for_the_band(
    se_club, se_connection, se_active_template, se_coin_bag
):
    _make_rows(se_active_template, 4, 6, 500)
    change = _propose(
        se_connection,
        _raw(min_level=4, max_level=8, coins_cp=1500, coin_bag_item_id=se_coin_bag.pk),
    )
    rows = get(GRANT).diff(change)
    by_label = {row.label: row for row in rows}
    assert by_label["Levels 4-6"].before == "500 cp (5 gp)"
    assert by_label["Levels 4-6"].after == "1,500 cp (15 gp) + Coin Bag"
    assert by_label["Levels 4-8"].before == "—"
    assert by_label["Levels 4-8"].after == "1,500 cp (15 gp) + Coin Bag"


def test_preview_blocks_and_notices(
    se_club, se_connection, se_active_template, se_inactive_template
):
    _make_rows(se_active_template, 4, 6, 500)
    change = _propose(se_connection, _raw())
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert ctx["not_active"] is False
    assert ctx["active_changed"] is False
    assert ctx["before_blocks"][0]["heading"] == "Levels 4-6"
    assert ctx["before_blocks"][0]["coins_text"] == "500 cp (5 gp)"
    assert ctx["after_blocks"][0]["heading"] == "Levels 4-8"
    assert ctx["after_blocks"][0]["coins_text"] == "500 cp (5 gp)"
    assert ctx["after_blocks"][0]["lines"] == []

    inactive = _propose(se_connection, _raw(template="INACTIVE TEMPLATE"))
    ctx = preview_for(inactive)[1]
    assert ctx["not_active"] is True
    assert ctx["active_changed"] is False


def test_preview_shows_bag_line_and_active_changed(
    se_club, se_connection, se_active_template, se_coin_bag
):
    change = _propose(se_connection, _raw(coins_cp=0, coin_bag_item_id=se_coin_bag.pk))
    ctx = preview_for(change)[1]
    after = ctx["after_blocks"][0]
    assert after["lines"][0]["item"].name == "Coin Bag"
    assert after["lines"][0]["quantity"] == 1
    assert after["coins_text"] == "0 cp"

    new_active = StartingEquipmentTemplate.objects.create(
        club=se_club, name="New Active", is_active=True
    )
    se_active_template.is_active = False
    se_active_template.save()
    ctx = preview_for(change)[1]
    assert ctx["active_changed"] is True
    assert ctx["not_active"] is True
    assert new_active.pk != se_active_template.pk


def test_review_page_shows_before_after_and_notices(
    se_club, se_connection, se_active_template, se_inactive_template, se_admin, se_coin_bag, login
):
    _make_rows(se_inactive_template, 4, 6, 500)
    change = _propose(
        se_connection,
        _raw(template="Inactive Template", coins_cp=1500, coin_bag_item_id=se_coin_bag.pk),
    )
    client = login(se_admin)
    response = client.get(reverse("agent_access:change_detail", args=[se_club.slug, change.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    assert "This is not the active template" in html
    assert "future claims only" in html
    assert "Levels 4-6" in html
    assert "Levels 4-8" in html
    assert "500 cp (5 gp)" in html
    assert "1,500 cp (15 gp)" in html
    assert "Coin Bag" in html


def test_summary_names_levels_coins_and_template(
    se_club, se_connection, se_active_template, se_coin_bag
):
    change = _propose(se_connection, _raw(coins_cp=1500, coin_bag_item_id=se_coin_bag.pk))
    assert (
        grant_module.summary(change)
        == "Starting level grant: Levels 4-8, 1,500 cp (15 gp) + Coin Bag (Active Template)"
    )


# --- template targeting and club scoping -------------------------------------


def test_named_template_case_insensitive(se_club, se_active_template, se_inactive_template):
    cleaned = get(GRANT).validate(se_club, _raw(template="inactive TEMPLATE"))
    assert cleaned["template_id"] == se_inactive_template.pk
    assert cleaned["active_template_id"] == se_active_template.pk


def test_unknown_template_lists_names(se_club, se_active_template, se_inactive_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(template="Nope"))
    message = str(exc.value)
    assert "Unknown starting equipment template" in message
    assert "Active Template" in message
    assert "Inactive Template" in message


def test_template_deleted_before_apply_refuses(
    se_club, se_connection, se_active_template, se_admin
):
    change = _propose(se_connection, _raw())
    se_active_template.delete()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "no longer exists" in str(exc.value)


def test_other_club_rows_never_read_or_written(
    se_club, se_connection, se_active_template, se_other_club, se_admin
):
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other Only", is_active=True
    )
    _make_rows(other_template, 4, 8, 999)
    # A template name that exists only in another club is unknown here.
    with pytest.raises(ChangeInvalid) as exc:
        get(GRANT).validate(se_club, _raw(template="Other Only", min_level=9, max_level=10))
    assert "Unknown starting equipment template" in str(exc.value)

    change = _propose(se_connection, _raw())
    changes_service.approve(change, se_admin)
    assert _row_dicts(other_template) == [
        {"level": level, "coins_cp": 999, "coin_bag_id": None} for level in range(4, 9)
    ]
    assert _row_dicts(se_active_template)[0]["coins_cp"] == 500


# --- admin edit (A23) --------------------------------------------------------


def test_admin_edit_revalidates_payload(se_club, se_connection, se_active_template, se_admin):
    change = _propose(se_connection, _raw())
    edited = dict(change.payload)
    edited["coins_cp"] = 900
    change = changes_service.edit(change, se_admin, edited)
    assert change.edited_payload["coins_cp"] == 900
    assert change.edited_payload["template_id"] == se_active_template.pk
    assert change.edited_payload["active_template_id"] == se_active_template.pk


def test_admin_edit_widening_into_a_cut_band_refused(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 6, 10, 700)
    change = _propose(se_connection, _raw(min_level=4, max_level=5, coins_cp=100))
    edited = dict(change.payload)
    edited["min_level"] = 4
    edited["max_level"] = 8
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.edit(change, se_admin, edited)
    assert "cut through the existing band 6-10" in str(exc.value)


def test_approve_with_edits_applies_the_edited_band(
    se_club, se_connection, se_active_template, se_admin
):
    change = _propose(se_connection, _raw())
    edited_raw = dict(change.payload)
    edited_raw["coins_cp"] = 2500
    edited_raw["max_level"] = 6
    change = changes_service.approve(change, se_admin, edited_raw)
    assert _row_dicts(se_active_template) == [
        {"level": level, "coins_cp": 2500, "coin_bag_id": None} for level in range(4, 7)
    ]


# --- remove kind -------------------------------------------------------------


def test_remove_validate_requires_exact_band(se_club, se_active_template):
    _make_rows(se_active_template, 2, 5, 500)
    _make_rows(se_active_template, 7, 9, 800)
    cleaned = get(REMOVE).validate(se_club, {"min_level": 2, "max_level": 5})
    assert cleaned["template_id"] == se_active_template.pk
    assert "coins_cp" not in cleaned

    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, {"min_level": 2, "max_level": 4})
    message = str(exc.value)
    assert "No level band 2-4" in message
    assert "levels 2-5" in message
    assert "levels 7-9" in message


def test_remove_validate_with_no_rows(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, {"min_level": 2, "max_level": 5})
    assert "no level coin rows" in str(exc.value)


def test_remove_apply_stale_refusal_and_undo(se_club, se_connection, se_active_template, se_admin):
    _make_rows(se_active_template, 2, 5, 500)
    change = _propose(se_connection, {"min_level": 2, "max_level": 5}, kind=REMOVE)
    assert change.before["rows"] == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(2, 6)
    ]
    change = changes_service.approve(change, se_admin)
    assert _rows(se_active_template) == []
    assert change.applied["removed_rows"] == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(2, 6)
    ]
    changes_service.undo(change, se_admin)
    assert _row_dicts(se_active_template) == [
        {"level": level, "coins_cp": 500, "coin_bag_id": None} for level in range(2, 6)
    ]


def test_remove_apply_refuses_when_band_changed(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 2, 5, 500)
    change = _propose(se_connection, {"min_level": 2, "max_level": 5}, kind=REMOVE)
    StartingEquipmentLevelCoins.objects.filter(template=se_active_template, level=3).update(
        coins_cp=1
    )
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_remove_undo_refused_when_a_row_exists_again(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 2, 5, 500)
    change = _propose(se_connection, {"min_level": 2, "max_level": 5}, kind=REMOVE)
    changes_service.approve(change, se_admin)
    _make_rows(se_active_template, 3, 3, 50)
    with pytest.raises(ChangeNotUndoable) as exc:
        changes_service.undo(change, se_admin)
    assert "added back" in str(exc.value)


def test_remove_diff_and_summary(se_club, se_connection, se_active_template):
    _make_rows(se_active_template, 2, 5, 500)
    change = _propose(se_connection, {"min_level": 2, "max_level": 5}, kind=REMOVE)
    rows = get(REMOVE).diff(change)
    assert rows == [("Levels 2-5", "500 cp (5 gp)", "—")] or [
        (row.label, row.before, row.after) for row in rows
    ] == [("Levels 2-5", "500 cp (5 gp)", "—")]
    assert (
        remove_module.summary(change) == "Remove starting level grant: Levels 2-5 (Active Template)"
    )
    ctx = preview_for(change)[1]
    assert ctx["before_blocks"][0]["heading"] == "Levels 2-5"
    assert ctx["after_blocks"] == []


def test_remove_validate_accepts_name_numeric_string_and_id(
    se_club, se_active_template, se_inactive_template
):
    _make_rows(se_active_template, 2, 5, 500)
    kind = get(REMOVE)
    for template in ("active template", str(se_active_template.pk), se_active_template.pk):
        cleaned = kind.validate(se_club, {"template": template, "min_level": 2, "max_level": 5})
        assert cleaned["template_id"] == se_active_template.pk


# --- MCP tools ---------------------------------------------------------------


def test_grant_tool_via_call_and_idempotency(
    se_club, se_secret, se_active_template, se_coin_bag, call
):
    args = {
        "min_level": 4,
        "max_level": 8,
        "coins_cp": 500,
        "coin_bag_item_id": se_coin_bag.pk,
        "idempotency_key": "level-1",
    }
    err, first = call(se_secret, "propose_starting_level_grant", **args)
    assert not err
    assert first["structuredContent"]["created"] is True
    assert first["structuredContent"]["kind"] == GRANT
    assert first["structuredContent"]["payload"]["coins_cp"] == 500
    assert first["structuredContent"]["payload"]["coin_bag_item_id"] == se_coin_bag.pk

    err, second = call(se_secret, "propose_starting_level_grant", **args)
    assert not err
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["proposed_change_id"]
        == first["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.filter(kind=GRANT).count() == 1


def test_grant_tool_refuses_no_value(se_club, se_secret, se_active_template, call):
    err, result = call(
        se_secret, "propose_starting_level_grant", min_level=4, max_level=8, coins_cp=0
    )
    assert err
    assert "coins_cp above 0 or a coin bag" in result["content"][0]["text"]


def test_grant_tool_refuses_band_cut(se_club, se_secret, se_active_template, call):
    _make_rows(se_active_template, 2, 5, 500)
    err, result = call(
        se_secret,
        "propose_starting_level_grant",
        min_level=4,
        max_level=8,
        coins_cp=100,
    )
    assert err
    assert "cut through the existing band 2-5" in result["content"][0]["text"]


def test_router_coins_creates_remove_change(se_club, se_secret, se_active_template, se_admin, call):
    _make_rows(se_active_template, 2, 5, 500)
    err, result = call(
        se_secret,
        "propose_starting_level_remove",
        table="coins",
        min_level=2,
        max_level=5,
    )
    assert not err
    change = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    assert change.kind == REMOVE
    assert change.payload["min_level"] == 2
    changes_service.approve(change, se_admin)
    assert _rows(se_active_template) == []


def test_router_coins_refuses_non_matching_band(se_club, se_secret, se_active_template, call):
    _make_rows(se_active_template, 2, 5, 500)
    err, result = call(
        se_secret,
        "propose_starting_level_remove",
        table="coins",
        min_level=2,
        max_level=4,
    )
    assert err
    text = result["content"][0]["text"]
    assert "No level band 2-4" in text
    assert "levels 2-5" in text


def test_router_accepts_name_when_called_directly(se_club, se_connection, se_active_template):
    _make_rows(se_active_template, 2, 5, 500)
    ctx = SimpleNamespace(club=se_club, connection=se_connection)
    result = propose_starting_level_remove(
        ctx,
        SimpleNamespace(),
        table="coins",
        template="ACTIVE TEMPLATE",
        min_level=2,
        max_level=5,
    )
    change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    assert change.kind == REMOVE
    assert change.payload["template_id"] == se_active_template.pk


def test_pending_cap_refuses_21st_grant(se_club, se_connection, se_active_template, call):
    connection, secret = create_token(se_connection.user, se_club, "Cap agent")
    for i in range(20):
        ProposedChange.objects.create(
            club=se_club,
            connection=connection,
            kind=GRANT,
            payload={"min_level": 4, "max_level": 8, "coins_cp": 100, "i": i},
            status=ProposedChange.Status.PENDING,
        )
    err, result = call(
        secret,
        "propose_starting_level_grant",
        min_level=10,
        max_level=12,
        coins_cp=100,
    )
    assert err
    assert "at most 20 pending" in result["content"][0]["text"].lower()
