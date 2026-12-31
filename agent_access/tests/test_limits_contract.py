"""Tests for the C0 contract: migration, limits table, and pending helpers."""

import pytest
from django.core.management import call_command
from django.db import IntegrityError
from django.test import override_settings

import agent_access.mcp.limits as limits_module
from agent_access.mcp.limits import (
    CHANGE_STATUSES,
    LIMITS,
    MAGIC_TYPES,
    MAX_BUNDLE_CHILDREN,
    MAX_ENTRY_FLAVOUR,
    MAX_IDEMPOTENCY_KEY,
    MAX_INT,
    MAX_LIMIT,
    MAX_NAME,
    MAX_NOTE,
    MAX_PENDING_PER_CONNECTION,
    MAX_SLOT_OPTIONS,
    MAX_SLOTS,
    MAX_SYMBOL,
    MAX_TEXT,
    MAX_UNIT_NAME,
    RARITIES,
    STATUSES,
)
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.pending import (
    PendingCapExceeded,
    check_pending_cap,
    find_by_idempotency_key,
)

pytestmark = [pytest.mark.django_db]


@override_settings(MIGRATION_MODULES={})
def test_migration_has_no_drift():
    """makemigrations --check --dry-run must report no changes."""
    # --check raises CommandError if migrations are missing; no output means clean.
    call_command("makemigrations", "agent_access", "--check", "--dry-run")


def test_new_fields_default_correctly(gm_connection, club):
    """New ProposedChange fields default to their expected values."""
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Test"},
    )
    assert change.revision == 0
    assert change.edited_payload is None
    assert change.parent is None
    assert change.temp_id == ""
    assert change.changed_at is None


def test_duplicate_parent_temp_id_refused(gm_connection, club):
    """Two children with the same (parent, temp_id) are refused."""
    parent = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Parent"},
    )
    ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Child 1"},
        parent=parent,
        temp_id="temp-1",
    )
    with pytest.raises(IntegrityError):
        ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="downtime_action_create",
            payload={"name": "Child 2"},
            parent=parent,
            temp_id="temp-1",
        )


def test_empty_temp_id_children_allowed(gm_connection, club):
    """Two children with an empty temp_id are fine."""
    parent = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Parent"},
    )
    ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Child 1"},
        parent=parent,
        temp_id="",
    )
    ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="downtime_action_create",
        payload={"name": "Child 2"},
        parent=parent,
        temp_id="",
    )
    assert parent.children.count() == 2


def test_audit_action_feature_request_saves_and_reads_back(gm_connection, club):
    """feature_request audit action can be saved and read back."""
    log = TokenAuditLog.objects.create(
        action=TokenAuditLog.Action.FEATURE_REQUEST,
        connection=gm_connection[0],
        user=gm_connection[0].user,
        club=club,
    )
    assert log.action == "feature_request"
    assert TokenAuditLog.objects.get(pk=log.pk).action == "feature_request"


def test_limits_match_current_behaviour():
    """Limits table values equal today's behaviour."""
    assert MAX_NAME == 200
    assert MAX_TEXT == 5000
    assert MAX_NOTE == 2000
    assert MAX_IDEMPOTENCY_KEY == 200
    assert MAX_PENDING_PER_CONNECTION == 20
    assert MAX_LIMIT == 100
    assert MAX_SYMBOL == 8
    assert MAX_UNIT_NAME == 40
    assert MAX_INT == 2147483647
    assert MAX_SLOTS == 50
    assert MAX_SLOT_OPTIONS == 20
    assert MAX_BUNDLE_CHILDREN == 25


