"""Tests for bundle starting equipment children (A20, A31, A51).

Covers:
- flat_to_children with starting_entries
- validate overlap rule for starting children
- _child_name for starting children
- ordered_children puts starting children last
- propose_bundle with starting_entries parameter
- update_pending_proposal with starting_entries flat key
"""

import pytest
from django.test import TestCase
from agent_access.change_kinds.bundle import (
    flat_to_children,
    validate,
    _child_name,
    ordered_children,
)
from agent_access.models import ProposedChange
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds import ChangeInvalid


class TestFlatToChildrenStartingEntries:
    """Tests for flat_to_children with starting_entries."""

    def test_starting_entries_class_entry(self):
        """Test starting_entries with starting_class_entry kind."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_class_entry",
                    "temp_id": "$starting1",
                    "template": "fighter",
                    "class_name": "Longsword",
                }
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 1
        assert children[0]["kind"] == "starting_class_entry"
        assert children[0]["temp_id"] == "$starting1"
        assert children[0]["payload"]["template"] == "fighter"
        assert children[0]["payload"]["class_name"] == "Longsword"

    def test_starting_entries_background_entry(self):
        """Test starting_entries with starting_background_entry kind."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_background_entry",
                    "temp_id": "$starting1",
                    "template": "soldier",
                    "background": "Chain Mail",
                }
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 1
        assert children[0]["kind"] == "starting_background_entry"
        assert children[0]["payload"]["template"] == "soldier"
        assert children[0]["payload"]["background"] == "Chain Mail"

    def test_starting_entries_level_grant(self):
        """Test starting_entries with starting_level_grant kind."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_level_grant",
                    "temp_id": "$starting1",
                    "template": "fighter",
                    "min_level": 1,
                    "max_level": 4,
                }
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 1
        assert children[0]["kind"] == "starting_level_grant"
        assert children[0]["payload"]["min_level"] == 1
        assert children[0]["payload"]["max_level"] == 4

    def test_starting_entries_magic_entitlement(self):
        """Test starting_entries with starting_magic_entitlement kind."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_magic_entitlement",
                    "temp_id": "$starting1",
                    "template": "wizard",
                    "min_level": 1,
                    "max_level": 2,
                }
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 1
        assert children[0]["kind"] == "starting_magic_entitlement"

    def test_starting_entries_remove_kinds(self):
        """Test starting_entries with remove kinds."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_class_entry_remove",
                    "temp_id": "$starting1",
                    "template": "fighter",
                    "class_name": "Longsword",
                },
                {
                    "kind": "starting_background_entry_remove",
                    "temp_id": "$starting2",
                    "template": "soldier",
                    "background": "Chain Mail",
                },
                {
                    "kind": "starting_level_remove",
                    "temp_id": "$starting3",
                    "template": "fighter",
                    "min_level": 1,
                    "max_level": 4,
                },
                {
                    "kind": "starting_magic_remove",
                    "temp_id": "$starting4",
                    "template": "wizard",
                    "min_level": 1,
                    "max_level": 2,
                },
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 4
        kinds = {c["kind"] for c in children}
        assert kinds == {
            "starting_class_entry_remove",
            "starting_background_entry_remove",
            "starting_level_remove",
            "starting_magic_remove",
        }

    def test_starting_entries_default_temp_id(self):
        """Test starting_entries assigns default temp_id."""
        flat = {
            "starting_entries": [
                {"kind": "starting_class_entry", "template": "fighter", "class_name": "Longsword"},
                {"kind": "starting_background_entry", "template": "soldier", "background": "Chain Mail"},
            ]
        }
        children = flat_to_children(flat)
        assert children[0]["temp_id"] == "$starting1"
        assert children[1]["temp_id"] == "$starting2"

    def test_starting_entries_invalid_kind(self):
        """Test starting_entries rejects invalid kind."""
        flat = {
            "starting_entries": [
                {"kind": "invalid_kind", "payload": {}}
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "invalid_kind" in str(exc.value)

    def test_starting_entries_missing_kind(self):
        """Test starting_entries requires kind field."""
        flat = {
            "starting_entries": [
                {"payload": {"template": "fighter"}}
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "kind is required" in str(exc.value)

    def test_starting_entries_not_list(self):
        """Test starting_entries must be a list."""
        flat = {
            "starting_entries": "not a list"
        }
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "starting_entries must be a list" in str(exc.value)

    def test_starting_entries_order_last(self):
        """Test starting_entries are added last in the children list."""
        flat = {
            "items": [{"temp_id": "$item1", "name": "Test Item"}],
            "starting_entries": [{"kind": "starting_class_entry", "template": "fighter", "class_name": "Longsword"}],
            "shops": [{"temp_id": "$shop1", "name": "Test Shop"}],
        }
        children = flat_to_children(flat)
        # Order: items, shops, starting_entries
        assert children[0]["kind"] == "item_create"
        assert children[1]["kind"] == "shop_create"
        assert children[2]["kind"] == "starting_class_entry"


@pytest.mark.django_db
class TestValidateStartingOverlap:
    """Tests for overlap rule in validate for starting children."""

    def test_overlap_same_class_entry_same_template_and_name(self, se_club):
        """Two starting_class_entry on same template and class name should overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_background_entry_same_template_and_name(self, se_club):
        """Two starting_background_entry on same template and background name should overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_background_entry",
                    "payload": {"template": "soldier", "background": "Chain Mail"},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_background_entry",
                    "payload": {"template": "soldier", "background": "Chain Mail"},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_level_grant_same_template_and_range(self, se_club):
        """Two starting_level_grant on same template and level range should overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_level_grant",
                    "payload": {"template": "fighter", "min_level": 1, "max_level": 4},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_level_grant",
                    "payload": {"template": "fighter", "min_level": 1, "max_level": 4},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_magic_entitlement_same_template_and_range(self, se_club):
        """Two starting_magic_entitlement on same template and level range should overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_magic_entitlement",
                    "payload": {"template": "wizard", "min_level": 1, "max_level": 2},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_magic_entitlement",
                    "payload": {"template": "wizard", "min_level": 1, "max_level": 2},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_no_overlap_different_class_names(self, se_club):
        """Different class names on same template should not overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Fighter", "min_level": 1, "max_level": 4, "coins_cp": 1000, "lines": []},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Wizard", "min_level": 1, "max_level": 4, "coins_cp": 1000, "lines": []},
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_no_overlap_different_templates(self, se_club):
        """Same class name on different templates should not overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword", "min_level": 1, "max_level": 4, "coins_cp": 1000, "lines": []},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {"template": "paladin", "class_name": "Longsword", "min_level": 1, "max_level": 4, "coins_cp": 1000, "lines": []},
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_no_overlap_different_level_ranges(self, se_club):
        """Different level ranges on same template should not overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_level_grant",
                    "payload": {"template": "fighter", "min_level": 1, "max_level": 4, "coins_cp": 1000},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_level_grant",
                    "payload": {"template": "fighter", "min_level": 5, "max_level": 8, "coins_cp": 1000},
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_overlap_mixed_class_and_background(self, se_club):
        """Class and background entries are checked separately."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword", "min_level": 1, "max_level": 4, "coins_cp": 1000, "lines": []},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_background_entry",
                    "payload": {"template": "fighter", "background": "Chain Mail", "coins_cp": 1000, "lines": []},
                },
            ]
        }
        # Should not raise - different kinds
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_overlap_remove_vs_add(self, se_club):
        """Remove and add on same template/name should overlap."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry_remove",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)


