"""Preview renderers for proposed changes.

Each preview is a callable ``fn(change) -> (template_name, context) | None``.
Previews are built from ``change.effective_payload`` so they reflect the admin's
edits, and they tolerate missing fields so they work before the kind's own story
(S1 items, S3 bundles, ...) has landed. Returning ``None`` hides the preview
section for that kind.
"""

from .change_kinds.downtime_action import _date_iso

# Quest preview constants
COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)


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
# Quests
# ---------------------------------------------------------------------------


def _quest_requirement_rows(club, requirements):
    """Build requirement rows with item names, tolerant of missing requirements.
    Handles item_ref (bundle) by showing "$temp (in this bundle)".
    """
    if not requirements:
        return []
    from items.models import Item

    item_ids = [r["item_id"] for r in requirements if r.get("item_id") is not None]
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}
    out = []
    for req in requirements:
        item_id = req.get("item_id")
        item_ref = req.get("item_ref")
        if item_ref:
            name = f"{item_ref} (in this bundle)"
        else:
            name = names.get(item_id, f"item {item_id}") if item_id else "—"
        out.append(
            {
                "item_id": item_id,
                "item_ref": item_ref,
                "item_name": name,
                "quantity": req.get("quantity", 1),
            }
        )
    return out


def _quest_reward_rows(club, rewards):
    """Build reward rows with item names and formatted coins, tolerant of missing rewards.
    Handles item_ref (bundle) by showing "$temp (in this bundle)".
    """
    if not rewards:
        return []
    from items.models import Item
    from ledger.coins import format_coins

    item_ids = [r["item_id"] for r in rewards if r.get("item_id") is not None]
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}
    out = []
    for rew in rewards:
        item_id = rew.get("item_id")
        item_ref = rew.get("item_ref")
        if item_ref:
            name = f"{item_ref} (in this bundle)"
        else:
            name = names.get(item_id, f"item {item_id}") if item_id else None
        coins = rew.get("coins", 0)
        out.append(
            {
                "item_id": item_id,
                "item_ref": item_ref,
                "item_name": name,
                "quantity": rew.get("quantity", 0),
                "coins": coins,
                "coins_formatted": format_coins(coins) if coins else "",
            }
        )
    return out


def preview_quest(change):
    """Preview card for create/update/retire quests.

    Falls back to change.before for update/retire fields not in the payload.
    For retire, fetches the live quest to show its actual requirements and rewards.
    """
    payload = change.effective_payload or {}
    before = change.before or {}

    # For update/retire, use before for fields not in payload.
    # Use `key in payload` checks so empty-string values (e.g. description: "")
    # are respected instead of falling back to the old value.
    name = payload.get("name") or before.get("name", "")
    description = (
        payload["description"] if "description" in payload else before.get("description", "")
    )
    start_date = payload["start_date"] if "start_date" in payload else before.get("start_date", "")
    end_date = payload["end_date"] if "end_date" in payload else before.get("end_date", "")
    max_completions = payload.get("max_completions", before.get("max_completions"))
    max_per_character = payload.get("max_per_character", before.get("max_per_character"))

    requirements = payload.get("requirements") or before.get("requirements", [])
    rewards = payload.get("rewards") or before.get("rewards", [])

    # For quest_retire, the payload only has name and end_date.
    # Fetch the live quest to show its actual requirements, rewards, and other fields.
    if change.kind == "quest_retire" and name:
        from .change_kinds.quest import find_quest

        live_quest = find_quest(change.club, name)
        if live_quest:
            # Use live quest data for fields not in payload
            if "description" not in payload:
                description = live_quest.description
            if "start_date" not in payload:
                start_date = _date_iso(live_quest.start_date)
            if "end_date" not in payload:
                end_date = _date_iso(live_quest.end_date)
            if "max_completions" not in payload:
                max_completions = live_quest.max_completions
            if "max_per_character" not in payload:
                max_per_character = live_quest.max_per_character
            # Use live requirements and rewards if not in payload
            if "requirements" not in payload:
                from .change_kinds.quest import requirements_snapshot

                requirements = requirements_snapshot(live_quest)
            if "rewards" not in payload:
                from .change_kinds.quest import rewards_snapshot

                rewards = rewards_snapshot(live_quest)

    req_rows = _quest_requirement_rows(change.club, requirements)
    rew_rows = _quest_reward_rows(change.club, rewards)

    ctx = {
        "change": change,
        "payload": payload,
        "name": name,
        "description": description,
        "start_date": start_date,
        "end_date": end_date,
        "max_completions": max_completions,
        "max_per_character": max_per_character,
        "requirements": req_rows,
        "rewards": rew_rows,
        "has_requirements": bool(req_rows),
        "has_rewards": bool(rew_rows),
        "coin_unit_sentence": COIN_UNIT_SENTENCE,
    }
    return ("agent_access/changes/preview/quest.html", ctx)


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
    "quest_create": preview_quest,
    "quest_update": preview_quest,
    "quest_retire": preview_quest,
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
