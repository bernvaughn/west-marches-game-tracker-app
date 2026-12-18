"""Agent tools: propose new catalogue items.

A proposal never creates an items.Item. A game master or club admin must approve it first.
"""

from typing import Annotated, Any

from mcp.server.mcpserver import Context
from pydantic import BeforeValidator

from accounts.permissions import can_see_gm_details
from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_TAG_NAME,
)
from agent_access.models import ProposedChange, ProposedItem
from agent_access.similar_names import find_similar_item_names, format_similar_warning
from items.models import Item
from items.where_used import usage_warnings
from ledger.coins import format_coins

from ._common import (
    absolute_url,
    decided_at,
    serialize_change,
    submit_proposal,
)
from .server import ToolError, agent_tool


def _reject_bool(v):
    """Pydantic validator to reject bool while accepting int/str."""
    if isinstance(v, bool):
        raise ValueError("must be a whole number of copper pieces, not a boolean")
    return v


CoinValue = Annotated[int | str | None, BeforeValidator(_reject_bool)]


def _serialize(p, mcp_ctx):
    return {
        "proposed_item_id": p.pk,
        "name": p.name,
        "description": p.description,
        "tags": list(p.tags or []),
        "details": p.details,
        "gm_details": p.gm_details,
        "value_cp": p.value_cp,
        "value": format_coins(p.value_cp) if p.value_cp else "",
        "status": p.status,
        "approved_item_id": p.approved_item_id,
        "review_url": absolute_url(mcp_ctx, "agent_access:proposed_item_detail", p.club, p.pk),
    }


# Serializer for ProposedChange: before_applied + note_created + decided timestamp
def _serialize_change(change: ProposedChange, mcp_ctx: Context) -> dict[str, Any]:
    base = serialize_change(change, mcp_ctx, before_applied=True, note_created=True)
    base["decided"] = decided_at(change)
    return base


