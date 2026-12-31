"""Shared MCP limits and allowed values.

Values equal today's behaviour across the propose tools. Centralising them here
keeps limits from drifting between tools as new stories land.
"""

from character_options.editions import EDITION_INPUTS
from items.leaves_behind import MAX_LEAVES_BEHIND_QTY  # noqa: F401 (re-exported)
from items.magic_types import MagicType
from items.rarity import GROUPS
from ledger.coins import CP_PER_GP, CP_PER_PP, CP_PER_SP
from map.models import BANDS
from map.terrain import Terrain
from shops.buildings import Building
from shops.models import Shop

MAX_NAME = 200
MAX_OPTION_NAME = 60
MAX_DESCRIPTION = 5000
MAX_TEXT = MAX_DESCRIPTION
MAX_TAG_NAME = 40
MAX_NOTE = 2000
MAX_IDEMPOTENCY_KEY = 200
MAX_PENDING_PER_CONNECTION = 20
MAX_STOCK_LINES = 50
MAX_LIMIT = 100
DEFAULT_LIST_LIMIT = 25
MAX_SYMBOL = 8
MAX_UNIT_NAME = 40
MAX_INT = 2147483647
MAX_SLOTS = 50
MAX_SLOT_OPTIONS = 20
MAX_BUNDLE_CHILDREN = 25
MAX_TERRAIN_TILES = 200
MAX_SUBCLASS_FEATURES = 30
MAX_SPELL_DESCRIPTION = 6000
MAX_SPELL_SCALING_TEXT = 1000
MAX_SPELL_CLASSES = 20
SPELL_LEVEL_MAX = 9

# Starting equipment limits
MAX_STARTING_LINES = 50
MAX_LINE_QUANTITY = 99
MAX_CHOICE_GROUP = 50
STARTING_LEVEL_MIN = 2
STARTING_LEVEL_MAX = 20
MAGIC_BANDS = ((2, 4), (5, 10), (11, 16), (17, 20))

STARTING_LIMIT_KEYS = (
    "max_starting_lines",
    "max_line_quantity",
    "max_choice_group",
    "starting_level_min",
    "starting_level_max",
)

STARTING_READ_TOOL = "list_starting_equipment"
STARTING_KIND_TOOLS = {
    "starting_class_entry": "propose_starting_class_entry",
    "starting_class_entry_remove": "propose_starting_class_entry_remove",
    "starting_background_entry": "propose_starting_background_entry",
    "starting_background_entry_remove": "propose_starting_background_entry_remove",
    "starting_level_grant": "propose_starting_level_grant",
    "starting_level_remove": "propose_starting_level_remove",
    "starting_magic_entitlement": "propose_starting_magic_entitlement",
    "starting_magic_remove": "propose_starting_level_remove",
}

# Enchantment limits. These equal the values the change kinds enforce; a contract
# test pins them. They are defined here because change_kinds imports this module.
MAX_CHOICE_LABEL = 100
MAX_ENCHANTMENT_LINES = MAX_STOCK_LINES

ENCHANTMENT_READ_TOOLS = ("list_item_tags", "list_enchantments")
# kind -> (propose tool, bundle flat key)
ENCHANTMENT_KIND_TOOLS = {
    "enchantment_create": ("propose_enchantment", "enchantments"),
    "enchantment_update": ("propose_enchantment_update", "enchantment_updates"),
    "enchantment_retire": ("propose_enchantment_retire", "enchantment_retires"),
    "enchanted_item_create": ("propose_enchanted_item", "enchanted_items"),
}

ENCHANTMENT_TAG_RULE = (
    "Tag lists on enchantments (tags_added, tags_removed, require_all, require_any, "
    "require_none) name existing club tags that are not retired, matched without regard "
    "to case. Read them with list_item_tags. To add a new tag name, use propose_tag "
    "first. propose_item and propose_item_update may also name a new tag, and it is "
    "created only when a club admin approves. "
    "On propose_item_update, omit tags to keep them and send [] to clear them."
)

PLAYER_ENCHANTING_RULE = (
    "Enchanting or stripping a player's own item stays on the site. No MCP tool does it."
)

ENCHANTMENT_RULE = (
    'name_pattern holds {base} exactly once, for example "{base} +1". '
    "propose_enchantment_update names the target by enchantment_id and changes only the "
    "keys you give. A list field (tags_added, tags_removed, require_all, require_any, "
    "require_none, choices) replaces the whole list. propose_enchantment_retire never "
    "deletes. A club admin approves each proposal. A proposal is refused at approval "
    "if the enchantment changed since the proposal (stale check). Undo restores the "
    "earlier state."
)

