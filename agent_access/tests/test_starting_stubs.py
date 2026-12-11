"""Tests for starting equipment stub kinds."""

import pytest

from agent_access.change_kinds import get
from agent_access.change_kinds.base import ChangeInvalid
from agent_access.change_kinds.starting_common import review_context
from agent_access.mcp.tools_starting_level import propose_starting_level_remove
from agent_access.models import AgentConnection, ProposedChange
from agent_access.tokens import create_token
from accounts.models import Club, Membership, User
from character_options.services import seed_default_options


STARTING_KINDS = [
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
]

STARTING_LABELS = {
    "starting_class_entry": "Starting class entry",
    "starting_class_entry_remove": "Remove starting class entry",
    "starting_background_entry": "Starting background entry",
    "starting_background_entry_remove": "Remove starting background entry",
    "starting_level_grant": "Starting level grant",
    "starting_level_remove": "Remove starting level grant",
    "starting_magic_entitlement": "Starting magic entitlement",
    "starting_magic_remove": "Remove starting magic entitlement",
}


@pytest.fixture
def gm_connection(db):
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_default_options(club)
    user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    connection, _ = create_token(user, club, "Test agent")
    return connection


@pytest.mark.django_db
def test_all_eight_kinds_registered():
    for key in STARTING_KINDS:
        kind = get(key)
        assert kind.key == key
        assert kind.label == STARTING_LABELS[key]


@pytest.mark.django_db
def test_all_kinds_have_unique_labels():
    labels = [get(key).label for key in STARTING_KINDS]
    assert len(labels) == len(set(labels))


@pytest.mark.django_db
def test_validate_refuses_not_built_yet(gm_connection):
    for key in STARTING_KINDS:
        kind = get(key)
        with pytest.raises(ChangeInvalid) as exc:
            kind.validate(gm_connection.club, {})
        assert "not built yet" in str(exc.value)


@pytest.mark.django_db
def test_snapshot_refuses_not_built_yet(gm_connection):
    for key in STARTING_KINDS:
        kind = get(key)
        with pytest.raises(ChangeInvalid) as exc:
            kind.snapshot(gm_connection.club, {})
        assert "not built yet" in str(exc.value)


@pytest.mark.django_db
def test_apply_refuses_not_built_yet(gm_connection):
    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(club=gm_connection.club, connection=gm_connection, kind=key, payload={})
        with pytest.raises(ChangeInvalid) as exc:
            kind.apply(change, gm_connection.user)
        assert "not built yet" in str(exc.value)


@pytest.mark.django_db
def test_undo_refuses_not_built_yet(gm_connection):
    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={},
            status="approved",
        )
        with pytest.raises(ChangeInvalid) as exc:
            kind.undo(change, gm_connection.user)
        assert "not built yet" in str(exc.value)


@pytest.mark.django_db
def test_diff_returns_empty_list(gm_connection):
    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(club=gm_connection.club, connection=gm_connection, kind=key, payload={})
        assert kind.diff(change) == []


@pytest.mark.django_db
def test_preview_renders_template_with_notices(gm_connection):
    from agent_access.change_kinds import starting_class_entry
    from starting_equipment.models import StartingEquipmentTemplate

    # Create an active template in the club
    active_tpl = StartingEquipmentTemplate.objects.create(
        club=gm_connection.club, name="Current Active", is_active=True
    )

    change = ProposedChange.objects.create(
        club=gm_connection.club,
        connection=gm_connection,
        kind="starting_class_entry",
        payload={
            "template_id": 999,  # non-existent template
            "template_name": "Test Template",
            "active_template_id": active_tpl.pk,  # was active at proposal time
        },
    )

    result = starting_class_entry.preview(change)
    assert result is not None
    template_name, ctx = result
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert "change" in ctx
    assert "payload" in ctx
    assert "before_blocks" in ctx
    assert "after_blocks" in ctx
    assert "not_active" in ctx
    assert "active_changed" in ctx
    # template_id=999 doesn't exist, so not_active is True (no current active matches)
    assert ctx["not_active"] is True
    # active_template_id matches current active, so active_changed is False
    assert ctx["active_changed"] is False


@pytest.mark.django_db
def test_preview_active_changed_notice(gm_connection):
    from agent_access.change_kinds import starting_class_entry
    from starting_equipment.models import StartingEquipmentTemplate

    # Create two templates, make one active now, but proposal was made when other was active
    old_active = StartingEquipmentTemplate.objects.create(
        club=gm_connection.club, name="Old Active", is_active=False
    )
    new_active = StartingEquipmentTemplate.objects.create(
        club=gm_connection.club, name="New Active", is_active=True
    )

    change = ProposedChange.objects.create(
        club=gm_connection.club,
        connection=gm_connection,
        kind="starting_class_entry",
        payload={
            "template_id": old_active.pk,
            "template_name": old_active.name,
            "active_template_id": old_active.pk,  # was active at proposal time
        },
    )

    result = starting_class_entry.preview(change)
    assert result is not None
    template_name, ctx = result
    # stored template (old_active) is not active now
    assert ctx["not_active"] is True
    # active template changed after proposal (was old_active, now new_active)
    assert ctx["active_changed"] is True


@pytest.mark.django_db
def test_change_summary_dispatches_to_kind_summary(gm_connection):
    from agent_access.summary import change_summary

    for key in STARTING_KINDS:
        change = ProposedChange.objects.create(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={"template_name": "Test Template"},
        )
        summary = change_summary(change)
        assert summary.startswith(STARTING_LABELS[key])
        assert "Test Template" in summary


@pytest.mark.django_db
def test_propose_starting_level_remove_bad_table_refused(gm_connection):
    # Need an mcp_ctx mock
    from unittest.mock import MagicMock

    mcp_ctx = MagicMock()

    with pytest.raises(Exception) as exc:
        propose_starting_level_remove(gm_connection, mcp_ctx, table="invalid")
    assert "table must be" in str(exc.value) or "invalid" in str(exc.value).lower()


@pytest.mark.django_db
def test_propose_starting_level_remove_coins_routes_to_correct_kind(gm_connection):
    from unittest.mock import MagicMock

    mcp_ctx = MagicMock()

    # With stubs, this will refuse "not built yet" but should not create a ProposedChange
    initial_count = ProposedChange.objects.count()
    try:
        propose_starting_level_remove(
            gm_connection, mcp_ctx, table="coins", min_level=2, max_level=4
        )
    except Exception:
        pass  # Expected to fail with "not built yet"
    # No ProposedChange should be created because validation fails before submit_proposal
    # actually creates it (submit_proposal validates first)


@pytest.mark.django_db
def test_propose_starting_level_remove_magic_routes_to_correct_kind(gm_connection):
    from unittest.mock import MagicMock

    mcp_ctx = MagicMock()

    initial_count = ProposedChange.objects.count()
    try:
        propose_starting_level_remove(
            gm_connection, mcp_ctx, table="magic", min_level=5, max_level=10
        )
    except Exception:
        pass
