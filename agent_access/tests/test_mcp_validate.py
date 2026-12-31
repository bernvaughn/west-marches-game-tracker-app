"""Tests for the validate and describe_mcp MCP tools (A24, A30)."""

from datetime import date

import pytest
from asgiref.sync import async_to_sync

from accounts.models import Membership, User
from agent_access.change_kinds import _KINDS, ChangeKind, all_kinds
from agent_access.mcp.limits import FIELD_LIMITS, LIMITS
from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import describe_all, describe_mcp
from agent_access.mcp.tools_validate import validate
from agent_access.models import ProposedChange
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import seed_default_options
from downtime.models import DowntimeAction
from items.models import Enchantment, Item, ItemTag
from player_characters.models import Character
from quests.models import Quest
from shops.models import Rotation, Shop
from spells.models import Spell
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db]


# --- Fixtures for sample payloads per kind ---

VALID_PAYLOADS = {
    "downtime_action_create": {
        "name": "Test Action",
        "description": "A test action",
        "cost": 5,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
    },
    "downtime_action_update": {
        "name": "Existing Action",
        "description": "Updated description",
    },
    "downtime_action_retire": {
        "name": "Existing Action",
        "end_date": "2026-06-01",
    },
    "shop_create": {
        "name": "Test Shop",
        "description": "A test shop",
        "keeper_name": "Keeper",
        "keeper_description": "A keeper",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": 0,
        "symbol": "",
        "sell_percent": 100,
        "buy_percent": 50,
    },
    "shop_stock_update": {
        "shop_id": 1,
        "lines": [{"action": "add", "item_id": 1, "quantity": 10}],
    },
    "quest_create": {
        "name": "Test Quest",
        "description": "A test quest",
        "requirements": [{"item_id": 1, "quantity": 1}],
        "rewards": [{"coins": 100}],
    },
    "quest_update": {
        "name": "Existing Quest",
        "description": "Updated description",
    },
    "quest_retire": {
        "name": "Existing Quest",
        "end_date": "2026-06-01",
    },
}


def _make_context(gm_connection):
    """Create a mock context for tool calls."""
    connection = gm_connection[0]

    class MockContext:
        def __init__(self, connection):
            self.connection = connection
            self.club = connection.club
            self.user = connection.user

    return MockContext(connection)


# --- Test: bad date format ---


def test_validate_bad_start_date_format(gm_connection, club):
    """Invalid start_date format reports a clear error, does not crash."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Action",
        "cost": 1,
        "start_date": "garbage",
    }
    result = validate(ctx, kind="downtime_action_create", payload=payload)

    assert result["valid"] is False
    assert any("start_date must be an ISO date" in e for e in result["errors"])


def test_validate_bad_end_date_format(gm_connection, club):
    """Invalid end_date format reports a clear error, does not crash."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Action",
        "cost": 1,
        "end_date": "not-a-date",
    }
    result = validate(ctx, kind="downtime_action_create", payload=payload)

    assert result["valid"] is False
    assert any("end_date must be an ISO date" in e for e in result["errors"])


# --- Test: every error at once ---


def test_validate_reports_all_errors_at_once(gm_connection, club):
    """One payload with multiple violations reports all errors."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "x" * (LIMITS["max_name"] + 1),
        "description": "x" * (LIMITS["max_text"] + 1),
        "cost": 0,
        "start_date": "2026-12-31",
        "end_date": "2026-01-01",
    }
    note = "x" * (LIMITS["max_note"] + 1)

    result = validate(ctx, kind="downtime_action_create", payload=payload, note=note)

    assert result["valid"] is False
    error_text = "; ".join(result["errors"])
    assert "name must be at most" in error_text
    assert "description must be at most" in error_text
    assert "cost must be at least" in error_text
    assert "end_date must not be before start_date" in error_text
    assert "note must be at most" in error_text


def test_validate_shop_bad_colour_and_percent(gm_connection, club):
    """Shop payload with bad colour and bad percent gives both field errors via kind.validate."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Shop",
        "color": "not-a-valid-color",
        "sell_percent": 2000,
    }
    result = validate(ctx, kind="shop_create", payload=payload)

    assert result["valid"] is False
    assert any("color" in e.lower() for e in result["errors"])
    assert any("sell_percent" in e.lower() or "percent" in e.lower() for e in result["errors"])


def test_validate_reports_shared_and_kind_errors_together(gm_connection, club):
    """Shared field error and kind error both reported in one call."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "x" * (LIMITS["max_name"] + 1),
        "color": "not-a-valid-color",
    }
    result = validate(ctx, kind="shop_create", payload=payload)

    assert result["valid"] is False
    error_text = "; ".join(result["errors"])
    assert "name must be at most" in error_text
    assert any("color" in e.lower() for e in result["errors"])


# --- Test: no duplicate errors per field ---


def test_validate_no_duplicate_errors_shop(gm_connection, club):
    """Shop with too-long name and bad colour reports one error per field."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "x" * (LIMITS["max_name"] + 1),
        "color": "not-a-valid-color",
    }
    result = validate(ctx, kind="shop_create", payload=payload)

    assert result["valid"] is False
    name_errors = [e for e in result["errors"] if "name" in e and "at most" in e]
    color_errors = [e for e in result["errors"] if "color" in e.lower()]
    assert len(name_errors) == 1, f"Expected 1 name error, got {len(name_errors)}"
    assert len(color_errors) >= 1, f"Expected at least 1 color error, got {len(color_errors)}"


def test_validate_no_duplicate_errors_bad_date(gm_connection, club):
    """Bad date format reports one error per date field."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Action",
        "cost": 1,
        "start_date": "garbage",
        "end_date": "not-a-date",
    }
    result = validate(ctx, kind="downtime_action_create", payload=payload)

    assert result["valid"] is False
    start_errors = [e for e in result["errors"] if "start_date" in e and "ISO date" in e]
    end_errors = [e for e in result["errors"] if "end_date" in e and "ISO date" in e]
    assert len(start_errors) == 1, f"Expected 1 start_date error, got {len(start_errors)}"
    assert len(end_errors) == 1, f"Expected 1 end_date error, got {len(end_errors)}"


# --- Test: duplicate name, unknown item id, bad date, pending cap ---


def test_validate_duplicate_name_warning(gm_connection, club):
    """Pending same-name proposal warns and still returns valid: true."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="downtime_action_create",
        payload={"name": "Duplicate Action", "cost": 1},
        status=ProposedChange.Status.PENDING,
    )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "Duplicate Action", "cost": 2},
    )

    assert result["valid"] is True
    assert any("pending" in w.lower() and "name" in w.lower() for w in result["warnings"])


