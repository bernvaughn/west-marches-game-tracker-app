"""Agent tools: look up the club's characters, item catalogue, and
downtime actions (stories A2, A27, A28)."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Value
from django.db.models.functions import Replace

from accounts.permissions import can_see_gm_details
from items import armor
from items.coin_range import format_coin_range
from items.containers import loot_preview
from items.models import (
    ContainerSlot,
    ContainerSlotOption,
    Item,
    ItemTag,
    normalize_tag_name,
)
from items.weights import format_item_weight
from ledger.coins import format_coins
from play_sessions.core import club_today
from player_characters.classes import class_summary_with_subclass, prefetch_classes
from player_characters.models import Character
from quests.models import Quest

from .limits import MAGIC_TYPES, RARITIES
from .paging import paginate
from .server import ToolError, agent_tool


def _format_weight_lb_string(hundredths):
    """Format weight in hundredths of a pound as a string with two decimals (e.g., '1.25')."""
    if hundredths is None:
        return None
    pounds = Decimal(hundredths) / Decimal(100)
    quantizer = Decimal("0.01")
    rounded = pounds.quantize(quantizer, rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}"


def _can_see_gm(ctx) -> bool:
    """Check if the caller can see GM-only details for this club."""
    return can_see_gm_details(ctx.user, ctx.club)


def character_status(character: Character) -> str:
    """Return the character's life status: 'archived', 'dead', or 'living'.

    Archived takes precedence over dead.
    """
    if character.is_archived:
        return "archived"
    if character.is_dead:
        return "dead"
    return "living"


@agent_tool(read_only=True)
def list_characters(ctx, search: str = "", include_archived: bool = False) -> dict[str, Any]:
    """List the characters of this club, ordered by name.

    Use it to match character names in session notes to character ids.
    `search` is an optional case-insensitive part of the name; an empty
    search returns every character. Only this club's characters are
    returned. Each row has `id`, `name`, `owner_display_name`, `status`
    ("archived", "dead", or "living"), and `died_on` (ISO date or null),
    `level` (total level, may be null) and `class_summary` (for example
    "Fighter 3 / Wizard 2"; "" with no class). A picked subclass shows in
    brackets after its class, for example "Barbarian (Path of the World Tree)".
    Use the returned `id` in `propose_awards`.

    By default archived characters are excluded. Pass `include_archived=true`
    to include them.
    """
    qs = prefetch_classes(
        Character.objects.for_club(ctx.club).present().select_related("owner__user")
    )
    if not include_archived:
        qs = qs.not_archived()
    search = (search or "").strip()
    if search:
        qs = qs.filter(name__icontains=search)
    return {
        "characters": [
            {
                "id": c.pk,
                "name": c.name,
                "owner_display_name": c.owner.user.display_name,
                "status": character_status(c),
                "died_on": c.died_on.isoformat() if c.died_on else None,
                "level": c.level,
                "class_summary": class_summary_with_subclass(c),
            }
            for c in qs.order_by("name", "pk")
        ]
    }


def _loot_rows(preview):
    """Convert loot_preview rows to JSON-serialisable dicts.

    Each row: {label, qty_min, qty_max, chance_pct, unknown,
    options:[{label,qty_min,qty_max,weight_pct,unit_name}], unit_name}.
    Masked rows have no item name or id. Never emit item.pk or item.name
    of masked rows.
    """
    rows = []
    for row in preview:
        if row.masked:
            rows.append(
                {
                    "label": "???",
                    "qty_min": None,
                    "qty_max": None,
                    "chance_pct": row.chance_pct,
                    "unknown": True,
                    "options": [],
                    "unit_name": "",
                }
            )
            continue

        if row.options:
            # "One of" row with weighted options
            options = [
                {
                    "label": opt.label,
                    "qty_min": opt.qty_min,
                    "qty_max": opt.qty_max,
                    "weight_pct": opt.weight_pct,
                    "unit_name": opt.unit_name,
                }
                for opt in row.options
            ]
            rows.append(
                {
                    "label": row.label,
                    "qty_min": None,
                    "qty_max": None,
                    "chance_pct": row.chance_pct,
                    "unknown": row.unknown,
                    "options": options,
                    "unit_name": row.unit_name,
                }
            )
        else:
            # Fixed or ranged single item
            rows.append(
                {
                    "label": row.label,
                    "qty_min": row.qty_min,
                    "qty_max": row.qty_max,
                    "chance_pct": row.chance_pct,
                    "unknown": row.unknown,
                    "options": [],
                    "unit_name": row.unit_name,
                }
            )
    return rows


@agent_tool(read_only=True)
def search_items(
    ctx,
    query: str = "",
    limit: int = 25,
    offset: int = 0,
    rarity: str = "",
    magic_type: str = "",
    min_value_cp: int | None = None,
    max_value_cp: int | None = None,
    no_weight: bool = False,
    compact: bool = False,
) -> dict[str, Any]:
    """Search this club's item catalogue. Retired items are never listed.

    Full rows carry ``is_srd`` (true for an item seeded from the SRD) and ``srd_edited``
    (true when a club changed a seeded field).
    Armor data: `armor_base_ac` (int or None), `armor_dex` ("full", "max2", "none"
    or ""), `ac_bonus` (int or None) and `armor`, the same in words ("" when none).

    `query` is a case-insensitive match on item name, description or
    tag names; an empty query returns all items. `limit` is clamped to 1..100
    (default 25). `offset` defaults to 0; a negative offset is treated as 0.
    Results are ordered by name then id, so paging is stable: repeat with
    `offset += limit` until `has_more` is false to page to the end. The
    result includes `items`, `total` (all rows matching the filters),
    `has_more`, `offset` and `limit`.

    Optional filters combine with `query`: `rarity` and `magic_type` must be
    allowed values (the error names them), `min_value_cp` and
    `max_value_cp` are coin amounts in copper (5 gp is 500 cp), and
    `no_weight=true` matches items with no weight set.

    Each row has `id`, `name`, `description`, `value_cp`, `value`
    (formatted coins), `is_container` (bool), `no_starting_equipment` (bool),
    for containers `loot` (preview rows from loot_preview with unknowns
    masked), and `coins_min_cp`, `coins_max_cp`, `coins_round_cp` (int or
    None; coin amounts in copper pieces, so 5 gp is 500 cp), plus
    `coin_range` (formatted range text, "" when none) and formatted
    `coins_min`, `coins_max`, `coins_round` (None when unset), plus
    `rarity` and `magic_type`, plus `tags` (sorted tag names, retired tags
    included; `[]` when none), `base_item_id`, `base_item_name`,
    `enchantment_id`, `enchantment` (name pattern) and `enchantment_choice`
    (None for plain items).
    Pass `compact=true` to return only `id`, `name`, `value_cp`, `value`,
    `rarity` and `weight` (no `gm_details`, `loot` or `description`).
    Use the returned `id` in `propose_awards`. If no catalogue item fits the
    loot, call `propose_item` instead of guessing.

    Price and weight fields: value_cp is the price of value_units units, not
    of one unit (value_units defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100,
    value_units=20, unit_name=arrow. Weight works the same way: weight_lb is
    the weight of weight_units units.
    Item reads return several weight fields, and none of them is the weight of a
    single unit. weight_hundredth_lb is the stored weight in hundredths of a
    pound for weight_units units (None means not listed). weight_units says how
    many units that weight covers (default 1). weight_lb (get_item only) is the
    same weight in pounds as a two-decimal string (for example "0.50"), or None
    when not listed. weight is a display string: for a stacked item
    "0.50 lb per 1,000 ball bearings" (the bundle rate for weight_units units),
    for a non-stacked item "1.3 lb", or "not listed" when no weight is set.
    weight_per_unit (search_items, stacked rows only) is the same display string
    as weight, so it is the bundle rate per weight_units units, not the weight of
    one single unit.
    Compact rows return only `weight`; full rows also return
    `weight_hundredth_lb`, `weight_units` and, for stacked items,
    `weight_per_unit`. `weight_lb` is not returned here (use `get_item`).
    """
    rarity = (rarity or "").strip()
    if rarity and rarity not in RARITIES:
        raise ToolError(f"rarity must be one of: {', '.join(RARITIES)}.")
    magic_type = (magic_type or "").strip()
    if magic_type and magic_type not in MAGIC_TYPES:
        raise ToolError(f"magic_type must be one of: {', '.join(MAGIC_TYPES)}.")
    for name, value in (("min_value_cp", min_value_cp), ("max_value_cp", max_value_cp)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            raise ToolError(f"{name} must be an integer or unset.")
        if value is not None and value < 0:
            raise ToolError(f"{name} must be 0 or more.")
    if min_value_cp is not None and max_value_cp is not None and min_value_cp > max_value_cp:
        raise ToolError("min_value_cp cannot be greater than max_value_cp.")

    qs = Item.objects.for_club(ctx.club).filter(retired=False)
    query = (query or "").strip()
    if query:
        tag_match = Exists(
            ItemTag.objects.annotate(_spaced=Replace("name", Value("_"), Value(" "))).filter(
                items=OuterRef("pk"), _spaced__icontains=normalize_tag_name(query) or query
            )
        )
        qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query) | tag_match)
    if rarity:
        qs = qs.filter(rarity=rarity)
    if magic_type:
        qs = qs.filter(magic_type=magic_type)
    if min_value_cp is not None:
        qs = qs.filter(value_cp__gte=min_value_cp)
    if max_value_cp is not None:
        qs = qs.filter(value_cp__lte=max_value_cp)
    if no_weight:
        qs = qs.filter(weight_hundredth_lb__isnull=True)

    if compact:
        qs = qs.order_by("name", "pk")
    else:
        # Prefetch container slots and options for container items to avoid N+1
        qs = (
            qs.select_related("base_item", "enchantment")
            .prefetch_related(
                "tags",
                Prefetch(
                    "slots",
                    queryset=ContainerSlot.objects.prefetch_related(
                        Prefetch(
                            "options", queryset=ContainerSlotOption.objects.select_related("item")
                        )
                    ).order_by("position", "id"),
                    to_attr="prefetched_slots",
                ),
            )
            .order_by("name", "pk")
        )

    rows, meta = paginate(qs, limit, offset)

    items_data = []
    for item in rows:
        item_data = {
            "id": item.pk,
            "name": item.name,
            "description": item.description,
            "gm_details": item.gm_details,
            "value_cp": item.value_cp,
            "value": format_coins(item.value_cp),
            "is_container": item.is_container,
            "is_stacked": item.is_stacked,
            "no_starting_equipment": item.no_starting_equipment,
            "unit_name": item.unit_name if item.is_stacked else "",
            "value_units": item.value_units if item.is_stacked else 1,
            "weight_hundredth_lb": item.weight_hundredth_lb,
            "weight_units": item.weight_units,
            "weight": format_item_weight(item),
            "coins_min_cp": item.coins_min_cp,
            "coins_max_cp": item.coins_max_cp,
            "coins_round_cp": item.coins_round_cp,
            "coin_range": format_coin_range(item),
            "coins_min": format_coins(item.coins_min_cp) or None,
            "coins_max": format_coins(item.coins_max_cp) or None,
            "coins_round": format_coins(item.coins_round_cp) or None,
            "leaves_behind_item_id": item.leaves_behind_id,
            "leaves_behind_name": item.leaves_behind.name if item.leaves_behind_id else None,
            "leaves_behind_qty": item.leaves_behind_qty,
        }
        # Additive fields: kept separate so in-progress output tasks merge cleanly.
        item_data["rarity"] = item.rarity
        item_data["magic_type"] = item.magic_type
        if not compact:
            item_data["is_srd"] = item.is_srd
            item_data["srd_edited"] = item.srd_edited
            item_data["armor_base_ac"] = item.armor_base_ac
            item_data["armor_dex"] = item.armor_dex
            item_data["ac_bonus"] = item.ac_bonus
            item_data["armor"] = armor.describe(item)
            item_data["tags"] = sorted((t.name for t in item.tags.all()), key=str.lower)
            item_data["base_item_id"] = item.base_item_id
            item_data["base_item_name"] = item.base_item.name if item.base_item_id else None
            item_data["enchantment_id"] = item.enchantment_id
            item_data["enchantment"] = (
                item.enchantment.name_pattern if item.enchantment_id else None
            )
            item_data["enchantment_choice"] = item.enchantment_choice or None
        if compact:
            items_data.append(
                {
                    "id": item_data["id"],
                    "name": item_data["name"],
                    "value_cp": item_data["value_cp"],
                    "value": item_data["value"],
                    "rarity": item_data["rarity"],
                    "weight": item_data["weight"],
                }
            )
            continue
        if item.is_stacked:
            item_data["weight_per_unit"] = format_item_weight(item)
            # bundle_units would need to be provided by the caller
        if item.is_container:
            # Build preview; unknowns always masked in search_items (matching main behavior)
            preview = loot_preview(item, viewer_can_see_unknown=False)
            item_data["loot"] = _loot_rows(preview)
        items_data.append(item_data)

    return {
        "items": items_data,
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
        "query": query,
        "rarity": rarity or None,
        "magic_type": magic_type or None,
        "min_value_cp": min_value_cp,
        "max_value_cp": max_value_cp,
        "no_weight": no_weight,
    }


@agent_tool(read_only=True, feature="quests")
def list_quests(
    ctx, search: str = "", status: str = "live", limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """List quests in this club.

    `search` is a case-insensitive match on name or description; an empty
    search returns every quest. `status` filters by "live", "upcoming",
    "ended", or "all" (default: "live"). `limit` is clamped to 1..100
    (default 25). `offset` defaults to 0; a negative offset is treated as 0.
    Results are ordered by name then id, so paging is stable: repeat with
    `offset += limit` until `has_more` is false to page to the end. The
    result includes `quests`, `total` (all rows matching the filters),
    `has_more`, `offset` and `limit`. Only this club's quests are returned.
    Each row has `id`, `name`, `description`, `start_date`, `end_date`,
    `status` ("live", "upcoming", "ended", or "held"), `max_completions`,
    `max_per_character`, and `completions_count`. A quest that waits for a
    club goal has status "held"; only GMs and club admins see held quests.
    """
    today = club_today(ctx.club)
    qs = Quest.objects.for_club(ctx.club).annotate(completions_count=Count("completions"))
    search = (search or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search))
    status = (status or "live").strip().lower()
    if status == "live":
        qs = qs.live_on(today)
    elif status == "upcoming":
        qs = qs.filter(start_date__isnull=False, start_date__gt=today, held_by_goal=False)
    elif status == "ended":
        qs = qs.filter(end_date__isnull=False, end_date__lt=today, held_by_goal=False)
    elif status == "all":
        if not _can_see_gm(ctx):
            qs = qs.filter(held_by_goal=False)
    else:
        raise ToolError(f"Unknown status '{status}'. Use 'live', 'upcoming', 'ended', or 'all'.")
    rows, meta = paginate(qs.order_by("name", "pk"), limit, offset)
    return {
        "quests": [
            {
                "id": q.pk,
                "name": q.name,
                "description": q.description,
                "start_date": q.start_date.isoformat() if q.start_date else None,
                "end_date": q.end_date.isoformat() if q.end_date else None,
                "status": q.status_on(today),
                "max_completions": q.max_completions,
                "max_per_character": q.max_per_character,
                "completions_count": q.completions_count,
            }
            for q in rows
        ],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
    }


@agent_tool(read_only=True, feature="quests")
def get_quest(ctx, quest_id: int) -> dict[str, Any]:
    """Get a single quest by ID with its requirements and rewards.

    `quest_id` must belong to this club. Returns the quest details plus
    `requirements` (list of {item_id, item_name, quantity}), `rewards`
    (list of {item_id, item_name, quantity, coins}), `completions_count`,
    and `character_completions` ({character_id: count}).
    """
    try:
        quest = Quest.objects.for_club(ctx.club).get(pk=quest_id)
    except Quest.DoesNotExist:
        raise ToolError(f"No quest with id {quest_id} in this club.") from None
    if quest.held_by_goal and not _can_see_gm(ctx):
        raise ToolError(f"No quest with id {quest_id} in this club.")
    today = club_today(ctx.club)
    character_completions = {
        str(row["character_id"]): row["count"]
        for row in quest.completions.values("character_id")
        .annotate(count=Count("id"))
        .order_by("character_id")
    }
    return {
        "id": quest.pk,
        "name": quest.name,
        "description": quest.description,
        "start_date": quest.start_date.isoformat() if quest.start_date else None,
        "end_date": quest.end_date.isoformat() if quest.end_date else None,
        "status": quest.status_on(today),
        "max_completions": quest.max_completions,
        "max_per_character": quest.max_per_character,
        "requirements": [
            {
                "item_id": r.item_id,
                "item_name": r.item.name,
                "quantity": r.quantity,
            }
            for r in quest.requirements.select_related("item").order_by("id")
        ],
        "rewards": [
            {
                "item_id": r.item_id,
                "item_name": r.item.name if r.item else None,
                "quantity": r.quantity,
                "coins": r.coins,
                "coins_formatted": format_coins(r.coins),
            }
            for r in quest.rewards.select_related("item").order_by("id")
        ],
        "completions_count": quest.completions.count(),
        "character_completions": character_completions,
    }


def action_detail(ctx, action_id: int) -> dict[str, Any]:
    """Return full downtime action detail including reward entries and chances.

    Used by `get_downtime_action`. All callers see the plain reward table. An
    adventure tree is returned under `adventure`; secret entries (shown: false)
    appear only for club admins.
    """
    from accounts.permissions import is_club_admin
    from agent_access.change_kinds.downtime_action import project_adventure, tree_snapshot
    from downtime.models import DowntimeAction
    from downtime.services import chances

    action = DowntimeAction.objects.for_club(ctx.club).filter(pk=action_id).first()
    if not action or (action.held_by_goal and not _can_see_gm(ctx)):
        raise ToolError(f"No downtime action with id {action_id} in this club.")
    today = club_today(ctx.club)

    entries_qs = action.plain_entries().prefetch_related("items__item").order_by("order", "id")
    entries = list(entries_qs)
    entry_chances = chances(entries)

    adventure = tree_snapshot(action)
    if adventure is not None and not is_club_admin(ctx.user, ctx.club):
        adventure = project_adventure(adventure)
    has_adventure_rewards = bool(
        adventure
        and any(
            (choice.get("goes_to") or {}).get("outcome", {}).get("entries")
            for prompt in adventure["prompts"]
            for choice in prompt["choices"]
        )
    )

    detail = {
        "action_id": action.pk,
        "name": action.name,
        "description": action.description,
        "cost": action.cost,
        "start_date": action.start_date.isoformat() if action.start_date else None,
        "end_date": action.end_date.isoformat() if action.end_date else None,
        "status": action.status_on(today),
        "entries": [
            {
                "entry_id": entry.pk,
                "label": entry.label,
                "flavour": entry.flavour,
                "weight": entry.weight,
                "chance_pct": round(pct, 2),
                "coins": entry.coins,
                "coins_formatted": format_coins(entry.coins),
                "items": [
                    {
                        "item_id": ei.item_id,
                        "item_name": ei.item.name,
                        "quantity": ei.quantity,
                    }
                    for ei in entry.items.all()
                ],
            }
            for entry, pct in entry_chances
        ],
        "has_rewards": bool(entries) or has_adventure_rewards,
    }
    if adventure is not None:
        detail["adventure"] = adventure
    return detail


@agent_tool(read_only=True)
def get_item(ctx, item_id: int) -> dict[str, Any]:
    """Get a single item by id with all catalogue fields, club scoped.

    ``is_srd`` is true for an item seeded from the SRD. ``srd_edited`` is true when a club
    changed a seeded field of it.
    Armor data: `armor_base_ac` (int or None), `armor_dex` ("full", "max2", "none"
    or ""), `ac_bonus` (int or None) and `armor`, the same in words ("" when none).

    Retired items are readable (return `retired: true`). Other club or unknown
    id raises a clear error. Container items include `slots` with the raw loot
    table: `[{chance_pct, unknown, options:[{item_id, item_name, qty_min, qty_max, weight}]}]`.
    Callers who cannot see GM details get `gm_details` omitted and unknown slots
    masked (`{chance_pct, unknown: true, options: []}`).
    Every item also returns `coins_min_cp`, `coins_max_cp`, `coins_round_cp`
    (int or None; coin amounts in copper pieces, so 5 gp is 500 cp),
    `coin_range` (formatted range text, "" when none) and formatted
    `coins_min`, `coins_max`, `coins_round` (None when unset). The range is
    never GM-masked.
    Also returns `tags` (sorted names, retired tags included; `[]` when none),
    `base_item_id`, `base_item_name`, `enchantment_id`, `enchantment` (name
    pattern) and `enchantment_choice`; the last five are None for plain items.

    Price and weight fields: value_cp is the price of value_units units, not
    of one unit (value_units defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100,
    value_units=20, unit_name=arrow. Weight works the same way: weight_lb is
    the weight of weight_units units.
    Item reads return several weight fields, and none of them is the weight of a
    single unit. weight_hundredth_lb is the stored weight in hundredths of a
    pound for weight_units units (None means not listed). weight_units says how
    many units that weight covers (default 1). weight_lb (get_item only) is the
    same weight in pounds as a two-decimal string (for example "0.50"), or None
    when not listed. weight is a display string: for a stacked item
    "0.50 lb per 1,000 ball bearings" (the bundle rate for weight_units units),
    for a non-stacked item "1.3 lb", or "not listed" when no weight is set.
    weight_per_unit (search_items, stacked rows only) is the same display string
    as weight, so it is the bundle rate per weight_units units, not the weight of
    one single unit.
    """
    item = Item.objects.for_club(ctx.club).filter(pk=item_id).first()
    if not item:
        raise ToolError(f"No item with id {item_id} in this club.")

    can_see_gm = _can_see_gm(ctx)

    data = {
        "id": item.pk,
        "name": item.name,
        "symbol": item.symbol,
        "description": item.description,
        "details": item.details,
        "rarity": item.rarity,
        "magic_type": item.magic_type,
        "value_cp": item.value_cp,
        "value": format_coins(item.value_cp),
        "weight_hundredth_lb": item.weight_hundredth_lb,
        "weight_units": item.weight_units,
        "weight_lb": _format_weight_lb_string(item.weight_hundredth_lb),
        "weight": format_item_weight(item),
        "is_container": item.is_container,
        "is_stacked": item.is_stacked,
        "no_starting_equipment": item.no_starting_equipment,
        "is_srd": item.is_srd,
        "srd_edited": item.srd_edited,
        "armor_base_ac": item.armor_base_ac,
        "armor_dex": item.armor_dex,
        "ac_bonus": item.ac_bonus,
        "armor": armor.describe(item),
        "unit_name": item.unit_name if item.is_stacked else "",
        "value_units": item.value_units if item.is_stacked else 1,
        "coins_min_cp": item.coins_min_cp,
        "coins_max_cp": item.coins_max_cp,
        "coins_round_cp": item.coins_round_cp,
        "coin_range": format_coin_range(item),
        "coins_min": format_coins(item.coins_min_cp) or None,
        "coins_max": format_coins(item.coins_max_cp) or None,
        "coins_round": format_coins(item.coins_round_cp) or None,
        "leaves_behind_item_id": item.leaves_behind_id,
        "leaves_behind_name": item.leaves_behind.name if item.leaves_behind_id else None,
        "leaves_behind_qty": item.leaves_behind_qty,
        "retired": item.retired,
        "base_item_id": item.base_item_id,
        "base_item_name": item.base_item.name if item.base_item_id else None,
        "enchantment_id": item.enchantment_id,
        "enchantment": item.enchantment.name_pattern if item.enchantment_id else None,
        "enchantment_choice": item.enchantment_choice or None,
        "tags": sorted(item.tags.values_list("name", flat=True), key=str.lower),
    }
    if can_see_gm:
        data["gm_details"] = item.gm_details

    if item.is_container:
        # Read slots via ContainerSlot queryset (not item.slots, which the slot
        # guard reserves for loot_preview only)
        slots = list(
            ContainerSlot.objects.filter(container=item)
            .prefetch_related(
                Prefetch("options", queryset=ContainerSlotOption.objects.select_related("item"))
            )
            .order_by("position", "id")
        )
        data["slots"] = []
        for slot in slots:
            if slot.unknown and not can_see_gm:
                data["slots"].append(
                    {
                        "chance_pct": slot.chance_pct,
                        "unknown": True,
                        "options": [],
                    }
                )
            else:
                options = [
                    {
                        "item_id": opt.item_id,
                        "item_name": opt.item.name,
                        "qty_min": opt.qty_min,
                        "qty_max": opt.qty_max,
                        "weight": opt.weight,
                    }
                    for opt in slot.options.all()
                ]
                data["slots"].append(
                    {
                        "chance_pct": slot.chance_pct,
                        "unknown": slot.unknown,
                        "options": options,
                    }
                )

    return data


@agent_tool(read_only=True)
def get_item_usage(ctx, item_id: int) -> dict[str, Any]:
    """Get a full report of where an item is used in this club.

    Returns a structured report with lists (capped at 25 rows each) and totals,
    plus aggregate counts. Retired items are allowed. Callers who cannot see
    GM details get unknown container slots omitted from lists and totals.
    Sections:
    - container_slots: loot table entries (container name, slot, chance, unknown, options)
    - shop_stock: shop stock lines (shop name, quantity, bundle_units)
    - quest_requirements: quest item requirements (quest name, quantity)
    - quest_rewards: quest item rewards (quest name, quantity, coins)
    - downtime_rewards: downtime entry rewards (action name, entry label, quantity)
    - starting_equipment: starting equipment lines (template, class/background, quantity)
    - counts: aggregate counts only (characters_holding, units_held, stalls,
      starting_requests, magic_slots, pending_batch_lines)
    - total_references: sum of all list totals + counts
    """
    from accounts.permissions import can_see_gm_details
    from items.where_used import item_usage

    item = Item.objects.for_club(ctx.club).filter(pk=item_id).first()
    if not item:
        raise ToolError(f"No item with id {item_id} in this club.")

    can_see_gm = can_see_gm_details(ctx.user, ctx.club)
    return item_usage(ctx.club, item, can_see_gm=can_see_gm)
