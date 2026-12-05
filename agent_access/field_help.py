"""Field labels and help text for proposed change forms.

Central table mapping field key -> (label, help_text).
Falls back to the key and empty string when a field has no entry.
"""

# FIELD_HELP maps field_key -> (label, help_text)
# Labels match the table labels where they exist.
# Help text is one line and does not repeat the label.
FIELD_HELP: dict[str, tuple[str, str]] = {
    # Items
    "name": ("Name", "Name, up to 200 characters."),
    "new_name": ("New name", "New name, up to 200 characters."),
    "symbol": ("Symbol", "Short symbol or abbreviation, up to 8 characters."),
    "description": ("Description", "Description, up to 5000 characters."),
    "traits": ("Traits", "Traits, up to 5000 characters."),
    "details": ("Details", "Details, up to 5000 characters."),
    "gm_details": ("GM-only details", "Details only game masters can see, up to 5000 characters."),
    "rarity": ("Rarity", "Rarity key from the allowed list."),
    "magic_type": ("Magic type", "Magic item type key from the allowed list."),
    "value_cp": (
        "Value (cp)",
        "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
    ),
    "weight_lb": ("Weight (lb)", "In pounds, up to 2 decimals. Leave blank if no weight."),
    "weight_hundredth_lb": ("Weight (lb)", "In pounds, up to 2 decimals. Leave blank if no weight."),
    "is_container": ("Is container", "Whether this item is a container with a loot table."),
    "is_stacked": ("Is stacked", "Whether this item is a stacked unit (e.g., rope, arrows)."),
    "unit_name": ("Unit name", "Name of one unit (e.g., 'foot', 'arrow'), up to 40 characters."),
    "value_units": ("Value units", "How many units per value_cp. For stacked items only."),
    "slots": ("Loot table", "Container slots and options. Each slot has a chance % and item options."),
    # Shops
    "shop_id": ("Shop", "Existing shop ID in this club."),
    "shop_ref": ("Shop (temp)", "Temporary shop reference from this bundle (e.g., $shop1)."),
    "keeper_name": ("Keeper name", "Shop keeper's name."),
    "keeper_description": ("Keeper description", "Shop keeper's description, up to 5000 characters."),
    "color": ("Color", "Shop banner color from the allowed list."),
    "silhouette": ("Silhouette", "Shop silhouette from the allowed list."),
    "building": ("Building", "Shop building type from the allowed list."),
    "street_position": ("Street position", "Position on the street, integer."),
    "sell_percent": ("Sell percent", "Percent of value the shop pays (0-1000, 100 = 100%)."),
    "buy_percent": ("Buy percent", "Percent of value the shop charges (0-1000, 100 = 100%)."),
    # Stock lines
    "lines": (
        "Stock lines",
        "List of stock changes. Each line: action (add/change/remove), "
        "item_id or item_ref, bundle_units (>=1), quantity (0 = unlimited), "
        "sell_percent (0-1000), buy_percent (0-1000).",
    ),
    "action": ("Action", "Type of stock change: add, change, or remove."),
    "item_id": ("Item", "Catalogue item ID in this club."),
    "item_ref": ("Item (temp)", "Temporary item reference from this bundle (e.g., $sword)."),
    "stock_id": ("Stock line", "Existing stock line ID to change or remove."),
    "bundle_units": ("Bundle", "Number of units per bundle (>=1, non-stacked items must be 1)."),
    "quantity": ("Quantity", "How many in stock (0 or blank = unlimited)."),
    "sell_percent_line": ("Sell %", "Percent of value the shop pays (0-1000, blank = shop default)."),
    "buy_percent_line": ("Buy %", "Percent of value the shop charges (0-1000, blank = shop default)."),
    # Downtime actions
    "cost": ("Cost (points)", "Downtime points to spend on this action (1 or more)."),
    "start_date": ("Start date", "ISO date YYYY-MM-DD when the action becomes available."),
    "end_date": ("End date", "ISO date YYYY-MM-DD when the action stops being available."),
    "entries": (
        "Reward entries",
        "List of reward table entries. Each entry: label, weight (relative chance, >=1), "
        "coins (copper, >=0), items (list of item_id + quantity). Weight is a relative chance, not a percent.",
    ),
    "label": ("Label", "Short label for this reward entry."),
    "weight": ("Weight (relative chance)", "Relative chance weight for this entry (1 or more)."),
    "coins": ("Coins (cp)", "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100."),
    "items": ("Items", "List of items in this reward: item_id and quantity (>=1)."),
    # Quests
    "max_completions": ("Max completions", "Maximum times this quest can be completed (blank = unlimited)."),
    "max_per_character": (
        "Max per character",
        "Maximum times one character can complete this quest (blank = unlimited).",
    ),
    "requirements": (
        "Requirements",
        "List of required items to start the quest. Each: item_id and quantity (>=1).",
    ),
    "rewards": (
        "Rewards",
        "List of rewards for completing the quest. Each: item_id (optional), quantity, coins (cp). "
        "Each reward needs an item or coins >= 1.",
    ),
    # Retire and feature request
    "text": ("Text", "Free-text description of the request."),
    "request": ("Request", "Free-text description of the feature request."),
    "related_change_id": ("Related change", "ID of a related proposed change."),
    "related_tool": ("Related tool", "Name of a related MCP tool."),
    # Awards (batch lines)
    "character_id": ("Character", "ID of the character who receives the award."),
    "proposed_item_id": ("Proposed item", "ID of a proposed item not yet approved."),
    "coins_cp": (
        "Coins (cp)",
        "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
    ),
    "quantity_award": ("Quantity", "How many items (items only, >=1). Default 1."),
    "note": ("Note", "Short reason for this line, up to 1000 characters."),
    "date": ("Date", "ISO date YYYY-MM-DD. Default is the batch date."),
}


def field_label(key: str) -> str:
    """Return the human label for a field key, or the key itself as fallback."""
    entry = FIELD_HELP.get(key)
    if entry:
        return entry[0]
    return key.replace("_", " ").title()


def field_help(key: str) -> str:
    """Return the help text for a field key, or empty string if none."""
    entry = FIELD_HELP.get(key)
    if entry:
        return entry[1]
    return ""