def test_validate_idempotency_key_reuse_warning(gm_connection, club):
    """Reused idempotency key warns and still returns valid: true."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    existing = ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="downtime_action_create",
        payload={"name": "Existing", "cost": 1},
        idempotency_key="reuse-key",
        status=ProposedChange.Status.PENDING,
    )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 2},
        idempotency_key="reuse-key",
    )

    assert result["valid"] is True
    assert any("idempotency" in w.lower() for w in result["warnings"])
    assert str(existing.pk) in result["warnings"][0]


def test_validate_unknown_item_id_shop_stock(gm_connection, club, game_master):
    """Unknown item id in shop_stock_update is reported."""
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )
    ctx = _make_context(gm_connection)

    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": 99999, "quantity": 1}],
    }
    result = validate(ctx, kind="shop_stock_update", payload=payload)

    assert result["valid"] is False
    assert any("unknown" in e.lower() or "item" in e.lower() for e in result["errors"])


def test_validate_bad_date_order(gm_connection, club):
    """end_date before start_date is reported."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Action",
        "cost": 1,
        "start_date": "2026-12-31",
        "end_date": "2026-01-01",
    }
    result = validate(ctx, kind="downtime_action_create", payload=payload)

    assert result["valid"] is False
    assert any("end_date" in e and "before" in e for e in result["errors"])


