"""Agent tool: describe the MCP server's tools, kinds, limits and allowed values.

Read only. Club scoped (but returns the same data for any club).
"""

from typing import Any

from asgiref.sync import async_to_sync

from accounts.features import FEATURES_BY_KEY
from agent_access.change_kinds import all_kinds, feature_off_message
from agent_access.field_help import field_unit
from agent_access.mcp.limits import FIELD_LIMITS, LIMITS, STARTING_EQUIPMENT_RULE
from agent_access.mcp.server import TOOL_FEATURES, agent_tool, server
from agent_access.mcp.tools_features import ROUTING_RULE


def _is_int_value(value: Any) -> bool:
    """Return True if value is an int (not bool, not list, not tuple, not dict)."""
    return isinstance(value, int) and not isinstance(value, bool)


@agent_tool(read_only=True)
def describe_mcp(ctx) -> dict[str, Any]:
    """Describe this MCP server: tools, kinds, limits, and allowed values.

    Returns:
    - tools: list of {name, description, fields[], accepts_idempotency_key, read_only}
      Each field has: name, type, required, default, enum, limit {key, value}
    - kinds: list of {key, label} from the change kind registry
    - limits: all integer values from LIMITS (e.g., max_name, min_cost)
    - allowed_values: all non-integer values from LIMITS (e.g., statuses, magic_types,
      shop_colors, shop_silhouettes, shop_buildings, coin_units)
    - cost_rule: human-readable rule for downtime action cost
    - coin_rule: human-readable rule for the coin unit (copper pieces)
    - rotation_rule: human-readable rule for rotation fields (start_date/end_date map
      to open_date/close_date; no end date means never closes; at least one shop;
      update replaces the shop list; retire sets the end date and never deletes;
      stale refusal at approval; past dates allowed)
    - bundle_rule: human-readable rule for bundles (child kinds, order, name reuse,
      dependency refusal, 25-child limit)
    - paging_rule: how to page through the read lists that support it
    - routing_rule: when to use report_to_site_admins vs propose_feature_request
    """
    # 1. Tools from the MCP server registry. Tools whose feature is off for
    # this club are hidden here (the call-time gate in agent_tool refuses
    # them too).
    tools = async_to_sync(server.list_tools)()
    tools_out = []
    for tool in tools:
        name = getattr(tool, "name", "")
        feature = TOOL_FEATURES.get(name)
        if feature is not None and feature_off_message(ctx.club, feature) is not None:
            continue
        # tool is a Tool object with name, description, input_schema
        schema = getattr(tool, "input_schema", {}) or {}
        props = schema.get("properties", {}) or {}
        required = set(schema.get("required", []) or [])

        fields_out = []
        for field_name, field_schema in props.items():
            field_type = field_schema.get("type", "string")
            field_enum = field_schema.get("enum")
            field_default = field_schema.get("default")
            is_required = field_name in required

            field_info = {
                "name": field_name,
                "type": field_type,
                "required": is_required,
            }
            if field_default is not None:
                field_info["default"] = field_default
            if field_enum is not None:
                field_info["enum"] = field_enum

            # Attach limit info if this field is in FIELD_LIMITS
            if field_name in FIELD_LIMITS:
                limit_key = FIELD_LIMITS[field_name]
                limit_value = LIMITS.get(limit_key)
                if limit_value is not None:
                    field_info["limit"] = {"key": limit_key, "value": limit_value}

            # Attach unit info from field_help UNITS map
            unit = field_unit(field_name)
            if unit:
                field_info["unit"] = unit

            fields_out.append(field_info)

        # Check if tool accepts idempotency_key (has the parameter)
        accepts_idempotency = "idempotency_key" in props

        # Tool read_only comes from the MCP annotations (set by @agent_tool)
        annotations = getattr(tool, "annotations", None)
        read_only = bool(annotations and getattr(annotations, "read_only_hint", False))

        tools_out.append(
            {
                "name": getattr(tool, "name", ""),
                "description": getattr(tool, "description", "") or "",
                "fields": fields_out,
                "accepts_idempotency_key": accepts_idempotency,
                "read_only": read_only,
            }
        )

    # 2. Kinds from the registry. Kinds whose feature is off for this club
    # are hidden here.
    kinds_out = []
    for kind in all_kinds():
        if kind.feature is not None and feature_off_message(ctx.club, kind.feature) is not None:
            continue
        kinds_out.append({"key": kind.key, "label": kind.label})

    # 3. MCP feature flags for the toggled features (shops, quests, downtime).
    # Always present so clients that read them do not break.
    MCP_FEATURES = ("shops", "quests", "downtime")
    features_out = []
    off_labels = []
    for key in MCP_FEATURES:
        off_message = feature_off_message(ctx.club, key)
        enabled = off_message is None
        features_out.append({"key": key, "label": FEATURES_BY_KEY[key].label, "enabled": enabled})
        if off_message is not None:
            off_labels.append(FEATURES_BY_KEY[key].label)

    if len(off_labels) == 1:
        features_off_rule = f"{off_labels[0]} is turned off for this club."
    elif off_labels:
        features_off_rule = (
            f"{', '.join(off_labels[:-1])} and {off_labels[-1]} are turned off for this club."
        )
    else:
        features_off_rule = ""

    # 3. Limits and allowed_values split by type
    limits_out = {}
    allowed_values_out = {}
    for key, value in LIMITS.items():
        if _is_int_value(value):
            limits_out[key] = value
        else:
            # Lists, tuples, dicts -> allowed_values
            # Convert tuples to lists for JSON
            if isinstance(value, (tuple, set)):
                allowed_values_out[key] = list(value)
            elif isinstance(value, dict):
                allowed_values_out[key] = {
                    k: (list(v) if isinstance(v, (tuple, set)) else v) for k, v in value.items()
                }
            else:
                allowed_values_out[key] = value

    # 4. Cost rule in words. Dropped when downtime is off for this club
    # (key stays present but empty so clients that read it do not break).
    downtime_off = feature_off_message(ctx.club, "downtime") is not None
    if downtime_off:
        cost_rule = ""
    else:
        cost_rule = (
            "Downtime actions cost a whole number of downtime points (1 or more). "
            'There is no cost unit: no "days" unit, no coin cost, no item cost. '
            "Points are spent at downtime actions; items and coins are spent "
            "elsewhere (quests, shops)."
        )

    # 5. Coin rule in words
    coin_rule = (
        "Coin amounts are stored in copper pieces (cp). "
        "10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50 cp."
    )

    # 6. Coin range rule in words
    coin_range_rule = (
        "A container may carry an optional coin range: coins_min_cp, coins_max_cp, "
        "coins_round_cp, all in copper pieces. 5 gp = 500 cp, 1 pp = 1,000 cp. "
        "A range on a non-container is refused. On update, unset keeps the value "
        "and an explicit blank clears it."
    )

    # 7. Rotation rule in words. Dropped when shops is off for this club
    # (key stays present but empty so clients that read it do not break).
    shops_off = feature_off_message(ctx.club, "shops") is not None
    if shops_off:
        rotation_rule = ""
    else:
        rotation_rule = (
            "A rotation has a name, a start date (start_date) and an optional end date "
            "(end_date), which map to the rotation's open_date and close_date. No end "
            "date means the rotation never closes. At least one shop is required on "
            "create and on update; the shop list replaces the whole list on update. "
            "Shops are named by shop_id, or by shop_ref (a temp id of a shop in the "
            "same bundle) when the rotation is a bundle child. Retire sets the end "
            "date (defaults to today) and never deletes a rotation. Update and retire "
            "name a rotation by rotation_id and are refused if the rotation changed "
            "since the proposal (stale check). Past dates are allowed. In a bundle, "
            "the rotation waits for its shops and a bundle may hold at most one "
            "rotation."
        )

    # 7. Weight rule in words
    weight_rule = (
        "Reward entry weight is a relative chance, not a percent. "
        "Higher weight means proportionally higher chance."
    )

    # 8. Paging rule for the read lists
    paging_rule = (
        "Read lists page with `offset` and `limit`: `offset` defaults to 0, "
        "`limit` defaults to 25 and is capped at 100. A negative offset is "
        "treated as 0. Every read list returns `total` (all rows matching the "
        "filters), `has_more`, and the `offset` and `limit` used. To page to "
        "the end, repeat the call with `offset += limit` until `has_more` is "
        "false."
    )

    # 8. Units dict for common fields
    units = {
        "weight_lb": "pounds",
        "value_cp": "copper",
        "coins": "copper",
        "coins_cp": "copper",
        "coins_min_cp": "copper",
        "coins_max_cp": "copper",
        "coins_round_cp": "copper",
        "cost": "downtime points",
        "entries[].weight": "relative chance",
        "sell_percent": "percent",
        "buy_percent": "percent",
    }

    # 9. Shop dates rule. Dropped when shops is off for this club
    # (key stays present but empty so clients that read it do not break).
    if shops_off:
        shop_dates_rule = ""
    else:
        shop_dates_rule = (
            "propose_shop and bundle shops accept optional start_date and end_date "
            "(ISO YYYY-MM-DD). When start_date is given, approval creates the shop "
            "plus a one-shop rotation named after the shop, open from start_date "
            "through end_date (inclusive). end_date requires start_date and must "
            "not be before it. With no dates, no rotation is made, so the shop will "
            "not show on the street or agenda until a rotation holds it. "
            "A shop with start_date or end_date must not also appear in the "
            "rotation's shops by shop_ref; the bundle is refused and the message "
            "names both."
        )

    # 10. Starting equipment rule
    starting_equipment_rule = STARTING_EQUIPMENT_RULE

    # 11. Item usage rule
    item_usage_rule = (
        "get_item_usage(item_id) returns a full report of where an item is used: "
        "container loot slots, shop stock, quest requirements/rewards, downtime rewards, "
        "starting equipment lines, plus aggregate counts (characters holding, stalls, "
        "starting requests, magic slots, pending batch lines). Each list is capped at "
        "25 rows with a total count. GM-only unknown slots are hidden for non-GM callers. "
        "Warn-only: propose_item_retire and propose_item_update (when renaming) include "
        "a 'warnings' list summarizing references. validate also returns warnings for "
        "these kinds. Admin review page shows a 'Where this item is used' card. "
        "Approval is never blocked; references are not changed automatically."
    )

    # 12. Routing rule for site feedback vs club proposals
    routing_rule = (
        f"{ROUTING_RULE} "
        "Example report_to_site_admins: "
        '"Add a per-option hidden flag to container slots." '
        "Example propose_feature_request: "
        '"Ask the club admins to add a Cloak of Elvenkind to the loot table."'
    )

    # 13. Bundle rule in words
    bundle_rule = (
        "propose_bundle takes one child list of at most 25 children: item_retires, "
        "item_updates, items (new items), shops, stock, at most one rotation, at most "
        "one downtime action, at most one quest. Children apply in the order listed: "
        "item retires, then item updates, then new items, then shops, stock, the "
        "rotation, the action, the quest. Validation runs in the same order, so a name "
        "freed by an earlier retire or rename can be reused by a later update or new "
        'item: retiring "Rope" and renaming "Hempen rope (50 ft)" to "Rope" in one '
        "bundle validates and approves in one step. Only one update or retire child "
        "may target the same item name. Approving one child alone is refused while a "
        "child it depends on is still pending, and the refusal names that child. "
        "Approval applies all pending children in one transaction; undo reverses them "
        "in reverse order."
    )

    return {
        "tools": tools_out,
        "kinds": kinds_out,
        "limits": limits_out,
        "allowed_values": allowed_values_out,
        "features": features_out,
        "features_off_rule": features_off_rule,
        "cost_rule": cost_rule,
        "coin_rule": coin_rule,
        "coin_range_rule": coin_range_rule,
        "rotation_rule": rotation_rule,
        "weight_rule": weight_rule,
        "paging_rule": paging_rule,
        "units": units,
        "shop_dates_rule": shop_dates_rule,
        "starting_equipment_rule": starting_equipment_rule,
        "item_usage_rule": item_usage_rule,
        "routing_rule": routing_rule,
        "bundle_rule": bundle_rule,
    }