ENCHANTED_ITEM_RULE = (
    "propose_enchanted_item takes base_item_id, enchantment_id and choice (when the "
    "enchantment has choices). An item that already exists is reused. An award line "
    "may give base_item_id, enchantment_id and enchantment_choice; the item is made "
    "when a game master confirms the batch. An add stock line may give base_item_id, "
    "enchantment_id and choice in place of item_id."
)

ENCHANTMENT_SHOP_RULE = (
    f"propose_shop_stock takes enchantment_lines (up to {MAX_ENCHANTMENT_LINES}): add, "
    "change or remove by enchantment_id, with quantity, sell_percent and buy_percent. "
    "In a bundle, an enchanter shop is a shops child plus a stock child with shop_ref."
)

ENCHANTMENT_TEMP_ID_RULE = (
    "Children in enchantments use the enchantment temp id family: other children name "
    "them with enchantment_ref. Children in enchanted_items join the item family, so "
    "item_ref and base_item_ref can name them."
)

MIN_COST = 1

# Cost is a whole number of downtime points, 1 or more. There is no cost unit:
# no "days" unit, no coin cost, no item cost. Points are spent at downtime
# actions; items and coins are spent elsewhere (quests, shops).

# Reward table limits for downtime action entries.
MAX_ENTRIES = 25
MAX_ENTRY_FLAVOUR = 200
MAX_ENTRY_ITEMS = 20
MAX_INT = 2_147_483_647

STATUSES = ("pending", "approved", "rejected")
CHANGE_STATUSES = ("pending", "approved", "rejected", "reversed")
LIST_STATUS_ALL = "all"

MAGIC_TYPES = tuple(MagicType.values)

# GROUPS is [(label, [(value, label), ...]), ...]
RARITIES = tuple(value for _label, choices in GROUPS for value, _label in choices)

TERRAINS = tuple(Terrain.values)

# Shop look choices, read from the shop model (never copied).
SHOP_COLORS = tuple({"value": value, "label": label} for value, label in Shop.Color.choices)
SHOP_SILHOUETTES = tuple(
    {"value": value, "label": label} for value, label in Shop.Silhouette.choices
)
BUILDINGS = tuple({"value": value, "label": label} for value, label in Building.choices)
SHOP_BUILDINGS = BUILDINGS

# Coin unit. Amounts are stored in copper: 1 pp = 10 gp = 100 sp = 1000 cp.
COIN_UNITS = {
    "unit": "copper",
    "conversion": {
        "sp": CP_PER_SP,
        "gp": CP_PER_GP,
        "pp": CP_PER_PP,
    },
}

COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)

# Starting equipment rule for magic starting items by level
STARTING_EQUIPMENT_RULE = (
    "Items flagged with no_starting_equipment=true cannot be picked as magic "
    "starting items. The flag is off by default. Admins can set it on any item."
)

STARTING_TABLES_RULE = (
    f"Use {STARTING_READ_TOOL} to read a template where the tool is available. "
    "Class and background entries, level grants, and magic entitlements each support "
    "replacement and removal. "
    "Send the whole entry for replacements. A club admin approves each proposal. "
    "The optional template defaults to the active template and is resolved at proposal time. "
    "Use a template name, or a template ID with propose_starting_level_remove. "
    "Class entries cover levels 1 to 20. "
    f"Level grants cover levels {STARTING_LEVEL_MIN} to {STARTING_LEVEL_MAX}. "
    f"Magic bands are {', '.join(f'{lo} to {hi}' for lo, hi in MAGIC_BANDS)}. "
    f"Send up to {MAX_STARTING_LINES} starting equipment lines with quantities "
    f"from 1 to {MAX_LINE_QUANTITY}. "
    f"Choice group names can have up to {MAX_CHOICE_GROUP} characters. "
    f"{COIN_UNIT_SENTENCE}"
)

# Leaves-behind rule: what an item leaves behind when it is consumed.
LEAVES_BEHIND_RULE = (
    "leaves_behind_item_id sets the empty item an item leaves behind when it is "
    "consumed (for example a potion leaves an empty vial). It must be an item of "
    "the same club, not the item itself, not retired, and the links must not form "
    "a loop. leaves_behind_qty is how many of the empty item each consumed unit "
    f"leaves behind (1 to {MAX_LEAVES_BEHIND_QTY}, default 1). On update, send a "
    'blank ("") leaves_behind_item_id to clear the link.'
)