def test_validate_pending_cap(gm_connection, club):
    """Pending cap is reported when at limit."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    cap = LIMITS["max_pending_per_connection"]
    for i in range(cap):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}", "cost": 1},
            status=ProposedChange.Status.PENDING,
        )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 1},
    )

    assert result["valid"] is False
    assert any(
        "pending" in e.lower() and ("cap" in e.lower() or "at most" in e.lower())
        for e in result["errors"]
    )
    assert result["pending"]["count"] == cap
    assert result["pending"]["cap"] == cap


# --- Test: covers every registered kind ---


@pytest.mark.parametrize("kind_obj", all_kinds(), ids=lambda k: k.key)
def test_validate_covers_every_kind(gm_connection, club, kind_obj):
    """Every registered kind can be validated with empty payload (returns structured error)."""
    ctx = _make_context(gm_connection)

    result = validate(ctx, kind=kind_obj.key, payload={})

    assert "valid" in result
    assert "errors" in result
    assert "warnings" in result
    assert "cleaned" in result
    assert "diff" in result
    assert "pending" in result
    assert result["valid"] is False
    assert isinstance(result["errors"], list)
    assert len(result["errors"]) > 0


# Guard test: every kind must have a valid sample payload
VALID_SAMPLES = {
    "goal_create": {"name": "Rebuild the bridge", "coins_needed": 500},
    "goal_update": {"goal_id": 1, "name": "Renamed"},
    "parcel_create": {"name": "Cave treasure", "coins": 50},
    "parcel_update": {"parcel_id": 1, "coins": 75},
    "character_option_create": {"option_type": "species", "name": "Placeholder"},
    "character_option_update": {"option_type": "species", "option_id": 1, "name": "Placeholder"},
    "downtime_action_create": VALID_PAYLOADS["downtime_action_create"],
    "downtime_action_update": VALID_PAYLOADS["downtime_action_update"],
    "downtime_action_retire": VALID_PAYLOADS["downtime_action_retire"],
    "shop_create": VALID_PAYLOADS["shop_create"],
    "shop_stock_update": {
        "shop_id": 1,
        "lines": [{"action": "add", "item_id": 1, "quantity": 10}],
    },
    "item_create": {
        "name": "Test Item",
        "description": "A test item",
        "symbol": "TI",
        "value_cp": 100,
    },
    "item_update": {
        "name": "Existing Item",
        "description": "Updated description",
    },
    "item_retire": {
        "name": "Existing Item",
    },
    "feature_request": {
        "text": "Add a new feature",
    },
    "bundle": {
        "name": "Test Bundle",
        "children": [
            {
                "temp_id": "$item1",
                "kind": "item_create",
                "payload": {
                    "name": "Test Item",
                    "description": "A test item",
                    "symbol": "TI",
                    "value_cp": 100,
                },
            },
        ],
    },
    "quest_create": VALID_PAYLOADS["quest_create"],
    "quest_update": VALID_PAYLOADS["quest_update"],
    "quest_retire": VALID_PAYLOADS["quest_retire"],
    "rotation_create": {
        "name": "Test Rotation",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "shops": [{"shop_id": 1}],
    },
    "rotation_update": {"rotation_id": 1, "name": "Updated Rotation"},
    "rotation_retire": {"rotation_id": 1, "end_date": "2026-06-01"},
    # Starting equipment kinds: their per-kind validate behaviour is covered in
    # test_starting_cascade.py. These entries exist only to satisfy the guard
    # that every registered kind has a sample payload (keys are checked here,
    # not validated).
    "starting_class_entry": {"template": 1, "class": "Fighter", "lines": []},
    "starting_class_entry_remove": {"template": 1, "class": "Fighter"},
    "starting_background_entry": {"template": 1, "background": "Acolyte", "lines": []},
    "starting_background_entry_remove": {"template": 1, "background": "Acolyte"},
    "starting_level_grant": {"template": 1, "min_level": 2, "max_level": 4, "coins_cp": 1000},
    "starting_level_remove": {"template": 1, "min_level": 2, "max_level": 4},
    "starting_magic_entitlement": {
        "template": 1,
        "min_level": 2,
        "max_level": 4,
        "rarity": "common",
        "count": 1,
    },
    "starting_magic_remove": {"template": 1, "min_level": 2, "max_level": 4, "rarity": "common"},
    # Enchantment kinds: final payload shapes. The real ids come from
    # _setup_for_kind; these placeholders satisfy the every-kind guard.
    "enchantment_create": {"name_pattern": "{base} +2", "flat_cp": 5000, "rarity": "uncommon"},
    "enchantment_update": {"enchantment_id": 1, "flat_cp": 7500},
    "enchantment_retire": {"enchantment_id": 1},
    "tag_create": {"name": "rope"},
    "tag_retire": {"name": "rope"},
    "tag_delete": {"name": "rope"},
    "enchanted_item_create": {"base_item_id": 1, "enchantment_id": 1},
    "location_create": {"map_id": 1, "q": 3, "r": -1, "name": "Keep"},
    "location_update": {"location_id": 1, "name": "Fort"},
    "encounter_create": {"location_id": 1, "text": "Giant"},
    "tile_visits": {"map_id": 1, "q": 3, "r": -1, "character_ids": [1]},
    "map_terrain": {"map_id": 1, "tiles": [{"q": 3, "r": 0, "terrain": "forest"}]},
    # Subclass, feat and feature kinds: final payload shapes (stubs until M2, M3).
    "subclass_create": {"class_id": 1, "name": "Placeholder", "description": "d"},
    "subclass_update": {"subclass_id": 1, "name": "Placeholder"},
    "feat_create": {"name": "Placeholder", "category": "general", "description": "d"},
    "feat_update": {"feat_id": 1, "name": "Placeholder"},
    "spell_create": {"name": "Placeholder", "level": 1},
    "spell_update": {"spell_id": 1, "name": "Placeholder"},
    "option_feature_create": {
        "source_type": "classes",
        "source_id": 1,
        "name": "Placeholder",
        "level": 1,
        "description": "d",
    },
    "option_feature_update": {"feature_id": 1, "name": "Placeholder"},
}

_OPTION_KINDS = {"character_option_create", "character_option_update"}
_FEATURE_KINDS = {"option_feature_create", "option_feature_update"}
_SUBCLASS_FEAT_KINDS = {"subclass_create", "subclass_update", "feat_create", "feat_update"}
_SPELL_KINDS = {"spell_create", "spell_update"}

_ENCHANTMENT_KINDS = {
    "enchantment_create",
    "enchantment_update",
    "enchantment_retire",
    "enchanted_item_create",
}
# Stubs refuse every payload ("not built yet"). Each slice removes its own kind
# from this set when it lands, so test_validate_valid_sample then covers it.
_ENCHANTMENT_STUB_KINDS: set[str] = set()

# Admin-only build kinds. Each slice removes its kinds from this set when it lands.
_BUILD_STUB_KINDS: set[str] = set()

_STARTING_KINDS = {
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
}


def test_every_kind_has_valid_sample():
    """Guard: every registered kind must have a valid sample payload in VALID_SAMPLES."""
    # Test-only kinds registered dynamically in other tests (e.g., test_changes_model.py)
    # are not production kinds and don't need samples in this guard test.
    test_only_kinds = {"audit_kind", "meta_kind"}
    registered_keys = {k.key for k in all_kinds() if k.key not in test_only_kinds}
    sample_keys = set(VALID_SAMPLES.keys())
    missing = registered_keys - sample_keys
    assert not missing, f"Kinds missing valid sample payloads: {missing}"


def _setup_for_kind(club, kind_key):
    """Set up prerequisite objects for a kind's valid sample."""
    if kind_key in ("location_create", "location_update", "encounter_create"):
        from map.models import HexMap, Location

        world = HexMap.objects.create(club=club, name="Wilds")
        sample = VALID_SAMPLES[kind_key]
        if kind_key == "location_create":
            return {**sample, "map_id": world.pk}
        loc = Location.objects.create(tile=world.tiles.first(), name="Tower")
        return {**sample, "location_id": loc.pk}
    if kind_key == "tile_visits":
        from map.models import HexMap

        world = HexMap.objects.create(club=club, name="Wilds")
        owner = Membership.objects.filter(club=club, is_game_master=True).get()
        character = Character.objects.create(club=club, owner=owner, name="Aria")
        return {**VALID_SAMPLES[kind_key], "map_id": world.pk, "character_ids": [character.pk]}
    if kind_key == "map_terrain":
        from map.models import HexMap

        hex_map = HexMap.objects.create(club=club, name="Wilds")
        return {"map_id": hex_map.pk, "tiles": [{"q": 3, "r": 0, "terrain": "forest"}]}
    if kind_key == "goal_update":
        from goals.models import ClubGoal

        goal = ClubGoal.objects.create(club=club, name="Old goal", coins_needed=100)
        return {"goal_id": goal.pk, "name": "Renamed"}
    if kind_key == "parcel_update":
        from ledger.models import LootParcel

        parcel = LootParcel.objects.create(club=club, name="Cave treasure", coins=50)
        return {**VALID_SAMPLES[kind_key], "parcel_id": parcel.pk}
    if kind_key == "downtime_action_update":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
    elif kind_key == "downtime_action_retire":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
    elif kind_key == "shop_stock_update":
        shop = Shop.objects.create(
            club=club,
            name="Test Shop",
            color="parchment",
            silhouette="hooded_trader",
            building="general_store",
        )
        item = Item.objects.create(club=club, name="Test Item")
        return {
            "shop_id": shop.pk,
            "lines": [{"action": "add", "item_id": item.pk, "quantity": 10}],
        }
    elif kind_key in ("item_update", "item_retire"):
        Item.objects.create(club=club, name="Existing Item", description="Original")
    elif kind_key in ("quest_update", "quest_retire"):
        Quest.objects.create(club=club, name="Existing Quest", description="Original")
    elif kind_key == "quest_create":
        item = Item.objects.create(club=club, name="Test Item", value_cp=100)
        return {
            **VALID_SAMPLES[kind_key],
            "requirements": [{"item_id": item.pk, "quantity": 1}],
        }
    elif kind_key == "rotation_create":
        shop = Shop.objects.create(club=club, name="Test Shop")
        return {**VALID_SAMPLES[kind_key], "shops": [{"shop_id": shop.pk}]}
    elif kind_key in ("rotation_update", "rotation_retire"):
        rotation = Rotation.objects.create(
            club=club, name="Existing Rotation", open_date=date(2026, 1, 1)
        )
        return {**VALID_SAMPLES[kind_key], "rotation_id": rotation.pk}
    elif kind_key in _STARTING_KINDS:
        return _setup_starting_kind(club, kind_key)
    elif kind_key in _ENCHANTMENT_KINDS:
        return _setup_enchantment_kind(club, kind_key)
    elif kind_key in ("tag_retire", "tag_delete"):
        Membership.objects.filter(club=club, is_game_master=True).update(is_club_admin=True)
        ItemTag.objects.create(club=club, name="rope")
    elif kind_key in _FEATURE_KINDS:
        Membership.objects.filter(club=club, is_game_master=True).update(is_club_admin=True)
        source = CharacterClass.objects.create(club=club, name="Sample Class")
        if kind_key == "option_feature_create":
            return {
                "source_type": "classes",
                "source_id": source.pk,
                "name": "Sample Feature",
                "level": 1,
            }
        feature = OptionFeature.objects.create(club=club, character_class=source, name="Old")
        return {"feature_id": feature.pk, "name": "New"}
    elif kind_key in _SUBCLASS_FEAT_KINDS:
        Membership.objects.filter(club=club, is_game_master=True).update(is_club_admin=True)
        klass = CharacterClass.objects.create(club=club, name="Sample Class")
        if kind_key == "subclass_create":
            return {"class_id": klass.pk, "name": "Sample Subclass", "description": "d"}
        if kind_key == "feat_create":
            return {"name": "Sample Feat", "category": "general", "description": "d"}
        if kind_key == "subclass_update":
            sub = Subclass.objects.create(club=club, character_class=klass, name="Old")
            return {"subclass_id": sub.pk, "name": "New"}
        feat = Feat.objects.create(club=club, name="Old")
        return {"feat_id": feat.pk, "name": "New"}
    elif kind_key in _SPELL_KINDS:
        Membership.objects.filter(club=club, is_game_master=True).update(is_club_admin=True)
        if kind_key == "spell_create":
            return {"name": "Sample Spell", "level": 1}
        spell = Spell.objects.create(club=club, name="Old", level=1)
        return {"spell_id": spell.pk, "name": "New"}
    elif kind_key in _OPTION_KINDS:
        # The sample connection is a GM only; these kinds need a club admin.
        Membership.objects.filter(club=club, is_game_master=True).update(is_club_admin=True)
        if kind_key == "character_option_create":
            return {"option_type": "species", "name": "Sample Species"}
        option = Species.objects.create(club=club, name="Old Species")
        return {"option_type": "species", "option_id": option.pk, "name": "New Species"}
    return None


