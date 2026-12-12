"""Tests for the magic entitlement change kinds and propose tool (A48)."""

from types import SimpleNamespace

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.change_kinds import get
from agent_access.change_kinds import starting_magic_entitlement as entitlement_kind_module
from agent_access.change_kinds import starting_magic_remove as remove_kind_module
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.mcp.tools_starting_level import propose_starting_level_remove
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services import changes as changes_service
from agent_access.tokens import create_token
from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

pytestmark = pytest.mark.django_db

ENTITLEMENT = "starting_magic_entitlement"
REMOVE = "starting_magic_remove"


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP")
    return secret


@pytest.fixture
def se_admin(se_club):
    user = User.objects.create_user("se-admin@example.com", password="pw", display_name="SE Admin")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


def _propose(connection, raw, kind=ENTITLEMENT, **kwargs):
    return changes_service.propose(connection, kind, raw, **kwargs)[0]


def _band_rows(template, min_level, max_level):
    from agent_access.change_kinds.starting_magic_entitlement import rarities_from_rows

    return rarities_from_rows(
        MagicEntitlement.objects.filter(template=template, min_level=min_level, max_level=max_level)
    )


def _make_rows(template, min_level, max_level, rarities):
    MagicEntitlement.objects.bulk_create(
        [
            MagicEntitlement(
                template=template,
                min_level=min_level,
                max_level=max_level,
                rarity=rarity,
                count=count,
            )
            for rarity, count in rarities
        ]
    )


def _raw(**kwargs):
    raw = {"min_level": 5, "max_level": 10}
    raw.update(kwargs)
    return raw


# --- validate ---------------------------------------------------------------


def test_validate_ok_stores_template_and_sorted_rarities(se_club, se_active_template):
    kind = get(ENTITLEMENT)
    cleaned = kind.validate(
        se_club,
        _raw(
            template="",
            rarities=[
                {"rarity": "uncommon", "count": 1},
                {"rarity": "common", "count": 2},
            ],
        ),
    )
    assert cleaned["template_id"] == se_active_template.pk
    assert cleaned["template_name"] == se_active_template.name
    assert cleaned["active_template_id"] == se_active_template.pk
    assert cleaned["min_level"] == 5
    assert cleaned["max_level"] == 10
    assert cleaned["rarities"] == [
        {"rarity": "common", "count": 2},
        {"rarity": "uncommon", "count": 1},
    ]
    assert kind.snapshot(se_club, cleaned) == {"rarities": []}


@pytest.mark.parametrize("min_level,max_level", [(3, 5), (2, 10), (17, 21)])
def test_bad_band_refused(se_club, se_active_template, min_level, max_level):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(
            se_club,
            _raw(
                min_level=min_level,
                max_level=max_level,
                rarities=[{"rarity": "common", "count": 1}],
            ),
        )
    assert "Band must be one of" in str(exc.value)
    assert "levels 2-4" in str(exc.value)


@pytest.mark.parametrize("min_level,max_level", [(1, 4), (1, 1)])
def test_level_one_refused(se_club, se_active_template, min_level, max_level):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(
            se_club,
            _raw(
                min_level=min_level,
                max_level=max_level,
                rarities=[{"rarity": "common", "count": 1}],
            ),
        )
    assert "Level 1 gets no magic items" in str(exc.value)


@pytest.mark.parametrize("rarity", ["luxury", "bogus"])
def test_bad_rarity_lists_magic_rarities(se_club, se_active_template, rarity):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(se_club, _raw(rarities=[{"rarity": rarity, "count": 1}]))
    message = str(exc.value)
    assert "rarity must be one of" in message
    for valid in ("common", "uncommon", "rare", "very_rare", "legendary"):
        assert valid in message


@pytest.mark.parametrize("count", [0, -1, 1.5, True])
def test_bad_count_refused(se_club, se_active_template, count):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(se_club, _raw(rarities=[{"rarity": "common", "count": count}]))
    assert "count must be" in str(exc.value)


def test_duplicate_rarity_refused(se_club, se_active_template):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(
            se_club,
            _raw(
                rarities=[
                    {"rarity": "common", "count": 1},
                    {"rarity": "common", "count": 2},
                ]
            ),
        )
    assert "duplicate rarity" in str(exc.value)


