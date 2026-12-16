"""Agent tools: read item tags and enchantments (A52)."""

from typing import Any

from django.db.models import Count, Q
from django.db.models.functions import Lower

from accounts.permissions import can_see_gm_details
from agent_access.change_kinds.enchantment import serialize_enchantment
from items.models import Enchantment, ItemTag

from .paging import paginate
from .server import agent_tool


@agent_tool(read_only=True)
def list_item_tags(
    ctx, include_retired: bool = False, limit: int = 100, offset: int = 0
) -> dict[str, Any]:
    """List this club's item tags, ordered by name.

    Each row has `id`, `name`, `retired` and `item_count` (non-retired items
    that carry the tag; retired items are not counted). Retired tags are hidden
    unless `include_retired` is true. Proposals refer to tags by name,
    case-insensitive. Use propose_tag to create a tag, propose_tag_retire to
    retire one and propose_tag_delete to delete one that nothing uses.
    `limit` is clamped to 1..100.
    The result includes `tags`, `total`, `has_more`, `offset`, `limit` and
    `include_retired`.
    """
    qs = ItemTag.objects.for_club(ctx.club)
    if not include_retired:
        qs = qs.filter(retired=False)
    qs = qs.annotate(
        item_count=Count("items", filter=Q(items__retired=False), distinct=True)
    ).order_by(Lower("name"), "pk")
    rows, meta = paginate(qs, limit, offset)
    return {
        "tags": [
            {"id": t.pk, "name": t.name, "retired": t.retired, "item_count": t.item_count}
            for t in rows
        ],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
        "include_retired": include_retired,
    }


@agent_tool(read_only=True)
def list_enchantments(
    ctx, search: str = "", include_retired: bool = False, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """List this club's enchantments with every field, ordered by name pattern.

    `search` is a case-insensitive match on the name pattern. Retired
    enchantments are hidden unless `include_retired` is true. Each row has
    `id`, `retired`, `name_pattern`, `flat_cp`, `flat_formatted`, `rarity`,
    `description`, `gm_details`, the tag lists (`tags_added`,
    `tags_removed`, `require_all`, `require_any`, `require_none`, as tag
    names), `no_starting_equipment`, `cannot_be_removed`, `choice_label` and
    `choices`. `flat_cp` is copper: 5 gp is 500 cp. `gm_details` is omitted
    for callers who cannot see GM details. The `id` is the `enchantment_id`
    for `propose_enchantment_update`, `propose_enchantment_retire`,
    `propose_enchanted_item` and award lines. `limit` is clamped to 1..100.
    The result includes `enchantments`, `total`, `has_more`, `offset`,
    `limit`, `search` and `include_retired`.
    """
    qs = Enchantment.objects.for_club(ctx.club)
    search = (search or "").strip()
    if search:
        qs = qs.filter(name_pattern__icontains=search)
    if not include_retired:
        qs = qs.filter(retired=False)
    qs = qs.order_by(Lower("name_pattern"), "pk")
    rows, meta = paginate(qs, limit, offset)
    can_see_gm = can_see_gm_details(ctx.user, ctx.club)
    return {
        "enchantments": [serialize_enchantment(e, can_see_gm) for e in rows],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
        "search": search,
        "include_retired": include_retired,
    }