def _setup_enchantment_kind(club, kind_key):
    """Seed a base item and an enchantment; return a valid payload with real ids."""
    if kind_key == "enchantment_create":
        return {"name_pattern": "{base} +2", "flat_cp": 5000, "rarity": "uncommon"}
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = Enchantment.objects.create(club=club, name_pattern="{base} +1", flat_cp=1000)
    if kind_key == "enchantment_update":
        return {"enchantment_id": enchantment.pk, "flat_cp": 7500}
    if kind_key == "enchantment_retire":
        return {"enchantment_id": enchantment.pk}
    return {"base_item_id": base.pk, "enchantment_id": enchantment.pk}


def _setup_starting_kind(club, kind_key):
    """Seed the rows a starting equipment validate sample needs; return a valid payload."""
    template = StartingEquipmentTemplate.objects.create(club=club, name="T", is_active=True)
    seed_default_options(club)
    fighter = CharacterClass.objects.for_club(club).get(name="Fighter")
    wizard = CharacterClass.objects.for_club(club).get(name="Wizard")
    sage = Background.objects.for_club(club).get(name="Sage")
    torch = Item.objects.create(club=club, name="Torch", value_cp=1)
    longsword = Item.objects.create(club=club, name="Longsword", value_cp=1500)

    if kind_key == "starting_class_entry":
        entry = StartingEquipmentClassEntry.objects.create(
            template=template,
            class_option=fighter,
            min_level=1,
            max_level=5,
            coins_cp=200,
        )
        StartingEquipmentClassLine.objects.create(
            class_entry=entry, item_id=longsword.pk, quantity=1
        )
        return {
            "entry_id": entry.pk,
            "template": "T",
            "class_name": "Fighter",
            "min_level": 1,
            "max_level": 5,
            "coins_cp": 500,
            "lines": [{"item_id": torch.pk, "quantity": 3}],
        }
    if kind_key == "starting_class_entry_remove":
        entry = StartingEquipmentClassEntry.objects.create(
            template=template,
            class_option=wizard,
            min_level=1,
            max_level=20,
            coins_cp=200,
        )
        return {"entry_id": entry.pk}
    if kind_key == "starting_background_entry":
        return {
            "template": "T",
            "background": "Acolyte",
            "coins_cp": 1500,
            "lines": [{"item_id": torch.pk, "quantity": 1}],
        }
    if kind_key == "starting_background_entry_remove":
        entry = StartingEquipmentBackgroundEntry.objects.create(
            template=template, background_option=sage, coins_cp=1000
        )
        return {"entry_id": entry.pk}
    if kind_key == "starting_level_grant":
        return {"template": "T", "min_level": 2, "max_level": 4, "coins_cp": 1000}
    if kind_key == "starting_level_remove":
        for level in range(2, 5):
            StartingEquipmentLevelCoins.objects.create(template=template, level=level, coins_cp=0)
        return {"template": "T", "min_level": 2, "max_level": 4}
    if kind_key == "starting_magic_entitlement":
        return {
            "template": "T",
            "min_level": 5,
            "max_level": 10,
            "rarities": [
                {"rarity": "common", "count": 2},
                {"rarity": "uncommon", "count": 1},
            ],
        }
    if kind_key == "starting_magic_remove":
        MagicEntitlement.objects.create(
            template=template, min_level=17, max_level=20, rarity="common", count=1
        )
        return {"template": "T", "min_level": 17, "max_level": 20}
    return {}


# Kinds whose sample payload names rows that _setup_for_kind creates, so the
# payload takes the real primary keys instead of a guessed id.
_PAYLOAD_FROM_SETUP_KINDS = {
    "location_create",
    "location_update",
    "encounter_create",
    "tile_visits",
    "map_terrain",
    "goal_update",
    "parcel_update",
    "shop_stock_update",
    "quest_create",
    "rotation_create",
    "rotation_update",
    "rotation_retire",
}


@pytest.mark.parametrize("kind_key,payload", VALID_SAMPLES.items())
def test_validate_valid_sample(gm_connection, club, kind_key, payload):
    """Valid sample payload returns valid: true and non-empty diff.

    Starting equipment kinds build a valid payload from freshly seeded rows
    (the static samples above are placeholders kept for the guard test). Their
    per-kind validate behaviour is covered in test_starting_cascade.py.
    """
    if kind_key in _ENCHANTMENT_STUB_KINDS | _BUILD_STUB_KINDS:
        pytest.skip("stub kinds refuse every payload until their slice lands")
    if kind_key in (
        _STARTING_KINDS
        | _OPTION_KINDS
        | _FEATURE_KINDS
        | _SUBCLASS_FEAT_KINDS
        | _ENCHANTMENT_KINDS
        | _SPELL_KINDS
        | _PAYLOAD_FROM_SETUP_KINDS
    ):
        payload = _setup_for_kind(club, kind_key)
    else:
        _setup_for_kind(club, kind_key)
    ctx = _make_context(gm_connection)

    result = validate(ctx, kind=kind_key, payload=payload)

    assert result["valid"] is True, f"Errors: {result['errors']}"
    assert result["errors"] == []
    assert result["cleaned"] != {}
    assert len(result["diff"]) > 0


# --- Test: club scoping ---


def test_validate_club_scoping_shop_stock(
    gm_connection, other_club_gm_connection, club, other_club, game_master
):
    """Another club's shop id is 'unknown' to this connection."""
    other_shop = Shop.objects.create(
        club=other_club,
        name="Other Shop",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )
    ctx = _make_context(gm_connection)

    payload = {
        "shop_id": other_shop.pk,
        "lines": [{"action": "add", "item_id": 1, "quantity": 1}],
    }
    result = validate(ctx, kind="shop_stock_update", payload=payload)

    assert result["valid"] is False
    assert any("shop" in e.lower() and "in this club" in e.lower() for e in result["errors"])


# --- Test: describe_mcp ---