def test_empty_rarity_list_refused_points_to_remove(se_club, se_active_template):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(se_club, _raw(rarities=[]))
    assert "Send at least one rarity" in str(exc.value)
    assert 'propose_starting_level_remove(table="magic")' in str(exc.value)


def test_unknown_field_refused(se_club):
    kind = get(ENTITLEMENT)
    with pytest.raises(ChangeInvalid) as exc:
        kind.validate(se_club, _raw(rarities=[{"rarity": "common", "count": 1}], bogus=1))
    assert "Unknown fields: bogus" in str(exc.value)


# --- apply / undo -----------------------------------------------------------


def test_apply_creates_rows(se_club, se_connection, se_active_template, se_admin):
    change = _propose(
        se_connection,
        _raw(rarities=[{"rarity": "common", "count": 2}, {"rarity": "uncommon", "count": 1}]),
    )
    assert change.before == {"rarities": []}
    change = changes_service.approve(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == [
        {"rarity": "common", "count": 2},
        {"rarity": "uncommon", "count": 1},
    ]
    assert change.status == ProposedChange.Status.APPROVED
    assert change.applied == {
        "rarities": [{"rarity": "common", "count": 2}, {"rarity": "uncommon", "count": 1}]
    }


def test_apply_replaces_band_and_leaves_other_bands_alone(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    _make_rows(se_active_template, 11, 16, [("common", 2), ("rare", 1)])
    change = _propose(
        se_connection,
        _raw(rarities=[{"rarity": "common", "count": 2}, {"rarity": "uncommon", "count": 1}]),
    )
    changes_service.approve(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == [
        {"rarity": "common", "count": 2},
        {"rarity": "uncommon", "count": 1},
    ]
    assert _band_rows(se_active_template, 11, 16) == [
        {"rarity": "common", "count": 2},
        {"rarity": "rare", "count": 1},
    ]


def test_undo_removes_created_rows(se_club, se_connection, se_active_template, se_admin):
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 1}]))
    changes_service.approve(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == [{"rarity": "common", "count": 1}]
    change = changes_service.undo(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == []
    assert change.status == ProposedChange.Status.REVERSED


def test_undo_restores_old_rows(se_club, se_connection, se_active_template, se_admin):
    _make_rows(se_active_template, 5, 10, [("common", 1), ("rare", 1)])
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 3}]))
    changes_service.approve(change, se_admin)
    changes_service.undo(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == [
        {"rarity": "common", "count": 1},
        {"rarity": "rare", "count": 1},
    ]


def test_apply_refuses_when_band_changed_since_proposal(
    se_club, se_connection, se_active_template, se_admin
):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 2}]))
    MagicEntitlement.objects.filter(template=se_active_template, min_level=5, max_level=10).update(
        count=5
    )
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_apply_refuses_when_rows_appear_on_a_create(
    se_club, se_connection, se_active_template, se_admin
):
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 2}]))
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_undo_refuses_after_band_edited(se_club, se_connection, se_active_template, se_admin):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 2}]))
    changes_service.approve(change, se_admin)
    MagicEntitlement.objects.filter(template=se_active_template, min_level=5, max_level=10).update(
        count=9
    )
    with pytest.raises(ChangeNotUndoable) as exc:
        changes_service.undo(change, se_admin)
    assert "edited after it was approved" in str(exc.value)


def test_diff_shows_counts_per_rarity(se_club, se_connection, se_active_template):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    change = _propose(
        se_connection,
        _raw(rarities=[{"rarity": "common", "count": 2}, {"rarity": "rare", "count": 1}]),
    )
    rows = get(ENTITLEMENT).diff(change)
    assert rows[0].label == "Levels 5-10"
    by_label = {row.label: row for row in rows[1:]}
    assert by_label["Common"].before == "1"
    assert by_label["Common"].after == "2"
    assert by_label["Rare"].before == "—"
    assert by_label["Rare"].after == "1"


# --- template targeting and club scoping ------------------------------------


def test_named_template_case_insensitive(se_club, se_active_template, se_inactive_template):
    cleaned = get(ENTITLEMENT).validate(
        se_club,
        _raw(template="INACTIVE TEMPLATE", rarities=[{"rarity": "common", "count": 1}]),
    )
    assert cleaned["template_id"] == se_inactive_template.pk
    assert cleaned["template_name"] == se_inactive_template.name
    assert cleaned["active_template_id"] == se_active_template.pk


