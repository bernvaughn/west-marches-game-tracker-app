"""Preview renderers for proposed changes.

Each preview is a callable ``fn(change) -> (template_name, context) | None``.
Previews are built from ``change.effective_payload`` so they reflect the admin's
edits, and they tolerate missing fields so they work before the kind's own story
(S1 items, S3 bundles, ...) has landed. Returning ``None`` hides the preview
section for that kind.
"""


def _chance(weight, total):
    """Whole-number chance percent for a weight share of a total."""
    try:
        total = int(total or 0)
        weight = int(weight or 0)
    except (TypeError, ValueError):
        return 0
    if total <= 0:
        return 0
    return round(weight * 100 / total)


# ---------------------------------------------------------------------------
# Downtime actions
# ---------------------------------------------------------------------------


def _downtime_reward_entries(payload):
    """Build reward entries with chance percents, tolerant of missing entries."""
    entries = payload.get("entries")
    if not entries:
        return []
    total = sum(int(e.get("weight", 1) or 1) for e in entries)
    out = []
    for entry in entries:
        weight = int(entry.get("weight", 1) or 1)
        reward = entry.get("reward") or {}
        out.append(
            {
                "label": entry.get("label", ""),
                "weight": weight,
                "chance": _chance(weight, total),
                "reward": reward,
            }
        )
    return out


def preview_downtime_action(change):
    """Preview card for create/update/retire downtime actions."""
    payload = change.effective_payload or {}
    entries = _downtime_reward_entries(payload)
    ctx = {
        "change": change,
        "payload": payload,
        "name": payload.get("name", ""),
        "description": payload.get("description", ""),
        "cost": payload.get("cost", 1),
        "start_date": payload.get("start_date", ""),
        "end_date": payload.get("end_date", ""),
        "entries": entries,
        "has_rewards": bool(entries),
    }
    return ("agent_access/changes/preview/downtime_action.html", ctx)


# ---------------------------------------------------------------------------
# Shops
# ---------------------------------------------------------------------------


def preview_shop_create(change):
    """Shop card for shop_create."""
    payload = change.effective_payload or {}
    return (
        "agent_access/changes/preview/shop_create.html",
        {
            "change": change,
            "payload": payload,
            "name": payload.get("name", ""),
            "description": payload.get("description", ""),
            "keeper_name": payload.get("keeper_name", ""),
            "keeper_description": payload.get("keeper_description", ""),
            "color": payload.get("color", ""),
            "silhouette": payload.get("silhouette", ""),
            "building": payload.get("building", ""),
            "street_position": payload.get("street_position", 0),
            "symbol": payload.get("symbol", ""),
            "sell_percent": payload.get("sell_percent", 100),
            "buy_percent": payload.get("buy_percent", 50),
        },
    )


def preview_shop_stock_update(change):
    """Stock table for shop_stock_update."""
    payload = change.effective_payload or {}
    lines = payload.get("lines") or []
    for line in lines:
        # Support item_ref (bundle), item_id (plain), stock_id (change/remove)
        line["display_key"] = (
            line.get("item_ref") or line.get("item_id") or line.get("stock_id", "—")
        )
    return (
        "agent_access/changes/preview/stock_update.html",
        {
            "change": change,
            "payload": payload,
            "shop_id": payload.get("shop_id"),
            "shop_ref": payload.get("shop_ref"),
            "lines": lines,
        },
    )


# ---------------------------------------------------------------------------
# Items (tolerant; item kinds land in S1)
# ---------------------------------------------------------------------------


def preview_item(change):
    """Item details for item_create / item_update / item_retire.

    Builds an unsaved ``Item`` so the existing item details body can be reused.
    GM-only details are shown and labelled: change review is admin-only.
    """
    from items.models import Item

    payload = change.effective_payload or {}
    item = Item(
        name=payload.get("name", ""),
        symbol=payload.get("symbol", ""),
        description=payload.get("description", ""),
        traits=payload.get("traits", ""),
        details=payload.get("details", ""),
        gm_details=payload.get("gm_details", ""),
        value_cp=payload.get("value_cp", 0) or 0,
        rarity=payload.get("rarity", ""),
        magic_type=payload.get("magic_type", ""),
        is_stacked=bool(payload.get("is_stacked")),
        unit_name=payload.get("unit_name", ""),
        value_units=payload.get("value_units", 1) or 1,
        weight_hundredth_lb=payload.get("weight_hundredth_lb"),
    )
    return (
        "agent_access/changes/preview/item.html",
        {"change": change, "payload": payload, "item": item},
    )


# ---------------------------------------------------------------------------
# Plain text (retire, feature_request, unknown)
# ---------------------------------------------------------------------------


def preview_plain_text(change):
    """Plain-text payload for retire / feature_request / anything else."""
    payload = change.effective_payload or {}
    text = payload.get("text") or payload.get("request") or payload.get("name") or ""
    if not text:
        return None
    return ("agent_access/changes/preview/plain_text.html", {"change": change, "text": text})


PREVIEWS = {
    "downtime_action_create": preview_downtime_action,
    "downtime_action_update": preview_downtime_action,
    "downtime_action_retire": preview_downtime_action,
    "shop_create": preview_shop_create,
    "shop_stock_update": preview_shop_stock_update,
    "item_create": preview_item,
    "item_update": preview_item,
    "item_retire": preview_item,
    "feature_request": preview_plain_text,
    "retire": preview_plain_text,
}


def preview_for(change):
    """Return ``(template_name, context)`` for a change, or ``None``."""
    fn = PREVIEWS.get(change.kind)
    if fn is None:
        return None
    try:
        return fn(change)
    except Exception:
        # Never let a preview failure break the review page.
        return None