def test_limits_table_contains_all_keys():
    """LIMITS dict contains every expected key."""
    expected = {
        "max_name",
        "max_option_name",
        "max_description",
        "max_text",
        "max_tag_name",
        "max_note",
        "max_idempotency_key",
        "max_pending_per_connection",
        "max_stock_lines",
        "max_choice_label",
        "max_enchantment_lines",
        "max_starting_lines",
        "max_line_quantity",
        "max_choice_group",
        "starting_level_min",
        "starting_level_max",
        "magic_bands",
        "max_limit",
        "max_spell_description",
        "max_spell_scaling_text",
        "max_spell_classes",
        "spell_level_max",
        "default_list_limit",
        "min_cost",
        "max_entries",
        "max_entry_flavour",
        "max_entry_items",
        "statuses",
        "change_statuses",
        "list_status_all",
        "magic_types",
        "rarities",
        "max_symbol",
        "max_unit_name",
        "max_int",
        "max_slots",
        "max_slot_options",
        "max_bundle_children",
        "max_terrain_tiles",
        "terrains",
        "bands",
        "shop_colors",
        "shop_silhouettes",
        "shop_buildings",
        "buildings",
        "coin_units",
        "max_subclass_features",
        "editions",
    }
    assert set(LIMITS.keys()) == expected


def test_limits_has_no_cost_unit():
    """Cost is points only: no cost_units key and no COST_UNITS attribute."""
    assert not hasattr(limits_module, "COST_UNITS")
    # max_unit_name and max_slot_options are item limits, not cost units
    assert "cost_units" not in LIMITS


def test_statuses_match_models():
    """STATUSES matches ProposedItem.Status; CHANGE_STATUSES matches ProposedChange.Status."""
    from agent_access.models import ProposedItem

    item_statuses = {s.value for s in ProposedItem.Status}
    assert set(STATUSES) == item_statuses

    change_statuses = {s.value for s in ProposedChange.Status}
    assert set(CHANGE_STATUSES) == change_statuses


def test_magic_types_and_rarities_match_item_form():
    """MAGIC_TYPES and RARITIES equal the item form choices."""
    from items.magic_types import MagicType
    from items.rarity import GROUPS

    assert MAGIC_TYPES == tuple(MagicType.values)
    expected_rarities = tuple(value for _label, choices in GROUPS for value, _label in choices)
    assert RARITIES == expected_rarities


def test_pending_cap_raises_at_20(gm_connection, club):
    """Cap raises at 20 pending proposals of one kind."""
    connection = gm_connection[0]
    for i in range(MAX_PENDING_PER_CONNECTION):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}"},
            status=ProposedChange.Status.PENDING,
        )
    try:
        check_pending_cap(
            connection, "downtime_action_create", "downtime action", MAX_PENDING_PER_CONNECTION
        )
    except PendingCapExceeded as exc:
        assert exc.limit == MAX_PENDING_PER_CONNECTION
        assert "downtime action" in exc.message
        assert str(MAX_PENDING_PER_CONNECTION) in exc.message
    else:
        raise AssertionError("PendingCapExceeded was not raised")


def test_pending_cap_ignores_other_kinds(gm_connection, club):
    """Cap is per kind: 20 of one kind does not block another kind."""
    connection = gm_connection[0]
    for i in range(MAX_PENDING_PER_CONNECTION):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}"},
            status=ProposedChange.Status.PENDING,
        )
    # Other kind is not affected
    check_pending_cap(connection, "shop_create", "shop", MAX_PENDING_PER_CONNECTION)


def test_pending_cap_ignores_other_connections(gm_connection, other_club_gm_connection, club):
    """Cap is per connection: other connections are not affected."""
    connection = gm_connection[0]
    for i in range(MAX_PENDING_PER_CONNECTION):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}"},
            status=ProposedChange.Status.PENDING,
        )
    other_connection = other_club_gm_connection[0]
    check_pending_cap(
        other_connection, "downtime_action_create", "downtime action", MAX_PENDING_PER_CONNECTION
    )