def test_unknown_template_lists_names(se_club, se_active_template, se_inactive_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTITLEMENT).validate(
            se_club, _raw(template="Nope", rarities=[{"rarity": "common", "count": 1}])
        )
    message = str(exc.value)
    assert "Unknown starting equipment template" in message
    assert "Active Template" in message
    assert "Inactive Template" in message


def test_inactive_template_preview_shows_not_active(
    se_club, se_connection, se_active_template, se_inactive_template
):
    change = _propose(
        se_connection,
        _raw(template="Inactive Template", rarities=[{"rarity": "common", "count": 2}]),
    )
    ctx = preview_for(change)[1]
    assert ctx["not_active"] is True
    assert ctx["active_changed"] is False
    assert ctx["after_blocks"][0]["lines"][0]["quantity"] == 2
    assert ctx["after_blocks"][0]["lines"][0]["item"].name == "Common magic items"


def test_template_deleted_before_apply_refuses(
    se_club, se_connection, se_active_template, se_admin
):
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 1}]))
    se_active_template.delete()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "no longer exists" in str(exc.value)


def test_other_club_template_name_refused_and_rows_untouched(
    se_club, se_connection, se_active_template, se_other_club, se_admin
):
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other Only", is_active=True
    )
    _make_rows(other_template, 5, 10, [("common", 7)])
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTITLEMENT).validate(
            se_club, _raw(template="Other Only", rarities=[{"rarity": "common", "count": 1}])
        )
    assert "Unknown starting equipment template" in str(exc.value)

    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 2}]))
    changes_service.approve(change, se_admin)
    assert _band_rows(other_template, 5, 10) == [{"rarity": "common", "count": 7}]


# --- admin edit -------------------------------------------------------------


def test_admin_edit_revalidates_and_keeps_template_data(
    se_club, se_connection, se_active_template, se_inactive_template, se_admin
):
    change = _propose(se_connection, _raw(rarities=[{"rarity": "common", "count": 1}]))
    edited = dict(change.payload)
    edited["rarities"] = [{"rarity": "common", "count": 5}]
    change = changes_service.edit(change, se_admin, edited)
    assert change.edited_payload["rarities"] == [{"rarity": "common", "count": 5}]
    assert change.edited_payload["template_id"] == se_active_template.pk
    assert change.edited_payload["template_name"] == se_active_template.name
    assert change.edited_payload["active_template_id"] == se_active_template.pk

    retarget = dict(change.payload)
    retarget["template_id"] = se_inactive_template.pk
    retarget["template_name"] = se_inactive_template.name
    change = changes_service.edit(change, se_admin, retarget)
    assert change.edited_payload["template_id"] == se_inactive_template.pk
    assert change.edited_payload["active_template_id"] == se_active_template.pk


# --- remove kind and router -------------------------------------------------