def test_describe_mcp_structure(gm_connection):
    """describe_mcp returns the expected structure."""
    ctx = _make_context(gm_connection)
    result = describe_all(ctx)

    assert "tools" in result
    assert "kinds" in result
    assert "limits" in result
    assert "allowed_values" in result
    assert "cost_rule" in describe_mcp(ctx, topic="downtime")

    assert isinstance(result["tools"], list)
    assert len(result["tools"]) > 0
    tool_names = {t["name"] for t in result["tools"]}
    assert "validate" in tool_names
    assert "describe_mcp" in tool_names
    assert "whoami" in tool_names

    assert isinstance(result["kinds"], list)
    kind_keys = {k["key"] for k in result["kinds"]}
    registered_keys = {k.key for k in all_kinds()}
    assert kind_keys == registered_keys

    assert isinstance(result["limits"], dict)
    for key, value in LIMITS.items():
        if isinstance(value, int) and not isinstance(value, bool):
            assert key in result["limits"]
            assert result["limits"][key] == value

    assert isinstance(result["allowed_values"], dict)
    for key, value in LIMITS.items():
        if not (isinstance(value, int) and not isinstance(value, bool)):
            assert key in result["allowed_values"]


def test_describe_mcp_limits_plus_allowed_equals_LIMITS(gm_connection):
    """limits + allowed_values together equal LIMITS (JSON-normalised)."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    combined = {}
    combined.update(result["limits"])
    combined.update(result["allowed_values"])

    normalized_limits = {}
    for key, value in LIMITS.items():
        if isinstance(value, (tuple, set)):
            normalized_limits[key] = list(value)
        elif isinstance(value, dict):
            normalized_limits[key] = {
                k: (list(v) if isinstance(v, (tuple, set)) else v) for k, v in value.items()
            }
        else:
            normalized_limits[key] = value

    assert combined == normalized_limits


def test_describe_mcp_tools_have_fields_with_limits(gm_connection):
    """Tool fields carry the right limit from FIELD_LIMITS."""
    ctx = _make_context(gm_connection)
    validate_tool = describe_mcp(ctx, tool="validate")["tool"]

    field_names = {f["name"] for f in validate_tool["fields"]}
    assert "kind" in field_names
    assert "payload" in field_names
    assert "note" in field_names
    assert "idempotency_key" in field_names

    note_field = next((f for f in validate_tool["fields"] if f["name"] == "note"), None)
    assert note_field is not None
    assert "limit" in note_field
    assert note_field["limit"]["key"] == "max_note"
    assert note_field["limit"]["value"] == LIMITS["max_note"]


def test_describe_mcp_propose_tools_have_idempotency_key(gm_connection):
    """propose_* and validate tools have accepts_idempotency_key=true."""
    ctx = _make_context(gm_connection)
    result = describe_all(ctx)

    excluded_tools = {"propose_item"}
    for tool in result["tools"]:
        if tool["name"] in excluded_tools:
            continue
        if tool["name"].startswith("propose_") or tool["name"] == "validate":
            assert tool["accepts_idempotency_key"] is True, (
                f"{tool['name']} should accept idempotency_key"
            )


def test_describe_mcp_read_only_flag(gm_connection):
    """
    read_only flag is false for propose_*, update_*, and
    report_to_site_admins; true for read tools.
    """
    ctx = _make_context(gm_connection)
    result = describe_all(ctx)

    for tool in result["tools"]:
        is_write = (
            tool["name"].startswith("propose_")
            or tool["name"].startswith("update_")
            or tool["name"] in ("report_to_site_admins", "withdraw_session_update")
        )
        if is_write:
            assert tool["read_only"] is False, f"{tool['name']} should not be read_only"
        else:
            # validate, describe_mcp, and all lookup/list/get tools are read_only
            assert tool["read_only"] is True, f"{tool['name']} should be read_only"


# --- Key test: same limits as propose tools ---

PROPOSE_TOOL_LIMITS = [
    # Enchantment tools: stubs until their slices land; the limits-agreement run
    # skips them below.
    *[
        (tool, field, limit_key, lambda lim: "x" * lim, lambda lim: "x" * (lim + 1))
        for tool in (
            "propose_enchantment",
            "propose_enchantment_update",
            "propose_enchantment_retire",
            "propose_enchanted_item",
            "propose_location",
            "propose_location_update",
            "propose_encounter",
            "propose_visits",
            "propose_map_terrain",
            "propose_tag",
            "propose_tag_retire",
            "propose_tag_delete",
            "propose_goal",
            "propose_goal_update",
            "propose_parcel",
            "propose_parcel_update",
            "propose_parcel_placement",
        )
        for field, limit_key in (("note", "max_note"), ("idempotency_key", "max_idempotency_key"))
    ],
    # Session update has no note; it is skipped below like the other stubs.
    (
        "propose_session_update",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # Character option tools are club-admin only; the gm_connection fixture is refused,
    # so the limits-agreement test skips them (test_character_option_tools.py covers them).
    (
        "propose_character_option",
        "name",
        "max_option_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_character_option_update",
        "name",
        "max_option_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # Admin-only build tools: stubs for good here (a GM connection is refused);
    # their own slice tests cover the limits.
    *[
        (tool, field, limit_key, lambda lim: "x" * lim, lambda lim: "x" * (lim + 1))
        for tool in (
            "propose_subclass",
            "propose_subclass_update",
            "propose_feat",
            "propose_feat_update",
            "propose_option_feature",
            "propose_option_feature_update",
            "propose_spell",
            "propose_spell_update",
        )
        for field, limit_key in (("note", "max_note"), ("idempotency_key", "max_idempotency_key"))
    ],
    # propose_starting_level_remove is a stub router: the entries exist so
    # test_propose_tool_completeness sees the tool, but the limits-agreement
    # test below skips it because the stub refuses every payload.
    (
        "propose_starting_level_remove",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_level_remove",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # C5 level grant tool: note/idempotency entries satisfy the completeness
    # guard; the limits-agreement run skips it below (its base payload is
    # covered in test_starting_level_kinds.py).
    (
        "propose_starting_level_grant",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_level_grant",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # C6 magic entitlement tool: note/idempotency entries satisfy the completeness
    # guard; the limits-agreement run skips it below (its required band/rarities
    # base payload is covered in test_starting_magic.py).
    (
        "propose_starting_magic_entitlement",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_magic_entitlement",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # C3 class entry tools: note/idempotency entries satisfy the completeness
    # guard; the limits-agreement run skips them below (their required
    # class/range/coins/lines base payload is covered in
    # test_starting_class_tools.py).
    (
        "propose_starting_class_entry",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_class_entry",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_class_entry_remove",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_class_entry_remove",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # C4 background entry tools: note/idempotency entries satisfy the completeness
    # guard; the limits-agreement run skips them below (their base payload is
    # covered in test_starting_background_entry.py).
    (
        "propose_starting_background_entry",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_background_entry",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_background_entry_remove",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_starting_background_entry_remove",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_update",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_retire",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "name", "max_name", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_shop_stock",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_awards",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_update",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_retire",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action",
        "description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "description", "max_text", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_shop",
        "keeper_description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_downtime_action", "cost", "min_cost", lambda lim: lim, lambda lim: lim - 1),
    ("propose_downtime_action_update", "cost", "min_cost", lambda lim: lim, lambda lim: lim - 1),
    # propose_item fields
    ("propose_item", "name", "max_name", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    ("propose_item", "description", "max_text", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    ("propose_item", "details", "max_text", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    ("propose_item", "gm_details", "max_text", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    # note fields for tools that accept note
    (
        "propose_downtime_action",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_update",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_retire",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    ("propose_shop_stock", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    # propose_quest fields
    (
        "propose_quest",
        "description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_quest", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_quest",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_update",
        "description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_update",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_update",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_retire",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_quest_retire",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation_update",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation_update",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation_update",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation_retire",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_rotation_retire",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop_stock", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    # propose_item fields
    ("propose_item", "symbol", "max_symbol", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_item",
        "unit_name",
        "max_unit_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_item", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_item",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # propose_item_update fields
    ("propose_item_update", "name", "max_name", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_item_update",
        "description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_item_update",
        "symbol",
        "max_symbol",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_item_update",
        "unit_name",
        "max_unit_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_item_update", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_item_update",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # propose_item_retire fields
    ("propose_item_retire", "name", "max_name", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    ("propose_item_retire", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_item_retire",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # propose_feature_request fields
    (
        "propose_feature_request",
        "text",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_feature_request",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_feature_request",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # propose_bundle fields (propose_bundle enforces note and idempotency_key;
    # name length is enforced by the shared-field check in validate_proposal)
    (
        "propose_bundle",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_bundle",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
]


def _base_payload_for_tool(tool_name: str, club) -> dict:
    """Return a base valid payload for a propose tool's kind."""
    if tool_name == "propose_downtime_action":
        return {"name": "Test Action", "cost": 1}
    elif tool_name == "propose_downtime_action_update":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
        return {"name": "Existing Action", "description": "Updated"}
    elif tool_name == "propose_downtime_action_retire":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
        return {"name": "Existing Action"}
    elif tool_name == "propose_shop":
        return {"name": "Test Shop"}
    elif tool_name == "propose_shop_stock":
        shop = Shop.objects.create(
            club=club,
            name="Test Shop",
            color="parchment",
            silhouette="hooded_trader",
            building="general_store",
        )
        item = Item.objects.create(club=club, name="Test Item")
        return {
            "shop_id": shop.pk,
            "lines": [{"action": "add", "item_id": item.pk, "quantity": 1}],
        }
    elif tool_name == "propose_item":
        return {"name": "Test Item", "description": "A test item"}
    elif tool_name == "propose_item_update":
        Item.objects.create(club=club, name="Existing Item", description="Original")
        return {"name": "Existing Item", "description": "Updated description"}
    elif tool_name == "propose_item_retire":
        Item.objects.create(club=club, name="Existing Item", description="Original")
        return {"name": "Existing Item"}
    elif tool_name == "propose_feature_request":
        return {"text": "Add a new feature"}
    elif tool_name == "propose_quest":
        item = Item.objects.create(club=club, name="Test Item", value_cp=100)
        return {
            "name": "Test Quest",
            "requirements": [{"item_id": item.pk, "quantity": 1}],
            "rewards": [{"coins": 100}],
        }
    elif tool_name == "propose_quest_update":
        Quest.objects.create(club=club, name="Existing Quest", description="Original")
        return {"name": "Existing Quest", "description": "Updated"}
    elif tool_name == "propose_quest_retire":
        Quest.objects.create(club=club, name="Existing Quest", description="Original")
        return {"name": "Existing Quest"}
    elif tool_name == "propose_rotation":
        shop = Shop.objects.create(club=club, name="Test Shop")
        return {"name": "Test Rotation", "shops": [{"shop_id": shop.pk}]}
    elif tool_name == "propose_rotation_update":
        rotation = Rotation.objects.create(
            club=club, name="Existing Rotation", open_date=date(2026, 1, 1)
        )
        return {"rotation_id": rotation.pk, "name": "Updated Rotation"}
    elif tool_name == "propose_rotation_retire":
        rotation = Rotation.objects.create(
            club=club, name="Existing Rotation", open_date=date(2026, 1, 1)
        )
        return {"rotation_id": rotation.pk, "end_date": "2026-06-01"}
    elif tool_name == "propose_awards":
        user = User.objects.create_user(
            "awards@example.com", password="pw", display_name="Awards User"
        )
        membership = Membership.objects.create(user=user, club=club, is_game_master=True)
        character = Character.objects.create(club=club, owner=membership, name="Test Character")
        return {
            "lines": [{"character_id": character.pk, "coins_cp": 5}],
        }
    elif tool_name == "propose_bundle":
        return {"items": [{"temp_id": "$rope", "name": "Test Item"}]}
    return {}


