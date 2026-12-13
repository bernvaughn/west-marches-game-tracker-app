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

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import (
    _child_name,
    flat_to_children,
    ordered_children,
    validate,
)
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from starting_equipment.models import StartingEquipmentTemplate


def _create_templates(club):
    """Create starting equipment templates for tests."""
    templates = {}
    for name in ["fighter", "paladin", "soldier", "wizard"]:
        templates[name] = StartingEquipmentTemplate.objects.create(
            club=club, name=name, is_active=True, description=f"{name} template"
        )
    return templates


# Helper to create a valid class entry payload
def _valid_class_entry_payload(item_id):
    return {
        "template": "fighter",
        "class_name": "Fighter",
        "min_level": 2,
        "max_level": 4,
        "coins_cp": 1000,
        "lines": [{"item_id": item_id, "quantity": 1}],
    }


# Helper to create a valid background entry payload
def _valid_background_entry_payload(item_id):
    return {
        "template": "soldier",
        "background": "Acolyte",
        "coins_cp": 1000,
        "lines": [{"item_id": item_id, "quantity": 1}],
    }


# Helper to create a valid level grant payload
def _valid_level_grant_payload():
    return {
        "template": "fighter",
        "min_level": 2,
        "max_level": 4,
        "coins_cp": 1000,
    }