class TestChildNameStarting:
    """Tests for _child_name with starting children."""

    def test_child_name_class_entry(self):
        """_child_name for starting_class_entry."""
        class Child:
            kind = "starting_class_entry"
            payload = {"template": "fighter", "class_name": "Longsword"}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting add fighter -> Longsword"

    def test_child_name_class_entry_remove(self):
        """_child_name for starting_class_entry_remove."""
        class Child:
            kind = "starting_class_entry_remove"
            payload = {"template": "fighter", "class_name": "Longsword"}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting remove fighter -> Longsword"

    def test_child_name_background_entry(self):
        """_child_name for starting_background_entry."""
        class Child:
            kind = "starting_background_entry"
            payload = {"template": "soldier", "background": "Chain Mail"}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting add soldier -> Chain Mail"

    def test_child_name_background_entry_remove(self):
        """_child_name for starting_background_entry_remove."""
        class Child:
            kind = "starting_background_entry_remove"
            payload = {"template": "soldier", "background": "Chain Mail"}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting remove soldier -> Chain Mail"

    def test_child_name_level_grant(self):
        """_child_name for starting_level_grant."""
        class Child:
            kind = "starting_level_grant"
            payload = {"template": "fighter", "min_level": 1, "max_level": 4}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting grant fighter levels 1-4"

    def test_child_name_level_remove(self):
        """_child_name for starting_level_remove."""
        class Child:
            kind = "starting_level_remove"
            payload = {"template": "fighter", "min_level": 1, "max_level": 4}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting remove fighter levels 1-4"

    def test_child_name_magic_entitlement(self):
        """_child_name for starting_magic_entitlement."""
        class Child:
            kind = "starting_magic_entitlement"
            payload = {"template": "wizard", "min_level": 1, "max_level": 2}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting grant wizard levels 1-2"

    def test_child_name_magic_remove(self):
        """_child_name for starting_magic_remove."""
        class Child:
            kind = "starting_magic_remove"
            payload = {"template": "wizard", "min_level": 1, "max_level": 2}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting remove wizard levels 1-2"

    def test_child_name_without_template(self):
        """_child_name works without template."""
        class Child:
            kind = "starting_class_entry"
            payload = {"class_name": "Longsword"}
            temp_id = "$starting1"
        assert _child_name(Child()) == "Starting add Longsword"