def test_remove_apply_and_undo(se_club, se_connection, se_active_template, se_admin):
    _make_rows(se_active_template, 5, 10, [("common", 1), ("uncommon", 2)])
    change = _propose(se_connection, _raw(template="Active Template"), kind=REMOVE)
    assert change.before == {
        "rarities": [{"rarity": "common", "count": 1}, {"rarity": "uncommon", "count": 2}]
    }
    change = changes_service.approve(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == []
    assert change.applied == {"rarities": []}
    changes_service.undo(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == [
        {"rarity": "common", "count": 1},
        {"rarity": "uncommon", "count": 2},
    ]


def test_remove_refused_when_band_empty(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, _raw(template="Active Template"))
    assert "No magic rows for levels 5 to 10" in str(exc.value)


def test_remove_validate_accepts_name_numeric_string_and_id(
    se_club, se_active_template, se_inactive_template
):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    kind = get(REMOVE)
    for template in ("active template", str(se_active_template.pk), se_active_template.pk):
        cleaned = kind.validate(se_club, _raw(template=template))
        assert cleaned["template_id"] == se_active_template.pk


def test_remove_via_router_tool_with_id(se_club, se_secret, se_active_template, se_admin, call):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    err, result = call(
        se_secret,
        "propose_starting_level_remove",
        table="magic",
        template=se_active_template.pk,
        min_level=5,
        max_level=10,
    )
    assert not err
    change_id = result["structuredContent"]["proposed_change_id"]
    change = ProposedChange.objects.get(pk=change_id)
    assert change.kind == REMOVE
    changes_service.approve(change, se_admin)
    assert _band_rows(se_active_template, 5, 10) == []


def test_remove_router_accepts_name_when_called_directly(
    se_club, se_connection, se_active_template
):
    _make_rows(se_active_template, 11, 16, [("common", 1)])
    ctx = SimpleNamespace(club=se_club, connection=se_connection)
    result = propose_starting_level_remove(
        ctx,
        SimpleNamespace(),
        table="magic",
        template="ACTIVE TEMPLATE",
        min_level=11,
        max_level=16,
    )
    change = ProposedChange.objects.get(pk=result["proposed_change_id"])
    assert change.kind == REMOVE
    assert change.payload["template_id"] == se_active_template.pk


# --- preview, summary, tool -------------------------------------------------


def test_preview_and_review_page_show_counts_and_notices(
    se_club, se_connection, se_active_template, se_admin, login
):
    _make_rows(se_active_template, 5, 10, [("common", 1)])
    change = _propose(
        se_connection,
        _raw(rarities=[{"rarity": "common", "count": 2}, {"rarity": "uncommon", "count": 1}]),
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert ctx["before_blocks"][0]["lines"][0]["quantity"] == 1
    after_lines = ctx["after_blocks"][0]["lines"]
    assert [(line["item"].name, line["quantity"]) for line in after_lines] == [
        ("Common magic items", 2),
        ("Uncommon magic items", 1),
    ]

    client = login(se_admin)
    response = client.get(reverse("agent_access:change_detail", args=[se_club.slug, change.pk]))
    html = response.content.decode()
    assert response.status_code == 200
    assert "2× Common magic items" in html
    assert "future claims only" in html


def test_remove_summary_and_entitlement_summary(se_club, se_connection, se_active_template):
    change = _propose(
        se_connection,
        _raw(rarities=[{"rarity": "common", "count": 1}, {"rarity": "uncommon", "count": 1}]),
    )
    assert (
        entitlement_kind_module.summary(change)
        == "Magic entitlement: Levels 5-10: 1 common, 1 uncommon (Active Template)"
    )

    _make_rows(se_active_template, 11, 16, [("rare", 1)])
    remove_change = _propose(se_connection, {"min_level": 11, "max_level": 16}, kind=REMOVE)
    assert (
        remove_kind_module.summary(remove_change)
        == "Remove magic entitlement: Levels 11-16 (Active Template)"
    )


def test_tool_via_call_and_idempotency(se_club, se_secret, se_active_template, call):
    args = {
        "min_level": 5,
        "max_level": 10,
        "rarities": [{"rarity": "uncommon", "count": 1}, {"rarity": "common", "count": 2}],
        "idempotency_key": "magic-1",
    }
    err, first = call(se_secret, "propose_starting_magic_entitlement", **args)
    assert not err
    assert first["structuredContent"]["created"] is True
    assert first["structuredContent"]["payload"]["rarities"] == [
        {"rarity": "common", "count": 2},
        {"rarity": "uncommon", "count": 1},
    ]
    err, second = call(se_secret, "propose_starting_magic_entitlement", **args)
    assert not err
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["proposed_change_id"]
        == first["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.filter(kind=ENTITLEMENT).count() == 1


def test_tool_refuses_empty_list_and_bad_band(se_club, se_secret, se_active_template, call):
    err, result = call(
        se_secret, "propose_starting_magic_entitlement", min_level=5, max_level=10, rarities=[]
    )
    assert err
    assert "Send at least one rarity" in result["content"][0]["text"]

    err, result = call(
        se_secret,
        "propose_starting_magic_entitlement",
        min_level=3,
        max_level=5,
        rarities=[{"rarity": "common", "count": 1}],
    )
    assert err
    assert "Band must be one of" in result["content"][0]["text"]


def test_pending_cap_refuses_21st_proposal(se_club, se_connection, se_active_template, call):
    connection, secret = create_token(se_connection.user, se_club, "Cap agent")
    for i in range(20):
        ProposedChange.objects.create(
            club=se_club,
            connection=connection,
            kind=ENTITLEMENT,
            payload={"min_level": 5, "max_level": 10, "i": i},
            status=ProposedChange.Status.PENDING,
        )
    err, result = call(
        secret,
        "propose_starting_magic_entitlement",
        min_level=5,
        max_level=10,
        rarities=[{"rarity": "common", "count": 1}],
    )
    assert err
    assert "at most 20 pending" in result["content"][0]["text"].lower()