def _create_resource_for_tool(tool_name: str, club, name: str) -> None:
    """Create a resource with the given name for tools that require existing resources."""
    if tool_name in ("propose_downtime_action_update", "propose_downtime_action_retire"):
        DowntimeAction.objects.create(club=club, name=name, cost=1)
    elif tool_name in ("propose_item_update", "propose_item_retire"):
        Item.objects.create(club=club, name=name, description="Original")
    elif tool_name in ("propose_quest_update", "propose_quest_retire"):
        Quest.objects.create(club=club, name=name, description="Original")
    elif tool_name in ("propose_rotation_update", "propose_rotation_retire"):
        Rotation.objects.create(club=club, name=name, open_date=date(2026, 1, 1))


def _kind_for_tool(tool_name: str) -> str:
    """Map propose tool name to change kind key."""
    mapping = {
        "propose_downtime_action": "downtime_action_create",
        "propose_downtime_action_update": "downtime_action_update",
        "propose_downtime_action_retire": "downtime_action_retire",
        "propose_shop": "shop_create",
        "propose_shop_stock": "shop_stock_update",
        "propose_item": "item_create",
        "propose_item_update": "item_update",
        "propose_item_retire": "item_retire",
        "propose_feature_request": "feature_request",
        "propose_bundle": "bundle",
        "propose_quest": "quest_create",
        "propose_quest_update": "quest_update",
        "propose_quest_retire": "quest_retire",
        "propose_rotation": "rotation_create",
        "propose_rotation_update": "rotation_update",
        "propose_rotation_retire": "rotation_retire",
    }
    return mapping.get(tool_name, tool_name.replace("propose_", ""))