# Stacked price rule: value_cp is the price of value_units units, not of one unit.
STACKED_PRICE_RULE = (
    "value_cp is the price of value_units units, not of one unit (value_units "
    "defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100, "
    "value_units=20, unit_name=arrow. Weight works the same way: weight_lb is "
    "the weight of weight_units units."
)

# What each weight field returned by the item read tools means.
WEIGHT_FIELDS_RULE = (
    "Item reads return several weight fields, and none of them is the weight of a "
    "single unit. weight_hundredth_lb is the stored weight in hundredths of a pound "
    "for weight_units units (None means not listed). weight_units says how many "
    "units that weight covers (default 1). weight_lb (get_item only) is the same "
    'weight in pounds as a two-decimal string (for example "0.50"), or None when '
    'not listed. weight is a display string: for a stacked item "0.50 lb per 1,000 '
    'ball bearings" (the bundle rate for weight_units units), for a non-stacked '
    'item "1.3 lb", or "not listed" when no weight is set. weight_per_unit '
    "(search_items, stacked rows only) is the same display string as weight, so it "
    "is the bundle rate per weight_units units, not the weight of one single unit."
)

COIN_RANGE_SENTENCE = "Coin range amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp."


LIMITS = {
    "max_name": MAX_NAME,
    "max_option_name": MAX_OPTION_NAME,
    "max_description": MAX_DESCRIPTION,
    "max_text": MAX_TEXT,
    "max_tag_name": MAX_TAG_NAME,
    "max_note": MAX_NOTE,
    "max_idempotency_key": MAX_IDEMPOTENCY_KEY,
    "max_pending_per_connection": MAX_PENDING_PER_CONNECTION,
    "max_stock_lines": MAX_STOCK_LINES,
    "max_choice_label": MAX_CHOICE_LABEL,
    "max_enchantment_lines": MAX_ENCHANTMENT_LINES,
    "max_starting_lines": MAX_STARTING_LINES,
    "max_line_quantity": MAX_LINE_QUANTITY,
    "max_choice_group": MAX_CHOICE_GROUP,
    "starting_level_min": STARTING_LEVEL_MIN,
    "starting_level_max": STARTING_LEVEL_MAX,
    "magic_bands": tuple({"min_level": lo, "max_level": hi} for lo, hi in MAGIC_BANDS),
    "max_limit": MAX_LIMIT,
    "max_spell_description": MAX_SPELL_DESCRIPTION,
    "max_spell_scaling_text": MAX_SPELL_SCALING_TEXT,
    "max_spell_classes": MAX_SPELL_CLASSES,
    "spell_level_max": SPELL_LEVEL_MAX,
    "default_list_limit": DEFAULT_LIST_LIMIT,
    "min_cost": MIN_COST,
    "max_entries": MAX_ENTRIES,
    "max_entry_flavour": MAX_ENTRY_FLAVOUR,
    "max_entry_items": MAX_ENTRY_ITEMS,
    "statuses": STATUSES,
    "change_statuses": CHANGE_STATUSES,
    "list_status_all": LIST_STATUS_ALL,
    "magic_types": MAGIC_TYPES,
    "rarities": RARITIES,
    "max_symbol": MAX_SYMBOL,
    "max_unit_name": MAX_UNIT_NAME,
    "max_int": MAX_INT,
    "max_slots": MAX_SLOTS,
    "max_slot_options": MAX_SLOT_OPTIONS,
    "max_bundle_children": MAX_BUNDLE_CHILDREN,
    "max_terrain_tiles": MAX_TERRAIN_TILES,
    "terrains": TERRAINS,
    "bands": tuple(key for key, _ in BANDS),
    "shop_colors": SHOP_COLORS,
    "shop_silhouettes": SHOP_SILHOUETTES,
    "buildings": BUILDINGS,
    "shop_buildings": SHOP_BUILDINGS,
    "coin_units": COIN_UNITS,
    "max_subclass_features": MAX_SUBCLASS_FEATURES,
    "editions": EDITION_INPUTS,
}

# Maps a field name (as it appears in payloads) to the LIMITS key that governs it.
# Used by validate() for shared field checks and by describe_mcp to annotate fields.
FIELD_LIMITS = {
    "name": "max_name",
    "description": "max_text",
    "tags": "max_tag_name",
    "details": "max_text",
    "gm_details": "max_text",
    "keeper_description": "max_text",
    "note": "max_note",
    "idempotency_key": "max_idempotency_key",
    "cost": "min_cost",
    "limit": "max_limit",
}