@agent_tool
def propose_item(
    ctx,
    mcp_ctx: Context,
    name: str,
    description: str = "",
    details: str = "",
    gm_details: str = "",
    symbol: str = "",
    rarity: str = "",
    magic_type: str = "",
    value_cp: int = 0,
    weight_lb: str | None = None,
    weight_units: int = 1,
    is_container: bool = False,
    is_stacked: bool = False,
    no_starting_equipment: bool = False,
    unit_name: str = "",
    value_units: int = 1,
    slots: list | None = None,
    coins_min_cp: CoinValue = None,
    coins_max_cp: CoinValue = None,
    coins_round_cp: CoinValue = None,
    leaves_behind_item_id: CoinValue = None,
    leaves_behind_qty: CoinValue = None,
    armor_base_ac: CoinValue = None,
    armor_dex: str | None = None,
    ac_bonus: CoinValue = None,
    tags: list[str] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new catalogue item. It is not usable until a game master approves it.

    Accepts every stored item field plus `slots` for containers.
    Refused if an active item already has this name.
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    A similar name only warns: it does not block proposing.

    Limits: name 200 chars, text fields 5000 chars, symbol 8 chars, unit_name 40 chars,
    value_cp 0..2147483647, weight_lb up to 2 decimals (in pounds), weight_units >= 1,
    value_units >= 1.
    At most 20 pending item_create proposals per connection.

    Units: weight_lb is the weight of weight_units units in pounds
    (e.g., 2.0 for 1,000 ball bearings).
    value_cp is the price of value_units units, not of one unit (value_units
    defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100,
    value_units=20, unit_name=arrow. Weight works the same way: weight_lb is
    the weight of weight_units units.
    value_cp is in copper pieces.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    Coin amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp.
    `no_starting_equipment` true means players cannot pick the item as a magic starting item.
    Pass coins_min_cp, coins_max_cp, coins_round_cp (all in copper) for a coin
    range on a container. Send blank to clear.
    Pass leaves_behind_item_id to set the empty item this item leaves behind when
    consumed (same club, not itself, not retired, no loops) and leaves_behind_qty
    for how many per unit consumed (1-99, default 1).
    `tags` is a list of tag names, 1-40 characters each. A name that matches a club
    tag (ignoring case) uses that tag; see list_item_tags. A name no tag has yet is
    shown as new and becomes a tag only when a club admin approves. A retired tag is
    refused unless the item already has it. The list replaces the item's tags. Tags
    drive shop departments, buy lists, enchantment rules and adventure gates, so
    prefer an existing tag.
    armor_base_ac (1-30) and armor_dex (full, max2 or none) go together. ac_bonus is
    -10 to 10, not 0: a shield, a ring or magic armor. Send "" to clear. No tool marks
    worn items or sets the AC method.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    for label, text in (
        ("description", description),
        ("details", details),
        ("gm_details", gm_details),
    ):
        if len(text or "") > MAX_DESCRIPTION:
            raise ToolError(f"{label} must be at most {MAX_DESCRIPTION} characters.")
    if isinstance(value_cp, bool) or not isinstance(value_cp, int) or value_cp < 0:
        raise ToolError("value_cp must be a whole number of copper pieces, 0 or more.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if description:
        raw["description"] = description
    if details:
        raw["details"] = details
    if gm_details:
        raw["gm_details"] = gm_details
    if symbol:
        raw["symbol"] = symbol
    if rarity:
        raw["rarity"] = rarity
    if magic_type:
        raw["magic_type"] = magic_type
    if value_cp != 0:
        raw["value_cp"] = value_cp
    if weight_lb is not None:
        raw["weight_lb"] = weight_lb
    if weight_units != 1:
        raw["weight_units"] = weight_units
    if is_container:
        raw["is_container"] = True
    if is_stacked:
        raw["is_stacked"] = True
    if no_starting_equipment:
        raw["no_starting_equipment"] = True
    if unit_name:
        raw["unit_name"] = unit_name
    if value_units != 1:
        raw["value_units"] = value_units
    if slots is not None:
        raw["slots"] = slots
    if coins_min_cp is not None:
        raw["coins_min_cp"] = coins_min_cp
    if coins_max_cp is not None:
        raw["coins_max_cp"] = coins_max_cp
    if coins_round_cp is not None:
        raw["coins_round_cp"] = coins_round_cp
    if leaves_behind_item_id is not None:
        raw["leaves_behind_item_id"] = leaves_behind_item_id
    if leaves_behind_qty is not None:
        raw["leaves_behind_qty"] = leaves_behind_qty
    for key, value in (
        ("armor_base_ac", armor_base_ac),
        ("armor_dex", armor_dex),
        ("ac_bonus", ac_bonus),
    ):
        if value is not None:
            raw[key] = value
    if tags is not None:
        raw["tags"] = tags

    club = ctx.club

    result = submit_proposal(
        ctx,
        mcp_ctx,
        "item_create",
        "item",
        raw,
        note,
        idempotency_key,
        serialize_change,
        dedupe=("name", name),
    )
    # Similar item names warning (never blocks)
    matches = find_similar_item_names(club, name, exclude_change_ids=[result["proposed_change_id"]])
    warnings = [format_similar_warning(matches)] if matches else []
    return result | {"warnings": warnings, "similar_items": matches if matches else []}


@agent_tool
def propose_item_update(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str | None = None,
    details: str | None = None,
    gm_details: str | None = None,
    symbol: str | None = None,
    rarity: str | None = None,
    magic_type: str | None = None,
    value_cp: int | None = None,
    weight_lb: str | None = None,
    weight_units: int | None = None,
    is_container: bool | None = None,
    is_stacked: bool | None = None,
    no_starting_equipment: bool | None = None,
    unit_name: str | None = None,
    value_units: int | None = None,
    slots: list | None = None,
    coins_min_cp: CoinValue = None,
    coins_max_cp: CoinValue = None,
    coins_round_cp: CoinValue = None,
    leaves_behind_item_id: CoinValue = None,
    leaves_behind_qty: CoinValue = None,
    armor_base_ac: CoinValue = None,
    armor_dex: str | None = None,
    ac_bonus: CoinValue = None,
    tags: list[str] | None = None,
    new_name: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Change named fields of one catalogue item.

    Identifies the item by name (case-insensitive). At least one field must be
    provided. Use `new_name` to rename. `slots` replaces the whole loot table.
    Nothing changes until a club admin approves it.

    Refused if the item changed since the proposal (stale) at approval time.

    To retire one item and rename another to its freed name in one approved
    step, use propose_bundle with `item_retires` and `item_updates`.

    A similar name only warns: it does not block proposing.

    Limits: text fields 5000 chars, symbol 8 chars, unit_name 40 chars,
    value_cp 0..2147483647, weight_lb up to 2 decimals (in pounds), weight_units >= 1,
    value_units >= 1.
    At most 20 pending item_update proposals per connection.

    Units: weight_lb is the weight of weight_units units in pounds
    (e.g., 2.0 for 1,000 ball bearings).
    value_cp is the price of value_units units, not of one unit (value_units
    defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100,
    value_units=20, unit_name=arrow. Weight works the same way: weight_lb is
    the weight of weight_units units.
    value_cp is in copper pieces.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    Coin amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp.
    `no_starting_equipment` true means players cannot pick the item as a magic starting item.
    Pass coins_min_cp, coins_max_cp, coins_round_cp (all in copper) to set a coin
    range on a container. Send blank ("") to clear all three. Unset (None) keeps
    the current value.
    Set leaves_behind_item_id to the item this leaves behind when consumed (same
    club, not itself, not retired, no loops); send blank ("") to clear it. Unset
    (None) keeps the current value. leaves_behind_qty is how many of the empty
    item each consumed unit leaves (1-99, default 1).
    `tags` is a list of tag names, 1-40 characters each. A name that matches a club
    tag (ignoring case) uses that tag; see list_item_tags. A name no tag has yet is
    shown as new and becomes a tag only when a club admin approves. A retired tag is
    refused unless the item already has it. The list replaces the item's tags. Tags
    drive shop departments, buy lists, enchantment rules and adventure gates, so
    prefer an existing tag.
    armor_base_ac (1-30) and armor_dex (full, max2 or none) go together. ac_bonus is
    -10 to 10, not 0: a shield, a ring or magic armor. Send "" to clear. No tool marks
    worn items or sets the AC method.
    Omit `tags` to keep them; send [] to clear them. A generated (enchanted) item
    cannot be changed; its tags come from its base and enchantment.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if description is not None:
        raw["description"] = description
    if details is not None:
        raw["details"] = details
    if gm_details is not None:
        raw["gm_details"] = gm_details
    if symbol is not None:
        raw["symbol"] = symbol
    if rarity is not None:
        raw["rarity"] = rarity
    if magic_type is not None:
        raw["magic_type"] = magic_type
    if value_cp is not None:
        raw["value_cp"] = value_cp
    if weight_lb is not None:
        raw["weight_lb"] = weight_lb
    if weight_units is not None:
        raw["weight_units"] = weight_units
    if is_container is not None:
        raw["is_container"] = is_container
    if is_stacked is not None:
        raw["is_stacked"] = is_stacked
    if no_starting_equipment is not None:
        raw["no_starting_equipment"] = no_starting_equipment
    if unit_name is not None:
        raw["unit_name"] = unit_name
    if value_units is not None:
        raw["value_units"] = value_units
    if slots is not None:
        raw["slots"] = slots
    if coins_min_cp is not None:
        raw["coins_min_cp"] = coins_min_cp
    if coins_max_cp is not None:
        raw["coins_max_cp"] = coins_max_cp
    if coins_round_cp is not None:
        raw["coins_round_cp"] = coins_round_cp
    if leaves_behind_item_id is not None:
        raw["leaves_behind_item_id"] = leaves_behind_item_id
    if leaves_behind_qty is not None:
        raw["leaves_behind_qty"] = leaves_behind_qty
    for key, value in (
        ("armor_base_ac", armor_base_ac),
        ("armor_dex", armor_dex),
        ("ac_bonus", ac_bonus),
    ):
        if value is not None:
            raw[key] = value
    if tags is not None:
        raw["tags"] = tags
    if new_name is not None:
        raw["new_name"] = new_name

    if len(raw) == 1:
        raise ToolError("At least one field to change must be provided.")

    club = ctx.club

    result = submit_proposal(
        ctx,
        mcp_ctx,
        "item_update",
        "item update",
        raw,
        note,
        idempotency_key,
        serialize_change,
        dedupe=("name", name),
    )
    # Compute similar names warning for rename (after submit so we can
    # exclude the existing proposal on idempotent repeat)
    new_name = raw.get("new_name")
    warnings = []
    similar_items = []
    if new_name:
        item_to_rename = (
            Item.objects.for_club(club).filter(name__iexact=name, retired=False).first()
        )
        exclude_item_pk = item_to_rename.pk if item_to_rename else None
        matches = find_similar_item_names(
            club,
            new_name,
            exclude_item_pk=exclude_item_pk,
            exclude_change_ids=[result["proposed_change_id"]],
        )
        warnings = [format_similar_warning(matches)] if matches else []
        similar_items = matches if matches else []
        # Item usage warnings for rename
        can_see_gm = can_see_gm_details(ctx.user, club)
        usage_warns = usage_warnings(club, "item_update", raw, can_see_gm=can_see_gm)
        warnings.extend(usage_warns)

    return result | {"warnings": warnings, "similar_items": similar_items}


@agent_tool
def propose_item_retire(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    note: str = "",
    idempotency_key: str = "",
    replace_with: dict | None = None,
) -> dict[str, Any]:
    """Retire a catalogue item by setting retired=True.

    Never deletes an item. Nothing changes until a club admin approves it.

    Optional `replace_with` names a replacement, in one of three forms:
    {"name": "<active item name>"}, {"item_id": N}, or
    {"base_item_id": N, "enchantment_id": N, "choice": "..."} (choice optional;
    the enchanted item is made if it does not exist). On approval every copy a
    character holds becomes the replacement, one for one, with no coin change.
    The places that name the item (stalls, shop stock, wish lists, loot
    parcels, starting equipment, open requests, quests, goals) follow it.
    Refused when the replacement is retired, is the same item, belongs to
    another club, or the enchantment cannot go on the base item; the error is
    on `replace_with`. Undo swaps the copies back and skips copies sold, given
    away or used since; the undo note says how many. Refs ($temp ids) work
    only in propose_bundle.

    Identifies the item by name (case-insensitive). Refused if the item's
    retired status changed since the proposal (stale) at approval time.

    To retire an item and let another child of the same bundle take its name
    (a rename or a new item), use propose_bundle with `item_retires` plus
    `item_updates` or `items`.

    Limits: name 200 chars, note 2000 chars.
    At most 20 pending item_retire proposals per connection.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if replace_with is not None:
        raw["replace_with"] = replace_with

    club = ctx.club

    # Compute warnings before submit_proposal (also covers idempotent repeat case)
    can_see_gm = can_see_gm_details(ctx.user, club)
    usage_warns = usage_warnings(club, "item_retire", raw, can_see_gm=can_see_gm)

    result = submit_proposal(
        ctx,
        mcp_ctx,
        "item_retire",
        "item retire",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )
    return result | {"warnings": usage_warns}


def _propose_tag_kind(ctx, mcp_ctx, kind, label, name, note, idempotency_key):
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_TAG_NAME:
        raise ToolError(f"name must be at most {MAX_TAG_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    return submit_proposal(
        ctx,
        mcp_ctx,
        kind,
        label,
        {"name": name},
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool
def propose_tag(
    ctx, mcp_ctx: Context, name: str = "", note: str = "", idempotency_key: str = ""
) -> dict[str, Any]:
    """Propose a new item tag. Nothing changes until a club admin approves it.

    The name is stored in lower case, 1 to 40 characters. Refused when a tag with
    that name exists, ignoring case, retired tags included.

    Limits: name 40 chars, note 2000 chars.
    """
    return _propose_tag_kind(ctx, mcp_ctx, "tag_create", "tag create", name, note, idempotency_key)


@agent_tool
def propose_tag_retire(
    ctx, mcp_ctx: Context, name: str = "", note: str = "", idempotency_key: str = ""
) -> dict[str, Any]:
    """Propose retiring a tag. Only a club admin's connection can propose this.

    Same effect as retiring the tag in the app: items keep it, and new items
    cannot use it. Refused for a retired tag or a tag that gates an adventure
    choice. Nothing changes until a club admin approves it.

    Limits: name 40 chars, note 2000 chars.
    """
    return _propose_tag_kind(ctx, mcp_ctx, "tag_retire", "tag retire", name, note, idempotency_key)


@agent_tool
def propose_tag_delete(
    ctx, mcp_ctx: Context, name: str = "", note: str = "", idempotency_key: str = ""
) -> dict[str, Any]:
    """Propose deleting a tag that nothing uses. Only a club admin's connection can.

    Refused when any item (retired too), enchantment rule, shop department, shop
    buy list entry, adventure choice gate or other pending proposal uses the
    tag. Checked again when a club admin approves. Nothing changes until then.

    Limits: name 40 chars, note 2000 chars.
    """
    return _propose_tag_kind(ctx, mcp_ctx, "tag_delete", "tag delete", name, note, idempotency_key)


@agent_tool(read_only=True)
def list_proposed_items(ctx, mcp_ctx: Context, status: str = "pending") -> dict[str, Any]:
    """List item proposals for this club (legacy ProposedItem table).
    Status is pending, approved, rejected or all.

    Nothing here is usable until a game master approves it.
    Use list_proposed_changes for the new item_create, item_update,
    item_retire proposals.
    """
    from agent_access.mcp.limits import STATUSES

    if status != "all" and status not in STATUSES:
        raise ToolError("status must be pending, approved, rejected or all.")
    qs = ProposedItem.objects.for_club(ctx.club)
    if status != "all":
        qs = qs.filter(status=status)
    return {
        "status": status,
        "proposed_items": [_serialize(p, mcp_ctx) for p in qs.order_by("-created", "-pk")],
    }