@pytest.mark.parametrize(
    "tool_name,field_name,limit_key,valid_factory,invalid_factory", PROPOSE_TOOL_LIMITS
)
def test_validate_agrees_with_propose_tool_limits(
    mcp,
    describe_via_mcp,
    gm_connection,
    club,
    tool_name,
    field_name,
    limit_key,
    valid_factory,
    invalid_factory,
):
    """validate agrees with each propose tool on field limits.

    Reads the limit from describe_mcp and from the tool's own field entry,
    then drives propose at-limit (accepted) and limit+1 (refused).
    Validates that validate agrees.
    """
    if tool_name in {
        "propose_character_option",
        "propose_character_option_update",
        "propose_starting_level_remove",
        "propose_starting_magic_entitlement",
        "propose_starting_class_entry",
        "propose_starting_class_entry_remove",
        "propose_starting_level_grant",
        "propose_starting_background_entry",
        "propose_starting_background_entry_remove",
        "propose_enchantment",
        "propose_enchantment_update",
        "propose_enchantment_retire",
        "propose_enchanted_item",
        "propose_location",
        "propose_location_update",
        "propose_encounter",
        "propose_visits",
        "propose_map_terrain",
        "propose_tag",
        "propose_tag_retire",
        "propose_tag_delete",
        "propose_subclass",
        "propose_subclass_update",
        "propose_feat",
        "propose_feat_update",
        "propose_option_feature",
        "propose_option_feature_update",
        "propose_spell",
        "propose_spell_update",
        "propose_goal",
        "propose_goal_update",
        "propose_parcel",
        "propose_parcel_update",
        "propose_parcel_placement",
        "propose_session_update",
    }:
        pytest.skip("tool base payload is covered in its own test module")
    _, secret = gm_connection

    # Get limits from describe_mcp (via mcp fixture, so real endpoint)
    is_error, describe = describe_via_mcp(secret)
    assert not is_error
    limit_value = describe["limits"][limit_key]

    # Also get limit from the tool's own field entry
    is_error, described_tool = describe_via_mcp(secret, tool=tool_name)
    assert not is_error, f"Tool {tool_name} not in describe_mcp"
    tool_info = described_tool["tool"]
    field_info = next((f for f in tool_info["fields"] if f["name"] == field_name), None)
    if field_info and "limit" in field_info:
        field_limit = field_info["limit"]["value"]
        assert field_limit == limit_value, (
            f"Tool field limit {field_limit} != describe_mcp limit {limit_value}"
        )

    base_payload = _base_payload_for_tool(tool_name, club)

    # Test valid value (at limit) - call propose tool
    valid_payload = {**base_payload, field_name: valid_factory(limit_value)}
    if field_name == "cost":
        valid_payload[field_name] = limit_value
    if field_name == "name" and tool_name in (
        "propose_downtime_action_update",
        "propose_downtime_action_retire",
        "propose_item_update",
        "propose_item_retire",
        "propose_quest_update",
        "propose_quest_retire",
    ):
        _create_resource_for_tool(tool_name, club, valid_payload["name"])
    if tool_name == "propose_downtime_action_update" and field_name == "name":
        valid_payload["description"] = "Updated description"
    if field_name == "unit_name" and tool_name in ("propose_item", "propose_item_update"):
        valid_payload["is_stacked"] = True

    # Separate idempotency_key from payload for propose tool call
    idempotency_key = valid_payload.pop("idempotency_key", None)
    propose_args = {**valid_payload}
    if idempotency_key:
        propose_args["idempotency_key"] = idempotency_key

    propose_result = mcp(secret, tool_name, **propose_args)
    assert propose_result[0] == 200, f"Propose tool {tool_name} rejected valid payload at limit"
    assert not propose_result[1].get("isError", False), (
        f"Propose tool {tool_name} returned error for valid payload: {propose_result[1]}"
    )

    # Now run validate with same input (without idempotency_key) - must be valid
    # propose_awards has no registered change kind, so validate() cannot be used.
    if tool_name != "propose_awards":
        kind_key = _kind_for_tool(tool_name)
        ctx = _make_context(gm_connection)
        # Extract note and idempotency_key from payload for validate call
        validate_note = valid_payload.pop("note", "")
        validate_idempotency_key = valid_payload.pop("idempotency_key", "")
        validate_result = validate(
            ctx,
            kind=kind_key,
            payload=valid_payload,
            note=validate_note,
            idempotency_key=validate_idempotency_key,
        )
        assert validate_result["valid"] is True, (
            f"Validate rejected valid {field_name} at limit: {validate_result['errors']}"
        )

    # Test invalid value (over limit) - call propose tool
    invalid_payload = {**base_payload, field_name: invalid_factory(limit_value)}
    if field_name == "cost":
        invalid_payload[field_name] = limit_value - 1

    invalid_idempotency_key = None
    # For cost/idempotency_key field tests on propose_downtime_action/_update,
    # modify name to avoid duplicate-name short-circuit before cost/idempotency_key checks
    if field_name in ("cost", "idempotency_key") and tool_name in (
        "propose_downtime_action",
        "propose_downtime_action_update",
    ):
        invalid_payload["name"] = invalid_payload.get("name", "Test Action") + "-invalid"
    # Use a unique idempotency key to avoid collision with the valid test
    if "idempotency_key" in invalid_payload:
        invalid_payload["idempotency_key"] = invalid_payload["idempotency_key"] + "-invalid"
        invalid_idempotency_key = invalid_payload["idempotency_key"]

    # For name field tests, modify name to be unique
    if field_name == "name" and tool_name in (
        "propose_downtime_action",
        "propose_downtime_action_update",
        "propose_downtime_action_retire",
        "propose_shop",
    ):
        invalid_payload["name"] = invalid_payload["name"] + "-invalid"
    # For non-name field tests on tools that check pending name,
    # use a unique name to avoid finding the valid-case pending change
    if field_name != "name" and tool_name in (
        "propose_item",
        "propose_item_update",
        "propose_item_retire",
    ):
        invalid_payload["name"] = invalid_payload.get("name", "Test Item") + "-invalid"
    # For update/retire tools, ensure resource exists with (possibly modified) name
    if tool_name in (
        "propose_downtime_action_update",
        "propose_downtime_action_retire",
        "propose_item_update",
        "propose_item_retire",
        "propose_quest_update",
        "propose_quest_retire",
    ):
        _create_resource_for_tool(tool_name, club, invalid_payload["name"])

    if field_name == "unit_name" and tool_name in ("propose_item", "propose_item_update"):
        invalid_payload["is_stacked"] = True

    # Copy idempotency_key for propose call (needed for validate)
    propose_args_invalid = {**invalid_payload}
    if invalid_idempotency_key:
        propose_args_invalid["idempotency_key"] = invalid_idempotency_key

    propose_result_invalid = mcp(secret, tool_name, **propose_args_invalid)
    assert propose_result_invalid[0] == 200
    assert propose_result_invalid[1].get("isError", False), (
        f"Propose tool {tool_name} accepted invalid {field_name}"
    )
    # Assert refusal message names the field
    error_text = str(propose_result_invalid[1])
    if field_name == "cost":
        assert "cost" in error_text and "at least" in error_text
    elif field_name in (
        "name",
        "description",
        "keeper_description",
        "note",
        "idempotency_key",
        "symbol",
        "unit_name",
    ):
        assert field_name in error_text
        assert "at most" in error_text or "exceeds" in error_text

    # Now run validate with same invalid input
    # propose_awards has no registered change kind, so validate() cannot be used.
    if tool_name != "propose_awards":
        validate_note = invalid_payload.pop("note", "")
        validate_idempotency_key = invalid_idempotency_key or ""
        validate_result_invalid = validate(
            ctx,
            kind=kind_key,
            payload=invalid_payload,
            note=validate_note,
            idempotency_key=validate_idempotency_key,
        )
        assert validate_result_invalid["valid"] is False
        if field_name == "cost":
            assert any("cost" in e and "at least" in e for e in validate_result_invalid["errors"])
        elif field_name in (
            "name",
            "description",
            "keeper_description",
            "note",
            "idempotency_key",
            "symbol",
            "unit_name",
        ):
            assert any(
                field_name in e and ("at most" in e or "exceeds" in e)
                for e in validate_result_invalid["errors"]
            )