# Helper to create a valid magic entitlement payload
def _valid_magic_entitlement_payload():
    return {
        "template": "wizard",
        "min_level": 2,
        "max_level": 4,
        "rarities": [],
    }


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
                    "min_level": 2,
                    "max_level": 4,
                }
            ]
        }
        children = flat_to_children(flat)
        assert len(children) == 1
        assert children[0]["kind"] == "starting_level_grant"
        assert children[0]["payload"]["min_level"] == 2
        assert children[0]["payload"]["max_level"] == 4

    def test_starting_entries_magic_entitlement(self):
        """Test starting_entries with starting_magic_entitlement kind."""
        flat = {
            "starting_entries": [
                {
                    "kind": "starting_magic_entitlement",
                    "temp_id": "$starting1",
                    "template": "wizard",
                    "min_level": 2,
                    "max_level": 4,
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
                    "min_level": 2,
                    "max_level": 4,
                },
                {
                    "kind": "starting_magic_remove",
                    "temp_id": "$starting4",
                    "template": "wizard",
                    "min_level": 2,
                    "max_level": 4,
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
                {
                    "kind": "starting_background_entry",
                    "template": "soldier",
                    "background": "Chain Mail",
                },
            ]
        }
        children = flat_to_children(flat)
        assert children[0]["temp_id"] == "$starting1"
        assert children[1]["temp_id"] == "$starting2"

    def test_starting_entries_invalid_kind(self):
        """Test starting_entries rejects invalid kind."""
        flat = {"starting_entries": [{"kind": "invalid_kind", "payload": {}}]}
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "invalid_kind" in str(exc.value)

    def test_starting_entries_missing_kind(self):
        """Test starting_entries requires kind field."""
        flat = {"starting_entries": [{"payload": {"template": "fighter"}}]}
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "kind is required" in str(exc.value)

    def test_starting_entries_not_list(self):
        """Test starting_entries must be a list."""
        flat = {"starting_entries": "not a list"}
        with pytest.raises(ChangeInvalid) as exc:
            flat_to_children(flat)
        assert "starting_entries must be a list" in str(exc.value)

    def test_starting_entries_order_last(self):
        """Test starting_entries are added last in the children list."""
        flat = {
            "items": [{"temp_id": "$item1", "name": "Test Item"}],
            "starting_entries": [
                {"kind": "starting_class_entry", "template": "fighter", "class_name": "Longsword"}
            ],
            "shops": [{"temp_id": "$shop1", "name": "Test Shop"}],
        }
        children = flat_to_children(flat)
        # Order: items, shops, starting_entries
        assert children[0]["kind"] == "item_create"
        assert children[1]["kind"] == "shop_create"
        assert children[2]["kind"] == "starting_class_entry"


class TestValidateStartingOverlap:
    """Tests for overlap rule in validate for starting children."""

    def test_overlap_same_class_entry_same_template_and_name(self, se_club, se_item_sword):
        """Two starting_class_entry on same template and class name should overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_background_entry_same_template_and_name(self, se_club, se_item_armor):
        """Two starting_background_entry on same template and background name should overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_background_entry",
                    "payload": {
                        "template": "soldier",
                        "background": "Acolyte",
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_background_entry",
                    "payload": {
                        "template": "soldier",
                        "background": "Acolyte",
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
                    },
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_level_grant_same_template_and_range(self, se_club):
        """Two starting_level_grant on same template and level range should overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_level_grant",
                    "payload": {
                        "template": "fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_level_grant",
                    "payload": {
                        "template": "fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                    },
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_overlap_same_magic_entitlement_same_template_and_range(self, se_club):
        """Two starting_magic_entitlement on same template and level range should overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_magic_entitlement",
                    "payload": {
                        "template": "wizard",
                        "min_level": 2,
                        "max_level": 4,
                        "rarities": [],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_magic_entitlement",
                    "payload": {
                        "template": "wizard",
                        "min_level": 2,
                        "max_level": 4,
                        "rarities": [],
                    },
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)

    def test_no_overlap_different_class_names(self, se_club, se_item_sword):
        """Different class names on same template should not overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Wizard",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_no_overlap_different_templates(self, se_club, se_item_sword):
        """Same class name on different templates should not overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "paladin",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_no_overlap_different_level_ranges(self, se_club):
        """Different level ranges on same template should not overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_level_grant",
                    "payload": {
                        "template": "fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_level_grant",
                    "payload": {
                        "template": "fighter",
                        "min_level": 5,
                        "max_level": 8,
                        "coins_cp": 1000,
                    },
                },
            ]
        }
        # Should not raise
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_overlap_mixed_class_and_background(self, se_club, se_item_sword, se_item_armor):
        """Class and background entries are checked separately."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_background_entry",
                    "payload": {
                        "template": "soldier",
                        "background": "Acolyte",
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
                    },
                },
            ]
        }
        # Should not raise - different kinds
        result = validate(se_club, raw)
        assert len(result["children"]) == 2

    def test_overlap_remove_vs_add(self, se_club, se_item_sword):
        """Remove and add on same template/name should overlap."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry_remove",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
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

    def test_ordered_children_starting_last(self, se_connection, se_item_sword, se_item_armor):
        """Starting children should be ordered after non-starting children."""
        from django.db import transaction

        connection = se_connection
        club = connection.club
        _create_templates(club)

        with transaction.atomic():
            parent = ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="bundle",
                payload={"name": "Test Bundle"},
                status=ProposedChange.Status.PENDING,
            )
            # Create non-starting children first
            ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="item_create",
                payload={"name": "Test Item"},
                parent=parent,
                temp_id="$item1",
                status=ProposedChange.Status.PENDING,
            )
            ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="shop_create",
                payload={"name": "Test Shop"},
                parent=parent,
                temp_id="$shop1",
                status=ProposedChange.Status.PENDING,
            )
            # Create starting children
            ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="starting_class_entry",
                payload={
                    "template": "fighter",
                    "class_name": "Fighter",
                    "min_level": 2,
                    "max_level": 4,
                    "coins_cp": 1000,
                    "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                },
                parent=parent,
                temp_id="$starting1",
                status=ProposedChange.Status.PENDING,
            )
            ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind="starting_background_entry",
                payload={
                    "template": "soldier",
                    "background": "Acolyte",
                    "coins_cp": 1000,
                    "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
                },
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

    def test_propose_bundle_with_starting_entries(self, se_connection, se_item_sword):
        """Test propose_bundle with starting_entries."""
        _create_templates(se_connection.club)
        children = [
            {
                "temp_id": "$starting1",
                "kind": "starting_class_entry",
                "payload": {
                    "template": "fighter",
                    "class_name": "Fighter",
                    "min_level": 2,
                    "max_level": 4,
                    "coins_cp": 1000,
                    "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                },
            },
        ]
        change, created = propose_bundle_svc(se_connection, children, name="Test Bundle Starting")
        assert created
        assert change.kind == "bundle"
        assert change.children.count() == 1
        child = change.children.first()
        assert child.kind == "starting_class_entry"
        # The validated payload may have template_id/template_name instead of template
        assert (
            child.payload.get("template_name") == "fighter"
            or child.payload.get("template") == "fighter"
        )
        assert child.payload["class_name"] == "Fighter"


@pytest.mark.django_db
class TestUpdatePendingProposalStartingEntries:
    """Tests for update_pending_proposal with starting_entries flat key."""

    def test_update_pending_with_starting_entries(self, se_connection, se_item_sword):
        """Test update_pending_proposal with starting_entries."""
        from agent_access.services.pending_update import update_pending

        # First create a bundle
        _create_templates(se_connection.club)
        children = [
            {"temp_id": "$item1", "kind": "item_create", "payload": {"name": "Test Item Update"}},
        ]
        change, _ = propose_bundle_svc(se_connection, children, name="Original Bundle Update")

        # Update with starting_entries - flat format, not nested payload
        raw = {
            "starting_entries": [
                {
                    "kind": "starting_class_entry",
                    "temp_id": "$starting1",
                    "template": "fighter",
                    "class_name": "Fighter",
                    "min_level": 2,
                    "max_level": 4,
                    "coins_cp": 1000,
                    "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                },
            ]
        }
        from django.db import transaction

        with transaction.atomic():
            updated_change, changed = update_pending(
                se_connection, change.pk, raw, note="Added starting entry"
            )
        assert changed
        assert updated_change.children.filter(kind="starting_class_entry").exists()


@pytest.mark.django_db
class TestBundleStartingIntegration:
    """Integration tests for starting equipment in bundles."""

    def test_full_bundle_with_starting_entries(self, se_connection, se_item_sword):
        """Test a full bundle with items, shops, and starting entries."""
        _create_templates(se_connection.club)
        children = [
            {"temp_id": "$item1", "kind": "item_create", "payload": {"name": "Longsword Full"}},
            {"temp_id": "$shop1", "kind": "shop_create", "payload": {"name": "Test Shop"}},
            {
                "temp_id": "$stock1",
                "kind": "shop_stock_update",
                "payload": {
                    "shop_ref": "$shop1",
                    "lines": [{"item_ref": "$item1", "quantity": 10, "action": "add"}],
                },
            },
            {
                "temp_id": "$starting1",
                "kind": "starting_class_entry",
                "payload": {
                    "template": "fighter",
                    "class_name": "Fighter",
                    "min_level": 2,
                    "max_level": 4,
                    "coins_cp": 1000,
                    "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                },
            },
            {
                "temp_id": "$starting2",
                "kind": "starting_level_grant",
                "payload": {
                    "template": "fighter",
                    "min_level": 2,
                    "max_level": 4,
                    "coins_cp": 1000,
                },
            },
        ]
        change, created = propose_bundle_svc(se_connection, children, name="Full Bundle Starting")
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

    def test_bundle_with_starting_entries_overlap_rejected(self, se_club, se_item_sword):
        """Test bundle with overlapping starting entries is rejected."""
        _create_templates(se_club)
        raw = {
            "children": [
                {
                    "temp_id": "$starting1",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
                {
                    "temp_id": "$starting2",
                    "kind": "starting_class_entry",
                    "payload": {
                        "template": "fighter",
                        "class_name": "Fighter",
                        "min_level": 2,
                        "max_level": 4,
                        "coins_cp": 1000,
                        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
                    },
                },
            ]
        }
        with pytest.raises(ChangeInvalid) as exc:
            validate(se_club, raw)
        assert "overlap" in str(exc.value)
