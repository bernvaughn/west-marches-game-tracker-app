"""Field labels and help text for proposed change forms.

Central table mapping field key -> (label, help_text, unit).
Falls back to the key and empty string when a field has no entry.
"""

# FIELD_HELP maps field_key -> (label, help_text, unit)
# Labels match the table labels where they exist.
# Help text is one line and does not repeat the label.
# Unit: None means no explicit unit; the MCP layer can still infer units.
FIELD_HELP: dict[str, tuple[str, str, str | None]] = {
    # Map terrain
    "map_id": ("Map", "Existing map ID in this club.", None),
    "tiles": (
        "Tiles",
        "A list of {q, r, terrain}. terrain is a key from allowed_values.terrains, "
        "or empty to clear. Up to 200.",
        None,
    ),
    # Feats, features and options
    "effects": (
        "Effects",
        "List of effects, such as {target, key, amount, value}. See effects_rule in describe_mcp. "
        "Target ac_base uses 10 + Dex plus an ability_mod or fixed amount. "
        "Use flat_base with value 1 to 20 to set the whole base and ignore Dex. "
        "Use base_ability with value 1 to 20 and an ability for a base plus that modifier, no Dex. "
        "Target ac_base needs condition no_armor, no_armor_no_shield or "
        "light_or_no_armor_no_shield. "
        "Target spellcasting takes the casting ability as its key and one of full_caster, "
        "half_caster, third_caster, pact_magic or no_slots as its amount. "
        "Target temp_hp works on a feature only. Use amount proficiency_times with value 1 to 5, "
        "or fixed with value 1 to 20.",
        None,
    ),
    # Spells
    "spell_id": ("Spell", "Existing spell ID in this club, from list_spells.", None),
    "level": ("Level", "Spell level, 0 to 9. 0 is a cantrip.", None),
    "school": (
        "School",
        "One of abjuration, conjuration, divination, enchantment, evocation, illusion, "
        "necromancy or transmutation. Blank for none.",
        None,
    ),
    "casting_time": ("Casting time", "Free text, up to 200 characters.", None),
    "range": ("Range", "Free text, up to 100 characters.", None),
    "verbal": ("Verbal", "True when the spell needs a verbal component.", None),
    "somatic": ("Somatic", "True when the spell needs a somatic component.", None),
    "material": ("Material", "The material component, up to 300 characters.", None),
    "duration": ("Duration", "Free text, up to 100 characters.", None),
    "concentration": ("Concentration", "True when the spell needs concentration.", None),
    "ritual": ("Ritual", "True when the spell can be cast as a ritual.", None),
    "classes": (
        "Classes",
        "Up to 20 class ids or class names that have this spell. A class must already exist. "
        "On an update, the list replaces the old one.",
        None,
    ),
    "attack": ("Attack", "melee or ranged for a spell attack. Blank for none.", None),
    "save_ability": ("Save", "Ability key of the saving throw, such as dexterity.", None),
    "damage_dice": ("Damage dice", "Like 8d6 or 2d8+3. Blank for none.", None),
    "damage_type": ("Damage type", "A damage type such as fire. Blank for none.", None),
    "scaling_by": (
        "Scaling by",
        "character_level or slot_level. Needed when there is a scaling table.",
        None,
    ),
    "scaling_table": (
        "Scaling table",
        "An object {columns, rows:[{level, values}]} like a feature level table.",
        None,
    ),
    "scaling_text": ("Scaling text", "How the spell grows, up to 1000 characters.", None),
    # Items
    "name": ("Name", "Up to 200 characters.", None),
    "new_name": ("New name", "Up to 200 characters.", None),
    "symbol": ("Symbol", "Short symbol or abbreviation, up to 8 characters.", None),
    "description": ("Description", "Up to 5000 characters.", None),
    "tags": (
        "Tags",
        "Tag names, 1-40 characters each. A new name becomes a tag only when an admin "
        "approves. List with list_item_tags.",
        None,
    ),
    "details": ("Details", "Up to 5000 characters.", None),
    "replace_with": (
        "Replace with",
        "Optional, on a retire. One of {name}, {item_id}, or {base_item_id, enchantment_id, "
        "choice}. Every copy of the retired item becomes the replacement, one for one, "
        "with no coin change.",
        None,
    ),
    "gm_details": (
        "GM-only details",
        "Details only game masters can see, up to 5000 characters.",
        None,
    ),
    "rarity": ("Rarity", "Key from the allowed list.", None),
    "magic_type": ("Magic type", "Magic item type key from the allowed list.", None),
    "value_cp": (
        "Value (cp)",
        "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
        "cp",
    ),
    "weight_lb": (
        "Weight (lb)",
        "In pounds, up to 2 decimals. Leave blank if the item has no weight.",
        "lb",
    ),
    "weight_hundredth_lb": (
        "Weight (lb)",
        "In pounds, up to 2 decimals. Leave blank if the item has no weight.",
        "lb",
    ),
    "is_container": ("Is container", "Whether this item is a container with a loot table.", None),
    "is_stacked": ("Is stacked", "Whether this item is a stacked unit.", None),
    "no_starting_equipment": (
        "Not allowed as starting equipment",
        "Players cannot pick this item as a magic starting item.",
        None,
    ),
    "coins_min_cp": (
        "Smallest amount (copper)",
        "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the coin range.",
        "cp",
    ),
    "coins_max_cp": (
        "Largest amount (copper)",
        "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the coin range.",
        "cp",
    ),
    "coins_round_cp": (
        "Round to (copper)",
        "Copper pieces. 5 gp is 500, 1 pp is 1,000. Leave blank to remove the "
        "coin range. Optional. The roll lands on a multiple of this step, for "
        "example 25.",
        "cp",
    ),
    "unit_name": (
        "Unit name",
        "Name of one unit (e.g., 'foot', 'arrow'), up to 40 chars.",
        None,
    ),
    "value_units": ("Value units", "How many units per value_cp.", None),
    "weight_units": ("Weight units", "How many units per weight value.", None),
    "slots": (
        "Loot table",
        "Container slots and options. Each slot has a chance % and item opts.",
        None,
    ),
    "leaves_behind_item_id": (
        "Leaves behind (item id)",
        "Item left behind when this item is consumed. Same club, not itself, "
        "not retired, no loops. Blank clears it.",
        None,
    ),
    "leaves_behind_qty": (
        "Leaves behind quantity",
        "How many of the empty item each consumed unit leaves (1-99).",
        None,
    ),
    "armor_base_ac": ("Base AC", "Armor only, 1 to 30. Needs a Dexterity rule.", None),
    "armor_dex": (
        "Dexterity rule",
        "full (light), max2 (medium) or none (heavy). Set it exactly when base AC is set.",
        None,
    ),
    "hit_die": (
        "Hit die",
        "6, 8, 10 or 12. Classes only. Blank means not set.",
        None,
    ),
    "speed": (
        "Speed (feet)",
        "Walking speed, 0 to 120. Species only. Blank clears it.",
        None,
    ),
    "sizes": (
        "Size",
        "A list of tiny, small, medium or large. Species only. An empty list clears it.",
        None,
    ),
    "speeds": (
        "Other speeds",
        'Swim, fly or climb, each in feet (0 to 120) or "walk" for equal to walking '
        "speed. Species only. An update replaces the whole map. An empty map clears it.",
        None,
    ),
    "usual_height_min_in": (
        "Lowest usual height (inches)",
        "Whole inches, 1 to 360. Species only. Set both ends or neither. Blank clears it.",
        None,
    ),
    "usual_height_max_in": (
        "Highest usual height (inches)",
        "Whole inches, 1 to 360. Species only. Not below the lowest. Blank clears it.",
        None,
    ),
    "usual_weight_min_lb": (
        "Lowest usual weight (lb)",
        "Whole pounds, 1 to 5000. Species only. Set both ends or neither. Blank clears it.",
        None,
    ),
    "usual_weight_max_lb": (
        "Highest usual weight (lb)",
        "Whole pounds, 1 to 5000. Species only. Not below the lowest. Blank clears it.",
        None,
    ),
    "personality_traits_prompts": (
        "Personality trait prompts",
        "A list of at most 5 prompts, 200 characters each. Backgrounds only. [] clears it.",
        None,
    ),
    "ideals_prompts": (
        "Ideal prompts",
        "A list of at most 5 prompts, 200 characters each. Backgrounds only. [] clears it.",
        None,
    ),
    "bonds_prompts": (
        "Bond prompts",
        "A list of at most 5 prompts, 200 characters each. Backgrounds only. [] clears it.",
        None,
    ),
    "flaws_prompts": (
        "Flaw prompts",
        "A list of at most 5 prompts, 200 characters each. Backgrounds only. [] clears it.",
        None,
    ),
    "ac_bonus": (
        "AC bonus (shield, ring or magic armor)",
        "-10 to 10, not 0.",
        None,
    ),
    "armor": ("AC", "Armor data in words.", None),
    "leaves_behind_ref": (
        "Leaves behind (temp)",
        "Temp id of an earlier item_create in the same bundle; becomes leaves_behind_item_id.",
        None,
    ),
    # Shops
    "shop_id": ("Shop", "Existing shop ID in this club.", None),
    "shop_ref": (
        "Shop (temp)",
        "Temporary shop reference from this bundle (e.g., $shop1).",
        None,
    ),
    "keeper_name": ("Keeper name", "Shop keeper's name.", None),
    "keeper_description": (
        "Keeper description",
        "Shop keeper's description, up to 5000 chars.",
        None,
    ),
    "color": ("Color", "Shop banner color from the allowed list.", None),
    "silhouette": ("Silhouette", "Shop silhouette from the allowed list.", None),
    "building": (
        "Building",
        "Town building key from allowed_values.buildings for shops, quests and downtime actions. "
        "On create, a blank uses the default for the kind.",
        None,
    ),
    "street_position": ("Street position", "Position on the street, integer.", None),
    "sell_percent": (
        "Sell percent",
        "Percent of value the shop charges (0-1000, 100 = 100%).",
        "percent",
    ),
    "buy_percent": (
        "Buy percent",
        "Percent of value the shop pays (0-1000, 100 = 100%).",
        "percent",
    ),
    "departments": (
        "Departments",
        "Ordered list of club item tag names (at most 12). Highest rank first.",
        None,
    ),
    "buy_mode": (
        "Buy mode",
        "What the shop buys: everything, whitelist (buy list only) or stocked "
        "(stock plus buy list).",
        None,
    ),
    "buy_list": (
        "Buy list",
        "Entries with item_id or tag and an optional buy_percent (0-1000, null = shop rate).",
        None,
    ),
    # Stock lines
    "lines": (
        "Lines",
        "Stock lines: item_id or item_ref, bundle_units (>=1), quantity, "
        "sell_percent, buy_percent. Starting equipment lines: item_id, "
        "quantity 1-99, optional choice_group.",
        None,
    ),
    "action": ("Action", "Type of stock change: add, change, or remove.", None),
    # Enchantments
    "name_pattern": (
        "Name pattern",
        "Result name with {base} once, for example {base} +1. Up to 200 characters.",
        None,
    ),
    "flat_cp": (
        "Flat price",
        "Copper pieces added per base item. 10 cp = 1 sp, 10 sp = 1 gp. So 1 gp is 100.",
        "cp",
    ),
    "tags_added": ("Tags added", "Tag names the enchanted item gains.", None),
    "tags_removed": ("Tags removed", "Tag names the enchanted item loses.", None),
    "require_all": ("Base needs all of these tags", "The base item must have every tag.", None),
    "require_any": ("Base needs any of these tags", "The base item must have one tag.", None),
    "require_none": ("Base needs none of these tags", "The base item must have no tag.", None),
    "cannot_be_removed": (
        "Cannot be removed",
        "A player cannot strip this enchantment from an item.",
        None,
    ),
    "choice_label": ("Choice label", "Prompt for the choice, up to 100 characters.", None),
    "choices": ("Choices", "List of allowed choices. Empty means no choice.", None),
    "choice": ("Choice", "One of the enchantment's choices, when it has any.", None),
    "enchantment_id": ("Enchantment", "ID from list_enchantments, in this club.", None),
    "enchantment_ref": (
        "Enchantment (temp)",
        "Temporary enchantment reference from this bundle.",
        None,
    ),
    "base_item_id": ("Base item", "Catalogue item ID that gets the enchantment.", None),
    "base_item_ref": ("Base item (temp)", "Temporary item reference from this bundle.", None),
    "enchantment_lines": (
        "Enchantment lines",
        "Actions add, change or remove, by enchantment_id. Up to 50.",
        None,
    ),
    "enchantment_choice": (
        "Enchantment choice",
        "Choice for the enchantment, when it has choices.",
        None,
    ),
    "item_id": ("Item", "Catalogue item ID in this club.", None),
    "item_ref": (
        "Item (temp)",
        "Temporary item reference from this bundle (e.g., $sword).",
        None,
    ),
    "stock_id": ("Stock line", "Existing stock line ID to change or remove.", None),
    "bundle_units": (
        "Bundle",
        "Number of units per bundle (>=1, non-stacked items must be 1).",
        None,
    ),
    "quantity": ("Quantity", "How many in stock (0 or blank = unlimited).", None),
    # Downtime actions
    "cost": ("Cost (points)", "Downtime points to spend on this action (1 or more).", "points"),
    "start_date": (
        "Start date",
        "ISO date YYYY-MM-DD when the action becomes available.",
        None,
    ),
    "end_date": (
        "End date",
        "ISO date YYYY-MM-DD when the action stops being available.",
        None,
    ),
    "entries": (
        "Reward entries",
        "List of reward table entries. Each: label, weight (relative chance, >=1), "
        "coins (copper, >=0), items (item_id + qty), `flavour` (optional, up to 200 characters). "
        "Weight is relative chance, not a percent.",
        None,
    ),
    "adventure": (
        "Adventure",
        "Optional prompts with choices. The first prompt is the root; goes_to names a local "
        "prompt key or an outcome table. A gate is item_id, tag, or ability with min 1 to 30. "
        "Entries default to shown; shown false is secret. Entries take an optional `flavour`. "
        "Weight is relative chance and coins are copper. Bundles may use item_ref for new items.",
        None,
    ),
    "label": ("Label", "Short label for this reward entry.", None),
    "flavour": (
        "Flavor",
        "Optional line the player reads under the result, up to 200 characters.",
        None,
    ),
    "weight": (
        "Weight (relative chance)",
        "Relative chance weight for this entry (1 or more).",
        None,
    ),
    "coins": (
        "Coins (cp)",
        "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. 1gp=100cp.",
        "cp",
    ),
    "items": ("Items", "List of items in this reward: item_id and quantity (>=1).", None),
    # Quests
    "max_completions": (
        "Max completions",
        "Max times quest can be completed (blank=unlimited).",
        None,
    ),
    "max_per_character": (
        "Max per character",
        "Maximum times one character can complete this quest (blank=unlimited).",
        None,
    ),
    "requirements": (
        "Requirements",
        "List of required items to start the quest. Each: item_id and quantity (>=1).",
        None,
    ),
    "rewards": (
        "Rewards",
        "List of rewards for completing the quest. Each: item_id (optional), "
        "quantity, coins (cp). Each reward needs an item or coins >= 1.",
        None,
    ),
    # Retire and feature request
    "text": ("Text", "Free-text description of the request.", None),
    "request": ("Request", "Free-text description of the feature request.", None),
    "related_change_id": (
        "Related change",
        "ID of a related proposed change.",
        None,
    ),
    "related_tool": ("Related tool", "Name of a related MCP tool.", None),
    # Awards (batch lines)
    "character_id": (
        "Character",
        "ID of the character who receives the award.",
        None,
    ),
    "proposed_item_id": (
        "Proposed item",
        "ID of a proposed item not yet approved.",
        None,
    ),
    "coins_cp": (
        "Coins (cp)",
        "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
        "cp",
    ),
    "gold_option_cp": (
        "Gold instead of the kit",
        "Option B: copper pieces a character may take instead of the kit. 5000 is 50 gp. "
        "Omit to keep the amount, null for kit only.",
        "cp",
    ),
    "note": ("Note", "Short reason for this line, up to 1000 characters.", None),
    "date": ("Date", "ISO date YYYY-MM-DD. Default is the batch date.", None),
    # Starting equipment fields
    "class_name": (
        "Class name",
        "Character class name, matched case-insensitively.",
        None,
    ),
    "background": (
        "Background",
        "Name of the background, matched case-insensitively.",
        None,
    ),
    "min_level": (
        "Min level",
        "Minimum level, 2 to 20.",
        None,
    ),
    "max_level": (
        "Max level",
        "Maximum level, 2 to 20.",
        None,
    ),
    "entry_id": (
        "Entry ID",
        "Existing entry ID from list_starting_equipment.",
        None,
    ),
    "template": (
        "Template",
        "Name of the template, matched case-insensitively. Blank uses the active template.",
        None,
    ),
    "template_id": (
        "Template ID",
        "ID of the template resolved at proposal time.",
        None,
    ),
    "template_name": (
        "Template name",
        "Name of the template resolved at proposal time.",
        None,
    ),
    "active_template_id": (
        "Active template ID",
        "ID of the club's active starting template.",
        None,
    ),
    "coin_bag_item_id": (
        "Coin bag item",
        "ID of a coin bag item of this club.",
        None,
    ),
    "rarities": (
        "Rarities",
        "List of rarity counts, one per rarity.",
        None,
    ),
    "count": (
        "Count",
        "Number of items of this rarity (1 to 99).",
        None,
    ),
    "choice_group": (
        "Choice group",
        "Optional choice group name; at least two lines needed for a choice group.",
        None,
    ),
    "table": (
        "Table",
        "Starting table: coins or magic.",
        None,
    ),
    "idempotency_key": (
        "Idempotency key",
        "Optional deduplication key, up to 200 characters.",
        None,
    ),
}

"""
UNITS maps field key to a unit word for MCP tool descriptions.
Keys not listed here have no explicit unit.
"""
UNITS: dict[str, str] = {
    "value_cp": "cp",
    "flat_cp": "cp",
    "weight_lb": "lb",
    "weight_hundredth_lb": "lb",
    "sell_percent": "percent",
    "buy_percent": "percent",
    "cost": "points",
    "coins": "cp",
    "coins_cp": "cp",
    "gold_option_cp": "cp",
    "coins_min_cp": "cp",
    "coins_max_cp": "cp",
    "coins_round_cp": "cp",
}


def field_label(key: str) -> str:
    """Return the human label for a field key, or the key itself as fallback."""
    entry = FIELD_HELP.get(key)
    if entry:
        return entry[0]
    return key


def field_help(key: str) -> str:
    """Return the help text for a field key, or empty string if none."""
    entry = FIELD_HELP.get(key)
    if entry:
        return entry[1]
    return ""


def field_unit(key: str) -> str | None:
    """Return the unit for a field key, or None if none."""
    entry = FIELD_HELP.get(key)
    if entry and entry[2]:
        return entry[2]
    return UNITS.get(key)