def test_pending_cap_ignores_children(gm_connection, club):
    """Cap counts top-level only: children with parent set are ignored."""
    connection = gm_connection[0]
    parent = ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="downtime_action_create",
        payload={"name": "Parent"},
        status=ProposedChange.Status.PENDING,
    )
    for i in range(MAX_PENDING_PER_CONNECTION + 5):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Child {i}"},
            status=ProposedChange.Status.PENDING,
            parent=parent,
        )
    # Only the parent counts: 1 <= 20, so no exception
    check_pending_cap(
        connection, "downtime_action_create", "downtime action", MAX_PENDING_PER_CONNECTION
    )


def test_find_by_idempotency_key_per_connection(gm_connection, other_club_gm_connection, club):
    """Idempotency lookup is per connection."""
    connection = gm_connection[0]
    other_connection = other_club_gm_connection[0]

    change = ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="shop_create",
        payload={"name": "Shop"},
        idempotency_key="key-1",
        status=ProposedChange.Status.PENDING,
    )

    assert find_by_idempotency_key(connection, "key-1") == change
    assert find_by_idempotency_key(other_connection, "key-1") is None
    assert find_by_idempotency_key(connection, "") is None
    assert find_by_idempotency_key(connection, "nonexistent") is None


def test_coin_range_sentence_exists():
    """COIN_RANGE_SENTENCE constant exists and states the conversion."""
    from agent_access.mcp.limits import COIN_RANGE_SENTENCE

    assert isinstance(COIN_RANGE_SENTENCE, str)
    assert "5 gp = 500 cp" in COIN_RANGE_SENTENCE
    assert "1 pp = 1,000 cp" in COIN_RANGE_SENTENCE


def test_limits_keys_unchanged_no_coin_range_key_added():
    """LIMITS keys are unchanged; no coin_range key was added."""
    expected = {
        "max_name",
        "max_option_name",
        "max_description",
        "max_text",
        "max_tag_name",
        "max_note",
        "max_idempotency_key",
        "max_pending_per_connection",
        "max_stock_lines",
        "max_choice_label",
        "max_enchantment_lines",
        "max_starting_lines",
        "max_line_quantity",
        "max_choice_group",
        "starting_level_min",
        "starting_level_max",
        "magic_bands",
        "max_limit",
        "max_spell_description",
        "max_spell_scaling_text",
        "max_spell_classes",
        "spell_level_max",
        "default_list_limit",
        "min_cost",
        "max_entries",
        "max_entry_flavour",
        "max_entry_items",
        "statuses",
        "change_statuses",
        "list_status_all",
        "magic_types",
        "rarities",
        "max_symbol",
        "max_unit_name",
        "max_int",
        "max_slots",
        "max_slot_options",
        "max_bundle_children",
        "max_terrain_tiles",
        "terrains",
        "bands",
        "shop_colors",
        "shop_silhouettes",
        "shop_buildings",
        "buildings",
        "coin_units",
        "max_subclass_features",
        "editions",
    }
    assert set(LIMITS.keys()) == expected
    assert "coin_range" not in LIMITS
    assert "coins_min_cp" not in LIMITS
    assert "coins_max_cp" not in LIMITS
    assert "coins_round_cp" not in LIMITS


@pytest.mark.story("A58")
def test_enchantment_limits_match_the_change_kinds():
    from agent_access.change_kinds import enchantment, shop_enchantment_lines
    from agent_access.mcp.limits import MAX_CHOICE_LABEL, MAX_ENCHANTMENT_LINES

    assert MAX_CHOICE_LABEL == enchantment.MAX_CHOICE_LABEL == 100
    assert MAX_ENCHANTMENT_LINES == shop_enchantment_lines.MAX_ENCHANTMENT_LINES
    assert LIMITS["max_choice_label"] == 100
    assert LIMITS["max_enchantment_lines"] == MAX_ENCHANTMENT_LINES


@pytest.mark.story("A91")
def test_max_entry_flavour_matches_model_field():
    from downtime.models import DowntimeEntry

    assert MAX_ENTRY_FLAVOUR == DowntimeEntry._meta.get_field("flavour").max_length
