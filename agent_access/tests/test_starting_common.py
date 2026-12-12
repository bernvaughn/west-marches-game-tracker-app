"""Tests for starting_common helpers."""

import pytest

from agent_access.change_kinds.base import ChangeInvalid
from agent_access.change_kinds.starting_common import (
    Band,
    format_cp,
    group_level_bands,
    lookup_background,
    lookup_class,
    restore_entry,
    review_context,
    validate_lines,
)
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
)

# --- Template resolution --------------------------------------------------------


@pytest.mark.django_db
def test_resolve_template_blank_uses_active(se_club, se_active_template, se_inactive_template):
    from agent_access.change_kinds.starting_common import resolve_template

    result = resolve_template(se_club, "")
    assert result["template"] == se_active_template
    assert result["template_id"] == se_active_template.pk
    assert result["template_name"] == se_active_template.name
    assert result["active_template_id"] == se_active_template.pk


@pytest.mark.django_db
def test_resolve_template_named_case_insensitive(se_club, se_active_template, se_inactive_template):
    from agent_access.change_kinds.starting_common import resolve_template

    result = resolve_template(se_club, "inactive template")
    assert result["template"] == se_inactive_template
    assert result["template_id"] == se_inactive_template.pk
    assert result["template_name"] == se_inactive_template.name
    assert result["active_template_id"] == se_active_template.pk


@pytest.mark.django_db
def test_resolve_template_unknown_lists_names(se_club, se_active_template):
    from agent_access.change_kinds.starting_common import resolve_template

    with pytest.raises(ChangeInvalid) as exc:
        resolve_template(se_club, "Unknown")
    assert "Unknown starting equipment template" in str(exc.value)
    assert "Active Template" in str(exc.value)


@pytest.mark.django_db
def test_resolve_template_no_active_refuses(se_club, se_inactive_template):
    """When no template is active and name not given, refuse and list names."""
    from agent_access.change_kinds.starting_common import resolve_template

    se_inactive_template.is_active = False
    se_inactive_template.save()

    with pytest.raises(ChangeInvalid) as exc:
        resolve_template(se_club, "")
    assert "no active starting equipment template" in str(exc.value).lower()
    assert "Inactive Template" in str(exc.value)


@pytest.mark.django_db
def test_resolve_template_other_club_not_visible(se_club, se_other_club, se_active_template):
    from agent_access.change_kinds.starting_common import resolve_template

    with pytest.raises(ChangeInvalid) as exc:
        resolve_template(se_other_club, "Active Template")
    assert "unknown" in str(exc.value).lower()


# --- Class and background lookup ------------------------------------------------


@pytest.mark.django_db
def test_lookup_class_found(se_club, se_class_fighter):
    cls = lookup_class(se_club, "fighter")
    assert cls == se_class_fighter


@pytest.mark.django_db
def test_lookup_class_unknown_refuses(se_club):
    with pytest.raises(ChangeInvalid) as exc:
        lookup_class(se_club, "Unknown")
    assert 'no active class "Unknown"' in str(exc.value)


@pytest.mark.django_db
def test_lookup_class_inactive_refuses(se_club, se_class_fighter):
    se_class_fighter.is_active = False
    se_class_fighter.save()
    with pytest.raises(ChangeInvalid) as exc:
        lookup_class(se_club, "Fighter")
    assert 'no active class "Fighter"' in str(exc.value)


@pytest.mark.django_db
def test_lookup_background_found(se_club, se_bg_acolyte):
    bg = lookup_background(se_club, "acolyte")
    assert bg == se_bg_acolyte


@pytest.mark.django_db
def test_lookup_background_unknown_refuses(se_club):
    with pytest.raises(ChangeInvalid) as exc:
        lookup_background(se_club, "Unknown")
    assert 'no active background "Unknown"' in str(exc.value)


# --- Line validation ------------------------------------------------------------


@pytest.mark.django_db
def test_validate_lines_basic(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "quantity": 1}]
    cleaned = validate_lines(se_club, lines)
    assert cleaned == [{"item_id": se_item_sword.pk, "quantity": 1}]