@pytest.mark.django_db
class TestOrderedChildrenStartingLast:
    """Tests for ordered_children putting starting children last."""

    def test_ordered_children_starting_last(self, se_connection):
        """Starting children should be ordered after non-starting children."""
        from django.db import transaction
        from agent_access.models import ProposedChange

        connection = se_connection
        club = connection.club

        with transaction.atomic():
            parent = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="bundle",
                payload={"name": "Test Bundle"},
                status=ProposedChange.Status.PENDING,
            )
            # Create non-starting children first
            item_child = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="item_create",
                payload={"name": "Test Item"},
                parent=parent,
                temp_id="$item1",
                status=ProposedChange.Status.PENDING,
            )
            shop_child = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="shop_create",
                payload={"name": "Test Shop"},
                parent=parent,
                temp_id="$shop1",
                status=ProposedChange.Status.PENDING,
            )
            # Create starting children
            starting1 = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="starting_class_entry",
                payload={"template": "fighter", "class_name": "Longsword"},
                parent=parent,
                temp_id="$starting1",
                status=ProposedChange.Status.PENDING,
            )
            starting2 = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="starting_background_entry",
                payload={"template": "soldier", "background": "Chain Mail"},
                parent=parent,
                temp_id="$starting2",
                status=ProposedChange.Status.PENDING,
            )

        ordered = ordered_children(parent)
        # Non-starting children should come first
        assert ordered[0].kind == "item_create"
        assert ordered[1].kind == "shop_create"
        # Starting children should come last
        assert ordered[2].kind in ("starting_class_entry", "starting_background_entry")
        assert ordered[3].kind in ("starting_class_entry", "starting_background_entry")


@pytest.mark.django_db
class TestProposeBundleStartingEntries:
    """Tests for propose_bundle with starting_entries parameter."""

    def test_propose_bundle_with_starting_entries(self, se_connection):
        """Test propose_bundle with starting_entries."""
        children = [
            {
                "temp_id": "$starting1",
                "kind": "starting_class_entry",
                "payload": {"template": "fighter", "class_name": "Longsword"},
            },
        ]
        change, created = propose_bundle_svc(se_connection, children, name="Test Bundle")
        assert created
        assert change.kind == "bundle"
        assert change.children.count() == 1
        child = change.children.first()
        assert child.kind == "starting_class_entry"
        assert child.payload["template"] == "fighter"
        assert child.payload["class_name"] == "Longsword"


@pytest.mark.django_db
class TestUpdatePendingProposalStartingEntries:
    """Tests for update_pending_proposal with starting_entries flat key."""

    def test_update_pending_with_starting_entries(self, se_connection):
        """Test update_pending_proposal with starting_entries."""
        from agent_access.services.pending_update import update_pending

        # First create a bundle
        children = [
            {"temp_id": "$item1", "kind": "item_create", "payload": {"name": "Test Item"}},
        ]
        change, _ = propose_bundle_svc(se_connection, children, name="Original Bundle")

        # Update with starting_entries
        raw = {
            "starting_entries": [
                {"kind": "starting_class_entry", "temp_id": "$starting1", "payload": {"template": "fighter", "class_name": "Longsword"}},
            ]
        }
        from django.db import transaction
        with transaction.atomic():
            updated_change, changed = update_pending(se_connection, change.pk, raw, note="Added starting entry")
        assert changed
        assert updated_change.children.filter(kind="starting_class_entry").exists()


@pytest.mark.django_db
class TestBundleStartingIntegration:
    """Integration tests for starting equipment in bundles."""

    def test_full_bundle_with_starting_entries(self, se_connection):
        """Test a full bundle with items, shops, and starting entries."""
        children = [
            {"temp_id": "$item1", "kind": "item_create", "payload": {"name": "Longsword"}},
            {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "Test Shop"}},
            {"temp_id": "$stock1", "kind": "shop_stock_update", "payload": {
                "shop_ref": "$shop1",
                "lines": [{"item_ref": "$item1", "quantity": 10}]
            }},
            {"temp_id": "$starting1", "kind": "starting_class_entry", "payload": {"template": "fighter", "class_name": "Longsword"}},
            {"temp_id": "$starting2", "kind": "starting_level_grant", "payload": {"template": "fighter", "min_level": 1, "max_level": 4}},
        ]
        change, created = propose_bundle_svc(se_connection, children, name="Full Bundle")
        assert created
        assert change.children.count() == 5

        # Verify order: items, shops, stock, starting entries
        ordered_kinds = [c.kind for c in change.children.order_by("id")]
        assert ordered_kinds == [
            "item_create",
            "shop_create",
            "shop_stock_update",
            "starting_class_entry",
            "starting_level_grant",
        ]

    def test_bundle_with_starting_entries_overlap_rejected(self, se_club):
        """Test bundle with overlapping starting entries is rejected."""
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {"template": "fighter", "class_name": "Longsword"},
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)