def test_validate_pending_cap_agrees_with_propose(mcp, gm_connection, club):
    """validate and propose tools agree on pending cap."""
    _, secret = gm_connection
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    cap = LIMITS["max_pending_per_connection"]

    for i in range(cap):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}", "cost": 1},
            status=ProposedChange.Status.PENDING,
        )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 1},
    )

    assert result["valid"] is False
    assert any(
        "pending" in e.lower() and ("cap" in e.lower() or "at most" in e.lower())
        for e in result["errors"]
    )

    # Now call propose tool - should also refuse
    propose_result = mcp(secret, "propose_downtime_action", name="Another Action", cost=1)
    assert propose_result[0] == 200
    assert propose_result[1].get("isError", False), "Propose tool accepted over pending cap"


def test_propose_tool_completeness(gm_connection):
    """Guard: every registered propose_* tool is in PROPOSE_TOOL_LIMITS table."""
    _make_context(gm_connection)
    tools = async_to_sync(server.list_tools)()
    propose_tools = {t.name for t in tools if t.name.startswith("propose_")}
    table_tools = {entry[0] for entry in PROPOSE_TOOL_LIMITS}
    missing = propose_tools - table_tools
    assert not missing, f"Propose tools missing from PROPOSE_TOOL_LIMITS: {missing}"


def test_describe_mcp_limits_match_propose_enforcement(gm_connection):
    """describe_mcp limits match what propose tools enforce."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    assert "max_name" in result["limits"]
    assert result["limits"]["max_name"] == LIMITS["max_name"]
    assert "max_text" in result["limits"]
    assert result["limits"]["max_text"] == LIMITS["max_text"]
    assert "max_note" in result["limits"]
    assert result["limits"]["max_note"] == LIMITS["max_note"]
    assert "max_idempotency_key" in result["limits"]
    assert result["limits"]["max_idempotency_key"] == LIMITS["max_idempotency_key"]
    assert "min_cost" in result["limits"]
    assert result["limits"]["min_cost"] == LIMITS["min_cost"]
    assert "max_pending_per_connection" in result["limits"]
    assert result["limits"]["max_pending_per_connection"] == LIMITS["max_pending_per_connection"]


# --- Auth test ---


def test_validate_unauthenticated(mcp_raw):
    """Unauthenticated call to validate returns 401."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "validate",
            "arguments": {"kind": "downtime_action_create", "payload": {}},
        },
    }
    response = mcp_raw(None, body)
    assert response.status_code == 401


def test_describe_mcp_unauthenticated(mcp_raw):
    """Unauthenticated call to describe_mcp returns 401."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    response = mcp_raw(None, body)
    assert response.status_code == 401


# --- Tests through mcp fixture ---


def test_validate_via_mcp_fixture(mcp, gm_connection):
    """validate tool works through the mcp fixture."""
    _, secret = gm_connection

    result = mcp(
        secret,
        "validate",
        kind="downtime_action_create",
        payload={"name": "Test Action", "cost": 1},
    )
    assert result[0] == 200
    structured = result[1].get("structuredContent", result[1])
    assert structured["valid"] is True
    assert structured["errors"] == []


def test_describe_mcp_via_mcp_fixture(describe_via_mcp, gm_connection):
    """describe_mcp tool works through the mcp fixture."""
    _, secret = gm_connection

    is_error, index = describe_via_mcp(secret)
    assert not is_error
    assert "kinds" in index
    assert "limits" in index
    assert "allowed_values" in index
    is_error, topic = describe_via_mcp(secret, topic="downtime")
    assert not is_error
    assert "tools" in topic
    assert "cost_rule" in topic


# --- Test: validate returns cleaned payload and diff ---


def test_validate_returns_cleaned_and_diff(gm_connection, club):
    """Valid payload returns cleaned dict and non-empty diff."""
    ctx = _make_context(gm_connection)

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload=VALID_PAYLOADS["downtime_action_create"],
    )

    assert result["valid"] is True
    assert result["cleaned"] != {}
    assert "name" in result["cleaned"]
    assert "cost" in result["cleaned"]
    assert len(result["diff"]) > 0
    for row in result["diff"]:
        assert "label" in row
        assert "before" in row
        assert "after" in row


def test_validate_diff_exception_becomes_warning(gm_connection, club, monkeypatch):
    """Diff exception becomes a warning, not an error."""
    ctx = _make_context(gm_connection)

    original_kind = _KINDS["downtime_action_create"]

    def failing_diff(change):
        raise RuntimeError("diff boom")

    failing_kind = ChangeKind(
        key=original_kind.key,
        label=original_kind.label,
        validate=original_kind.validate,
        snapshot=original_kind.snapshot,
        apply=original_kind.apply,
        undo=original_kind.undo,
        diff=failing_diff,
    )
    monkeypatch.setitem(_KINDS, "downtime_action_create", failing_kind)

    try:
        result = validate(
            ctx,
            kind="downtime_action_create",
            payload=VALID_PAYLOADS["downtime_action_create"],
        )
        assert result["valid"] is True
        assert any("diff" in w.lower() and "fail" in w.lower() for w in result["warnings"])
    finally:
        monkeypatch.setitem(_KINDS, "downtime_action_create", original_kind)


# --- Test: FIELD_LIMITS keys are all in LIMITS ---


def test_field_limits_keys_exist_in_limits():
    """Every FIELD_LIMITS value is a key in LIMITS."""
    for field, limit_key in FIELD_LIMITS.items():
        assert limit_key in LIMITS, f"FIELD_LIMITS[{field}] = '{limit_key}' not in LIMITS"