@pytest.mark.django_db
def test_validate_lines_with_choice_group(se_club, se_item_sword, se_item_armor):
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"},
        {"item_id": se_item_armor.pk, "quantity": 1, "choice_group": "weapon"},
    ]
    cleaned = validate_lines(se_club, lines)
    assert len(cleaned) == 2
    assert all("choice_group" in c for c in cleaned)


@pytest.mark.django_db
def test_validate_lines_choice_group_max_50_chars(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "x" * 51}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "at most 50 characters" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_quantity_bounds(se_club, se_item_sword):
    # 0 is invalid
    with pytest.raises(ChangeInvalid):
        validate_lines(se_club, [{"item_id": se_item_sword.pk, "quantity": 0}])
    # 1 is valid
    validate_lines(se_club, [{"item_id": se_item_sword.pk, "quantity": 1}])
    # 99 is valid
    validate_lines(se_club, [{"item_id": se_item_sword.pk, "quantity": 99}])
    # 100 is invalid
    with pytest.raises(ChangeInvalid):
        validate_lines(se_club, [{"item_id": se_item_sword.pk, "quantity": 100}])


@pytest.mark.django_db
def test_validate_lines_bool_quantity_refused(se_club, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, [{"item_id": se_item_sword.pk, "quantity": True}])
    assert "quantity must be an integer" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_max_50(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "quantity": 1} for _ in range(50)]
    cleaned = validate_lines(se_club, lines)
    assert len(cleaned) == 50

    lines = [{"item_id": se_item_sword.pk, "quantity": 1} for _ in range(51)]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "At most 50 lines" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_group_needs_two_plus(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "needs at least 2 lines" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_duplicate_in_group_refused(se_club, se_item_sword):
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"},
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "appears twice" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_retired_refused(se_club, se_item_retired):
    lines = [{"item_id": se_item_retired.pk, "quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "is retired" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_unknown_id_refused(se_club):
    lines = [{"item_id": 99999, "quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "unknown item id" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_item_id_and_ref_both_refused(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "item_ref": "$temp1", "quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "both item_id and item_ref" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_neither_id_nor_ref_refused(se_club):
    lines = [{"quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "requires item_id or item_ref" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_bad_ref_refused(se_club):
    lines = [{"item_ref": "not-a-ref", "quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "must match" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_choice_group_null_is_blank(se_club, se_item_sword):
    # choice_group: null is treated as blank (no group), not a TypeError
    lines = [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": None}]
    cleaned = validate_lines(se_club, lines)
    assert cleaned == [{"item_id": se_item_sword.pk, "quantity": 1}]


@pytest.mark.django_db
def test_validate_lines_choice_group_non_string_refused(se_club, se_item_sword):
    lines = [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": 5}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "must be a string" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_group_of_one_ref_refused(se_club):
    # A choice group made of a single item_ref line is still too small
    lines = [{"item_ref": "$weapon", "quantity": 1, "choice_group": "weapon"}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "needs at least 2 lines" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_duplicate_ref_in_group_refused(se_club, se_item_sword):
    # The same item_ref twice in one group is a duplicate
    lines = [
        {"item_ref": "$weapon", "quantity": 1, "choice_group": "weapon"},
        {"item_ref": "$weapon", "quantity": 2, "choice_group": "weapon"},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "appears twice" in str(exc.value)


@pytest.mark.django_db
def test_validate_lines_mixed_id_and_ref_group_ok(se_club, se_item_sword):
    # A group with one item_id line and one item_ref line has 2 lines: valid
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"},
        {"item_ref": "$other", "quantity": 1, "choice_group": "weapon"},
    ]
    cleaned = validate_lines(se_club, lines)
    assert len(cleaned) == 2


@pytest.mark.django_db
def test_validate_lines_string_item_id_refused_before_lookup(se_club):
    # A non-numeric item_id must be refused as an int error, never reach pk__in
    lines = [{"item_id": "abc", "quantity": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        validate_lines(se_club, lines)
    assert "item_id must be an integer" in str(exc.value)


# --- Entry snapshot / equality / restore ----------------------------------------


@pytest.mark.django_db
def test_entry_snapshot_class(
    se_club, se_active_template, se_class_fighter, se_item_sword, se_item_armor
):
    from agent_access.change_kinds.starting_common import CLASS_SPEC, entry_snapshot

    entry = StartingEquipmentClassEntry.objects.create(
        template=se_active_template,
        class_option=se_class_fighter,
        min_level=1,
        max_level=20,
        coins_cp=1000,
    )
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=se_item_sword, quantity=1)
    StartingEquipmentClassLine.objects.create(
        class_entry=entry, item=se_item_armor, quantity=1, is_choice=True, choice_group="armor"
    )

    snap = entry_snapshot(entry, CLASS_SPEC)
    assert snap["name"] == "Fighter"
    assert snap["coins_cp"] == 1000
    assert snap["min_level"] == 1
    assert snap["max_level"] == 20
    assert len(snap["lines"]) == 2
    # Lines sorted by choice_group then id
    assert snap["lines"][0]["item_id"] == se_item_sword.pk
    assert snap["lines"][0]["choice_group"] == ""
    assert snap["lines"][1]["item_id"] == se_item_armor.pk
    assert snap["lines"][1]["choice_group"] == "armor"


@pytest.mark.django_db
def test_entries_equal_ignores_line_order(
    se_club, se_active_template, se_class_fighter, se_item_sword, se_item_armor
):
    from agent_access.change_kinds.starting_common import CLASS_SPEC, entries_equal, entry_snapshot

    entry1 = StartingEquipmentClassEntry.objects.create(
        template=se_active_template,
        class_option=se_class_fighter,
        min_level=1,
        max_level=20,
        coins_cp=1000,
    )
    StartingEquipmentClassLine.objects.create(class_entry=entry1, item=se_item_sword, quantity=1)
    StartingEquipmentClassLine.objects.create(class_entry=entry1, item=se_item_armor, quantity=1)

    entry2 = StartingEquipmentClassEntry.objects.create(
        template=se_active_template,
        class_option=se_class_fighter,
        min_level=1,
        max_level=20,
        coins_cp=1000,
    )
    # Different order
    StartingEquipmentClassLine.objects.create(class_entry=entry2, item=se_item_armor, quantity=1)
    StartingEquipmentClassLine.objects.create(class_entry=entry2, item=se_item_sword, quantity=1)

    snap1 = entry_snapshot(entry1, CLASS_SPEC)
    snap2 = entry_snapshot(entry2, CLASS_SPEC)
    assert entries_equal(snap1, snap2)


@pytest.mark.django_db
def test_restore_entry_creates_new(se_club, se_active_template, se_class_fighter, se_item_sword):
    from agent_access.change_kinds.starting_common import CLASS_SPEC

    snap = {
        "name": "Fighter",
        "min_level": 1,
        "max_level": 20,
        "coins_cp": 1000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": ""}],
    }
    entry = restore_entry(se_active_template, CLASS_SPEC, snap)
    assert entry.pk is not None
    assert entry.class_option == se_class_fighter
    assert entry.min_level == 1
    assert entry.max_level == 20
    assert entry.coins_cp == 1000
    assert entry.lines.count() == 1
    line = entry.lines.first()
    assert line.item == se_item_sword
    assert line.quantity == 1
    assert line.is_choice is False


@pytest.mark.django_db
def test_restore_entry_updates_existing(
    se_club, se_active_template, se_class_fighter, se_item_sword, se_item_armor
):
    from agent_access.change_kinds.starting_common import CLASS_SPEC

    entry = StartingEquipmentClassEntry.objects.create(
        template=se_active_template,
        class_option=se_class_fighter,
        min_level=1,
        max_level=10,
        coins_cp=500,
    )
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=se_item_sword, quantity=2)

    snap = {
        "name": "Fighter",
        "min_level": 5,
        "max_level": 15,
        "coins_cp": 2000,
        "lines": [{"item_id": se_item_armor.pk, "quantity": 3, "choice_group": "armor"}],
    }
    restored = restore_entry(se_active_template, CLASS_SPEC, snap, entry=entry)
    assert restored == entry
    assert restored.min_level == 5
    assert restored.max_level == 15
    assert restored.coins_cp == 2000
    assert restored.lines.count() == 1
    line = restored.lines.first()
    assert line.item == se_item_armor
    assert line.quantity == 3
    assert line.is_choice is True
    assert line.choice_group == "armor"


# --- Level band grouping --------------------------------------------------------


def test_group_level_bands_all_equal():
    rows = [
        {"level": 2, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 3, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 4, "coins_cp": 1000, "coin_bag_id": 1},
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 1
    assert bands[0] == Band(2, 4, 1000, 1)


def test_group_level_bands_split_by_coins():
    rows = [
        {"level": 2, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 3, "coins_cp": 2000, "coin_bag_id": 1},
        {"level": 4, "coins_cp": 2000, "coin_bag_id": 1},
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 2
    assert bands[0] == Band(2, 2, 1000, 1)
    assert bands[1] == Band(3, 4, 2000, 1)


def test_group_level_bands_split_by_bag():
    rows = [
        {"level": 2, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 3, "coins_cp": 1000, "coin_bag_id": 2},
        {"level": 4, "coins_cp": 1000, "coin_bag_id": 2},
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 2
    assert bands[0] == Band(2, 2, 1000, 1)
    assert bands[1] == Band(3, 4, 1000, 2)


def test_group_level_bands_gap_starts_new():
    rows = [
        {"level": 2, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 4, "coins_cp": 1000, "coin_bag_id": 1},
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 2
    assert bands[0] == Band(2, 2, 1000, 1)
    assert bands[1] == Band(4, 4, 1000, 1)


def test_group_level_bands_unsorted_input():
    rows = [
        {"level": 4, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 2, "coins_cp": 1000, "coin_bag_id": 1},
        {"level": 3, "coins_cp": 1000, "coin_bag_id": 1},
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 1
    assert bands[0] == Band(2, 4, 1000, 1)


def test_group_level_bands_empty():
    assert group_level_bands([]) == []


def test_group_level_bands_with_model_instances(se_active_template):
    rows = [
        StartingEquipmentLevelCoins(
            template=se_active_template, level=2, coins_cp=1000, coin_bag_id=1
        ),
        StartingEquipmentLevelCoins(
            template=se_active_template, level=3, coins_cp=1000, coin_bag_id=1
        ),
    ]
    bands = group_level_bands(rows)
    assert len(bands) == 1
    assert bands[0] == Band(2, 3, 1000, 1)


# --- Coin formatter -------------------------------------------------------------


def test_format_cp_zero():
    assert format_cp(0) == "0 cp"


def test_format_cp_under_1_gp():
    # 50 cp = 5 sp
    assert format_cp(50) == "50 cp (5 sp)"
    # 1 cp: breakdown repeats the raw value, so no bracket
    assert format_cp(1) == "1 cp"


def test_format_cp_exact_gp():
    # 100 cp = 1 gp
    assert format_cp(100) == "100 cp (1 gp)"
    # 500 cp = 5 gp
    assert format_cp(500) == "500 cp (5 gp)"


def test_format_cp_mixed():
    # 1550 cp = 15 gp 5 sp
    assert format_cp(1550) == "1,550 cp (15 gp 5 sp)"
    # 100000 cp = 1000 gp
    assert format_cp(100000) == "100,000 cp (1,000 gp)"


def test_format_cp_negative():
    assert format_cp(-500) == "-500 cp (5 gp)"


# --- Review context -------------------------------------------------------------


@pytest.mark.django_db
def test_review_context_not_active_notice(
    se_club, se_connection, se_active_template, se_inactive_template
):
    from agent_access.models import ProposedChange

    # Proposal for inactive template
    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_class_entry",
        payload={
            "template_id": se_inactive_template.pk,
            "template_name": se_inactive_template.name,
        },
    )
    ctx = review_context(change, [], [])
    assert ctx["not_active"] is True
    assert ctx["active_changed"] is False


@pytest.mark.django_db
def test_review_context_active_changed_notice(
    se_club, se_connection, se_active_template, se_inactive_template
):
    from agent_access.models import ProposedChange

    # Proposal made when active_template was the active one, but now inactive is active
    se_inactive_template.is_active = True
    se_inactive_template.save()
    se_active_template.is_active = False
    se_active_template.save()

    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_class_entry",
        payload={
            "template_id": se_active_template.pk,
            "template_name": se_active_template.name,
            "active_template_id": se_active_template.pk,  # was active at proposal time
        },
    )
    ctx = review_context(change, [], [])
    assert ctx["not_active"] is True  # stored template is not active now
    assert ctx["active_changed"] is True  # active template changed after proposal


# Need to import Club for fixtures
