"""Preview renderers for proposed changes.

Each preview is a callable ``fn(change) -> (template_name, context) | None``.
Previews are built from ``change.effective_payload`` so they reflect the admin's
edits, and they tolerate missing fields so they work before the kind's own story
(S1 items, S3 bundles, ...) has landed. Returning ``None`` hides the preview
section for that kind.
"""

import copy
import datetime

from django.utils.formats import date_format

from character_options.editions import edition_label
from items.coin_range import format_coin_range

from .change_kinds import (
    starting_background_entry,
    starting_background_entry_remove,
    starting_class_entry,
    starting_class_entry_remove,
    starting_level_grant,
    starting_level_remove,
    starting_magic_entitlement,
    starting_magic_remove,
)
from .change_kinds.downtime_action import BUILDING_LABELS, _date_iso
from .change_kinds.downtime_action import DEFAULT_BUILDING as DEFAULT_ACTION_BUILDING
from .change_kinds.item import item_names
from .change_kinds.quest import DEFAULT_BUILDING as DEFAULT_QUEST_BUILDING
from .change_kinds.rotation import find_rotation, rotation_fields, shop_labels
from .change_kinds.shop_buy_list import buy_mode_label

# Coin range keys read straight from the raw proposal payload (plain keys, no
# model or change-kind change here).
COIN_KEYS = ("coins_min_cp", "coins_max_cp", "coins_round_cp")

# Quest preview constants
COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)


def display_date(value):
    """House text for an ISO date string or a date. Unparseable values stay as they are."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime.datetime):
        value = value.date()
    if isinstance(value, str):
        try:
            value = datetime.date.fromisoformat(value.strip())
        except ValueError:
            return value
    if isinstance(value, datetime.date):
        return date_format(value, "DATE_FORMAT")
    return value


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
                "flavour": entry.get("flavour", ""),
            }
        )
    return out


def _gate_text(gate, item_names):
    """One-line requirement text for a choice gate, or ''."""
    if not gate:
        return ""
    if gate.get("item_id") is not None:
        return f"Needs item: {item_names.get(gate['item_id'], '#' + str(gate['item_id']))}"
    if gate.get("item_ref"):
        return f"Needs item: pending new item ({gate['item_ref']})"
    if gate.get("tag"):
        return f"Needs an item tagged {gate['tag']}"
    if gate.get("ability"):
        return f"Needs {gate['ability']} {gate.get('min')} or more"
    return ""


def _outcome_rows(entries, item_names):
    """Rows for one outcome table. Percent is of the whole table, secrets included."""
    from ledger.coins import format_coins

    total = sum(int(e.get("weight", 1) or 1) for e in entries)
    rows = []
    for entry in entries:
        weight = int(entry.get("weight", 1) or 1)
        items = []
        for item in entry.get("items") or []:
            if item.get("item_id") is not None:
                name = item_names.get(item["item_id"], f"#{item['item_id']}")
            else:
                name = f"pending new item ({item.get('item_ref', '?')})"
            items.append(f"{item.get('quantity', 1)} x {name}")
        coins = int(entry.get("coins") or 0)
        rows.append(
            {
                "label": entry.get("label", ""),
                "flavour": entry.get("flavour", ""),
                "weight": weight,
                "chance": _chance(weight, total),
                "coins": coins,
                "coins_text": format_coins(coins) if coins else "",
                "items": items,
                "secret": entry.get("shown", True) is False,
            }
        )
    return rows


def _adventure_view(tree):
    """Prompts, choices, gates and outcome tables of a tree payload, for the admin preview."""
    if not tree or not tree.get("prompts"):
        return []
    from items.models import Item

    ids = set()
    for prompt in tree["prompts"]:
        for choice in prompt.get("choices", []):
            ids.add((choice.get("gate") or {}).get("item_id"))
            outcome = (choice.get("goes_to") or {}).get("outcome") or {}
            for entry in outcome.get("entries", []):
                ids.update(i.get("item_id") for i in entry.get("items") or [])
    ids.discard(None)
    item_names = dict(Item.objects.filter(pk__in=ids).values_list("pk", "name")) if ids else {}

    view = []
    for index, prompt in enumerate(tree["prompts"]):
        choices = []
        for choice in prompt.get("choices", []):
            goes_to = choice.get("goes_to") or {}
            outcome = goes_to.get("outcome")
            choices.append(
                {
                    "label": choice.get("label", ""),
                    "hint": choice.get("hint", ""),
                    "gate": _gate_text(choice.get("gate"), item_names),
                    "target_prompt": goes_to.get("prompt"),
                    "rows": _outcome_rows(outcome.get("entries", []), item_names)
                    if outcome is not None
                    else None,
                }
            )
        view.append(
            {"key": prompt.get("key", ""), "text": prompt.get("text", ""), "root": index == 0}
            | {"choices": choices}
        )
    return view


def preview_downtime_action(change):
    """Preview card for create/update/retire downtime actions."""
    payload = change.effective_payload or {}
    building = payload.get("building", (change.before or {}).get("building"))
    if change.kind == "downtime_action_create":
        building = building or DEFAULT_ACTION_BUILDING
    entries = _downtime_reward_entries(payload)
    if "adventure" in payload:
        tree, adventure_note = payload["adventure"], ""
    else:
        tree = (change.before or {}).get("adventure")
        adventure_note = "Unchanged by this proposal." if tree else ""
    ctx = {
        "adventure": _adventure_view(tree),
        "adventure_note": adventure_note,
        "change": change,
        "payload": payload,
        "name": payload.get("name", ""),
        "description": payload.get("description", ""),
        "cost": payload.get("cost", 1),
        "building_label": BUILDING_LABELS.get(building),
        "start_date": display_date(payload.get("start_date", "")),
        "end_date": display_date(payload.get("end_date", "")),
        "entries": entries,
        "has_rewards": bool(entries),
    }
    return ("agent_access/changes/preview/downtime_action.html", ctx)


# ---------------------------------------------------------------------------
# Shops
# ---------------------------------------------------------------------------


def _buy_list_rows(club, entries, with_action=False):
    """Rows for a buy list: target, kind and rate text."""
    from .change_kinds.shop_buy_list import buy_rate_text

    entries = [e for e in (entries or []) if isinstance(e, dict)]
    names = item_names(club, [e["item_id"] for e in entries if isinstance(e.get("item_id"), int)])
    rows = []
    for entry in entries:
        if entry.get("tag") is not None:
            target, kind = entry["tag"], "tag"
        elif entry.get("item_ref"):
            target, kind = entry["item_ref"], "item"
        else:
            item_id = entry.get("item_id")
            target, kind = names.get(item_id, f"#{item_id}"), "item"
        if entry.get("action") == "remove":
            rate = "—"
        else:
            rate = buy_rate_text(entry.get("buy_percent"))
        row = {"target": target, "kind": kind, "rate": rate}
        if with_action:
            row["action"] = entry.get("action", "")
        rows.append(row)
    return rows


def preview_shop_create(change):
    """Shop card for shop_create."""
    payload = change.effective_payload or {}
    start_date = payload.get("start_date", "")
    end_date = payload.get("end_date", "")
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
            "departments": payload.get("departments"),
            "buy_mode_label": buy_mode_label(payload.get("buy_mode") or "everything"),
            "buy_list": _buy_list_rows(change.club, payload.get("buy_list")),
            "rotation_name": payload.get("name", ""),
            "open_date": display_date(start_date),
            "close_date": display_date(end_date),
        },
    )


def preview_shop_stock_update(change):
    """Stock table for shop_stock_update."""
    payload = change.effective_payload or {}
    lines = payload.get("lines") or []
    for line in lines:
        if "base_item_id" in line or "base_item_ref" in line:
            # A base plus enchantment line: show the item it makes.
            line["display_key"] = _generated_display(line, change)
            continue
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
            "enchantment_rows": _enchantment_line_rows(change, payload),
            "buy_mode_label": buy_mode_label(payload["buy_mode"])
            if payload.get("buy_mode")
            else "",
            "buy_list": _buy_list_rows(change.club, payload.get("buy_list"), with_action=True),
        },
    )


# ---------------------------------------------------------------------------
# Items (tolerant; item kinds land in S1)
# ---------------------------------------------------------------------------


def _item_from_fields(fields):
    """Build an unsaved Item from a ``before["fields"]`` snapshot dict.

    ``weight_lb`` (a 2-decimal string) is converted to ``weight_hundredth_lb``
    via ``validate_weight_lb``. ``weight_hundredth_lb`` takes precedence if present.
    """
    from agent_access.change_kinds.item import validate_weight_lb
    from items.models import Item

    weight_hundredths = fields.get("weight_hundredth_lb")
    if weight_hundredths is None and "weight_lb" in fields:
        weight_hundredths = validate_weight_lb(fields["weight_lb"])

    return Item(
        name=fields.get("name", ""),
        symbol=fields.get("symbol", ""),
        description=fields.get("description", ""),
        details=fields.get("details", ""),
        gm_details=fields.get("gm_details", ""),
        value_cp=fields.get("value_cp", 0) or 0,
        rarity=fields.get("rarity", ""),
        magic_type=fields.get("magic_type", ""),
        is_container=bool(fields.get("is_container", False)),
        is_stacked=bool(fields.get("is_stacked", False)),
        no_starting_equipment=bool(fields.get("no_starting_equipment", False)),
        unit_name=fields.get("unit_name", ""),
        value_units=fields.get("value_units", 1) or 1,
        weight_units=fields.get("weight_units", 1) or 1,
        weight_hundredth_lb=weight_hundredths,
        armor_base_ac=fields.get("armor_base_ac"),
        armor_dex=fields.get("armor_dex") or "",
        ac_bonus=fields.get("ac_bonus"),
        coins_min_cp=fields.get("coins_min_cp"),
        coins_max_cp=fields.get("coins_max_cp"),
        coins_round_cp=fields.get("coins_round_cp"),
        leaves_behind_id=fields.get("leaves_behind_item_id"),
        leaves_behind_qty=fields.get("leaves_behind_qty", 1) or 1,
    )


def _apply_coin_keys(item, payload):
    """Set coin range attrs on *item* from coin keys present in *payload*.

    Blank or None values clear the range (None). Items from a ``before["fields"]``
    snapshot may lack the coin keys, so only keys present in the payload are
    applied.
    """
    for key in COIN_KEYS:
        if key in payload:
            value = payload[key]
            setattr(item, key, None if value in (None, "") else value)


def _item_changed_fields(base_item, effective_item, payload):
    """Return the set of field labels whose value differs between base and effective.

    Only fields present in ``payload`` (plus ``new_name``) are considered.
    """
    from agent_access.field_help import field_label

    changed = set()

    # Simple field-by-field comparison
    field_attrs = {
        "symbol": "symbol",
        "description": "description",
        "details": "details",
        "gm_details": "gm_details",
        "rarity": "rarity",
        "magic_type": "magic_type",
        "value_cp": "value_cp",
        "weight_hundredth_lb": "weight_hundredth_lb",
        "is_container": "is_container",
        "is_stacked": "is_stacked",
        "no_starting_equipment": "no_starting_equipment",
        "unit_name": "unit_name",
        "value_units": "value_units",
        "weight_units": "weight_units",
        "coins_min_cp": "coins_min_cp",
        "coins_max_cp": "coins_max_cp",
        "coins_round_cp": "coins_round_cp",
        "leaves_behind_item_id": "leaves_behind_id",
        "leaves_behind_qty": "leaves_behind_qty",
        "armor_base_ac": "armor_base_ac",
        "armor_dex": "armor_dex",
        "ac_bonus": "ac_bonus",
    }
    for key, attr in field_attrs.items():
        if key in payload:
            base_val = getattr(base_item, attr, None)
            eff_val = getattr(effective_item, attr, None)
            if base_val != eff_val:
                # weight_hundredth_lb in payload maps to weight_lb label
                label_key = "weight_lb" if key == "weight_hundredth_lb" else key
                changed.add(field_label(label_key))

    # new_name -> Name
    if "new_name" in payload:
        if effective_item.name != base_item.name:
            changed.add(field_label("new_name"))

    # slots -> Loot table
    if "slots" in payload:
        changed.add("Loot table")

    return changed


def _rows_from_slots_data(club, slots_data):
    """Build PreviewRow list from slots data (same format as payload slots)."""
    from items.containers import PreviewOption, PreviewRow
    from items.models import Item

    item_ids = [opt["item_id"] for slot in slots_data for opt in slot.get("options", [])]
    names = item_names(club, item_ids)
    rows = []
    for slot in slots_data:
        options = slot.get("options", [])
        total_weight = sum(o["weight"] for o in options)
        if len(options) == 1:
            opt = options[0]
            opt_item = Item.objects.for_club(club).filter(pk=opt["item_id"]).first()
            unit_name = opt_item.unit_name if opt_item and opt_item.is_stacked else ""
            rows.append(
                PreviewRow(
                    item=opt_item,
                    label=opt_item.name if opt_item else f"item {opt['item_id']}",
                    qty_min=opt["qty_min"],
                    qty_max=opt["qty_max"],
                    chance_pct=slot["chance_pct"],
                    options=(),
                    unknown=slot.get("unknown", False),
                    masked=False,
                    unit_name=unit_name,
                )
            )
        else:
            preview_options = tuple(
                PreviewOption(
                    item=Item.objects.for_club(club).filter(pk=o["item_id"]).first(),
                    label=names.get(o["item_id"], f"item {o['item_id']}"),
                    qty_min=o["qty_min"],
                    qty_max=o["qty_max"],
                    weight_pct=int(round(o["weight"] * 100 / total_weight)),
                    unit_name="",
                )
                for o in options
            )
            rows.append(
                PreviewRow(
                    item=None,
                    label="One of",
                    qty_min=None,
                    qty_max=None,
                    chance_pct=slot["chance_pct"],
                    options=preview_options,
                    unknown=slot.get("unknown", False),
                    masked=False,
                )
            )
    return rows


def _build_loot_rows(club, base_item, payload, before_slots=None):
    """Build loot preview rows for the preview card.

    If ``slots`` is in payload, build rows from payload slot data (item names
    looked up once). Otherwise use ``before_slots`` (from the snapshot) or the
    live item's slots via loot_preview.
    Returns None when the item is not a container with no slots to show.
    """
    from items.containers import loot_preview

    payload_slots = payload.get("slots")
    if payload_slots is not None:
        return _rows_from_slots_data(club, payload_slots)

    slots_data = before_slots
    if slots_data is None and base_item and base_item.is_container:
        return loot_preview(base_item, True)

    if slots_data:
        return _rows_from_slots_data(club, slots_data)

    return None


def _retire_replacement_preview(change, club, old, rw):
    """Preview dict for a pending retire with ``replace_with``, or None."""
    from agent_access.change_kinds.item_update import apply_payload_to_item
    from items.models import Enchantment, Item
    from items.replacement import ReplacementSpec, replacement_preview
    from items.values import format_item_value

    if old is None or not old.pk:
        return None
    ref = next((rw[k] for k in ("item_ref", "base_item_ref") if k in rw), None)
    if ref is not None or "enchantment_ref" in rw:
        # Made in this bundle: show the sibling's name and price.
        sibling = None
        if change.parent_id and ref is not None:
            sibling = change.parent.children.filter(temp_id=ref).first()
        name = (sibling.effective_payload or {}).get("name") if sibling else None
        price = ""
        if sibling is not None and sibling.kind == "item_create":
            candidate = apply_payload_to_item(Item(), sibling.effective_payload or {})
            price = format_item_value(candidate)
        from items.replacement import _holders, _place_counts

        holders = _holders(club, old)
        return {
            "old_name": old.name,
            "old_price": format_item_value(old),
            "replacement_name": f"{name or ref or 'the replacement'} (made in this bundle)",
            "new_price": price or "Set when it is made",
            "holders": len(holders),
            "copies": sum(holders.values()),
            "places": _place_counts(club, old),
            "problems": [],
        }
    if rw.get("item_id") is not None:
        spec = ReplacementSpec(item=Item.objects.for_club(club).filter(pk=rw["item_id"]).first())
    else:
        spec = ReplacementSpec(
            base=Item.objects.for_club(club).filter(pk=rw.get("base_item_id")).first(),
            enchantment=Enchantment.objects.for_club(club)
            .filter(pk=rw.get("enchantment_id"))
            .first(),
            choice=rw.get("choice") or "",
        )
    return replacement_preview(club, old, spec)


def preview_item(change):
    """Item details for item_create / item_update / item_retire.

    Builds an unsaved ``Item`` so the existing item details body can be reused.
    - item_create: blank Item + payload (unchanged).
    - item_update pending: live item (by item_id or name) + payload applied.
    - item_update decided: before["fields"] + before["slots"] + payload applied.
    - item_retire: live item by name, no payload, "Will be retired" note.

    Context: item (unsaved, never saved), loot_rows, changed (set of labels),
    missing (bool), retiring (bool), title.
    GM-only details are shown and labelled: change review is admin-only.
    """
    from agent_access.change_kinds.item import (
        convert_legacy_traits,
        item_tag_names,
        normalize_legacy_snapshot,
        same_tag_names,
        tag_rows,
    )
    from agent_access.change_kinds.item_update import apply_payload_to_item
    from items.models import Item

    kind = change.kind
    payload = change.effective_payload or {}
    before = dict(change.before or {})
    club = change.club
    if kind == "item_update":
        # A legacy snapshot or payload carries traits: show them as tags.
        before_fields, before_tags = normalize_legacy_snapshot(
            before.get("fields", {}), before.get("tags"), None
        )
        before["fields"] = before_fields
        if before_tags is not None:
            before["tags"] = before_tags
        payload = convert_legacy_traits(
            payload, tags=before_tags or [], description=before_fields.get("description", "")
        )
    else:
        payload = convert_legacy_traits(payload)

    missing = False
    retiring = kind == "item_retire"
    retire_text = "Will be retired" if kind == "item_retire" else ""
    changed = set()
    loot_rows = None
    base_item = None

    if kind == "item_create":
        item = Item()
        item = apply_payload_to_item(item, payload)
        _apply_coin_keys(item, payload)
        title = payload.get("name", "")
    elif kind == "item_update":
        item_id = before.get("item_id")
        if change.status == "approved" or change.status in ("rejected", "undone"):
            # Decided: build from before snapshot, never from live item.
            fields = before.get("fields", {})
            if fields:
                item = _item_from_fields(fields)
                base_item = _item_from_fields(fields)
                item = apply_payload_to_item(item, payload)
                _apply_coin_keys(item, payload)
                title = payload.get("new_name") or fields.get("name", "")
                changed = _item_changed_fields(base_item, item, payload)
                loot_rows = _build_loot_rows(
                    club, base_item, payload, before_slots=before.get("slots", [])
                )
            else:
                # No before snapshot: fall back to live item behavior
                name = payload["name"]
                item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
                if item is None:
                    missing = True
                    item = Item()
                    item = apply_payload_to_item(item, payload)
                    _apply_coin_keys(item, payload)
                    title = payload.get("name", "")
                else:
                    base_item = copy.copy(item)
                    item = copy.copy(item)
                    item = apply_payload_to_item(item, payload)
                    _apply_coin_keys(item, payload)
                    title = payload.get("new_name") or item.name
                    changed = _item_changed_fields(base_item, item, payload)
                    loot_rows = _build_loot_rows(club, base_item, payload)
        else:
            # Pending: use live item.
            if item_id:
                item = Item.objects.for_club(club).filter(pk=item_id).first()
            else:
                name = payload["name"]
                item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
            if item is None:
                missing = True
                item = Item()
                item = apply_payload_to_item(item, payload)
                _apply_coin_keys(item, payload)
                title = payload.get("name", "")
            else:
                base_item = copy.copy(item)
                item = copy.copy(item)
                item = apply_payload_to_item(item, payload)
                _apply_coin_keys(item, payload)
                title = payload.get("new_name") or item.name
                changed = _item_changed_fields(base_item, item, payload)
                loot_rows = _build_loot_rows(club, base_item, payload)
    elif kind == "item_retire":
        name = payload.get("name", "")

        if change.status == "approved" or change.status in ("rejected", "undone"):
            # Decided retire: use change.target (set by apply).
            item = change.target
            if item is None:
                # Fall back to looking up by name, prefer active item.
                item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
                if item is None:
                    item = Item.objects.for_club(club).filter(name__iexact=name).first()
            retiring = True
            retire_text = "Retired"
        else:
            # Pending retire: same filter as item_retire.apply (active items only).
            item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
            retiring = True
            retire_text = "Will be retired"

        if item is None:
            missing = True
            item = Item(name=name)
            title = name
        else:
            base_item = copy.copy(item)
            item = copy.copy(item)
            title = item.name
    else:
        # Fallback for unknown item kinds
        item = Item()
        item = apply_payload_to_item(item, payload)
        _apply_coin_keys(item, payload)
        title = payload.get("name", "")

    replacement = None
    if kind == "item_retire" and change.status == "pending" and payload.get("replace_with"):
        replacement = _retire_replacement_preview(change, club, item, payload["replace_with"])

    proposed_tags = None
    if kind == "item_create":
        proposed_tags = tag_rows(club, payload.get("tags", []))
    elif kind == "item_update":
        if "tags" in payload:
            proposed_tags = tag_rows(club, payload["tags"])
            if "tags" in before:
                current_tags = before["tags"]
            elif base_item is not None and base_item.pk:
                current_tags = item_tag_names(base_item)
            else:
                current_tags = []
            if not same_tag_names(current_tags, payload["tags"]):
                changed.add("Tags")
        elif "tags" in before and change.status in ("approved", "rejected", "undone"):
            proposed_tags = tag_rows(club, before["tags"])

    return (
        "agent_access/changes/preview/item.html",
        {
            "change": change,
            "payload": payload,
            "item": item,
            "proposed_tags": proposed_tags,
            "loot_rows": loot_rows,
            "changed": sorted(changed),
            "missing": missing,
            "retiring": retiring,
            "retire_text": retire_text if kind == "item_retire" else "Will be retired",
            "replacement": replacement,
            "title": title,
            "coin_range_text": format_coin_range(item),
            "coin_range_touched": any(key in payload for key in COIN_KEYS),
        },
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

    item_ids = [r["item_id"] for r in requirements if r.get("item_id") is not None]
    names = item_names(club, item_ids)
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
    from ledger.coins import format_coins

    item_ids = [r["item_id"] for r in rewards if r.get("item_id") is not None]
    names = item_names(club, item_ids)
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
    building = payload.get("building", before.get("building"))
    if change.kind == "quest_create":
        building = building or DEFAULT_QUEST_BUILDING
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
        "start_date": display_date(start_date),
        "end_date": display_date(end_date),
        "max_completions": max_completions,
        "building_label": BUILDING_LABELS.get(building),
        "max_per_character": max_per_character,
        "requirements": req_rows,
        "rewards": rew_rows,
        "has_requirements": bool(req_rows),
        "has_rewards": bool(rew_rows),
        "coin_unit_sentence": COIN_UNIT_SENTENCE,
    }
    return ("agent_access/changes/preview/quest.html", ctx)


# ---------------------------------------------------------------------------
# Rotations
# ---------------------------------------------------------------------------


def preview_rotation(change):
    """Preview card for create/update/retire rotations.

    Falls back to change.before for update fields not in the payload. For
    retire, fetches the live rotation to show its actual fields and shops.
    """
    payload = change.effective_payload or {}
    before = change.before or {}
    club = change.club

    if change.kind == "rotation_retire":
        rotation_id = payload.get("rotation_id")
        live = find_rotation(club, rotation_id) if rotation_id else None
        if live:
            fields = rotation_fields(live)
            name = fields["name"]
            start_date = fields["start_date"]
            end_date = fields["end_date"]
            shops = fields["shops"]
        else:
            name = payload.get("name", "") or before.get("name", "")
            start_date = payload.get("start_date", before.get("start_date", ""))
            end_date = payload.get("end_date", before.get("end_date", ""))
            shops = payload.get("shops") or before.get("shops", [])
    else:
        name = payload.get("name") or before.get("name", "")
        start_date = (
            payload["start_date"] if "start_date" in payload else before.get("start_date", "")
        )
        end_date = payload["end_date"] if "end_date" in payload else before.get("end_date", "")
        shops = payload.get("shops") or before.get("shops", [])

    shop_rows = []
    for shop_key, shop_name in shop_labels(change, shops):
        shop_rows.append({"shop_id": shop_key, "name": shop_name})

    ctx = {
        "change": change,
        "payload": payload,
        "name": name,
        "start_date": display_date(start_date),
        "end_date": display_date(end_date),
        "shops": shop_rows,
        "has_shops": bool(shop_rows),
    }
    return ("agent_access/changes/preview/rotation.html", ctx)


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


# ---------------------------------------------------------------------------
# Enchantments and enchanted items (A58)
# ---------------------------------------------------------------------------


def _generated_display(line, change):
    from .change_kinds.shop_stock_update import _generated_display as display

    return display(line, change)


def _line_value(action, key, none_text):
    """Show a line value; a ``change`` action that omits the key keeps the old value."""
    if key not in action:
        return "unchanged" if action.get("action") == "change" else none_text
    return none_text if action[key] is None else action[key]


def _enchantment_line_rows(change, payload):
    """Rows for the enchantment line actions of a shop stock update."""
    from .change_kinds.shop_enchantment_lines import _name, _text

    actions = payload.get("enchantment_lines") or []
    saved = (change.before or {}).get("_enchantment_lines") or []
    rows = []
    for idx, action in enumerate(actions):
        old = saved[idx] if idx < len(saved) else None
        rows.append(
            {
                "action": action.get("action", ""),
                "name": _name(change, action),
                "before": _text(old) if old and old.get("exists") else "—",
                "quantity": _line_value(action, "quantity", "unlimited"),
                "sell": _line_value(action, "sell_percent", "shop rate"),
                "buy": _line_value(action, "buy_percent", "shop rate"),
                "removed": action.get("action") == "remove",
            }
        )
    return rows


def _example_bases(club, state):
    """Eligible plain bases for an enchantment state, built from tag names.

    Mirrors ``items.enchanting.eligible_bases``, but a proposed enchantment has
    no saved row, so the rules come from tag names.
    """
    from items.models import Item, ItemTag, normalize_tag_name

    qs = Item.objects.for_club(club).filter(
        retired=False, base_item__isnull=True, rarity="", is_container=False
    )
    club_tags = {}
    for tag in ItemTag.objects.filter(club=club):
        club_tags.setdefault(normalize_tag_name(tag.name), []).append(tag.pk)

    def tag_ids(names):
        return [pk for n in names for pk in club_tags.get(normalize_tag_name(n), [])]

    for name in state.get("require_all") or []:
        qs = qs.filter(tags__in=tag_ids([name]))
    if state.get("require_any"):
        qs = qs.filter(tags__in=tag_ids(state["require_any"]))
    if state.get("require_none"):
        qs = qs.exclude(tags__in=tag_ids(state["require_none"]))
    return qs.distinct().order_by("name")


def _enchantment_state(change):
    """Return ``(state, changed_fields)`` for an enchantment change."""
    from .change_kinds.enchantment import (
        DEFAULTS,
        ENCHANTMENT_FIELDS,
        comparable_state,
        convert_legacy_enchantment_traits,
        enchantment_state,
    )

    payload = change.effective_payload or {}
    before = change.before or {}
    if change.kind == "enchantment_create":
        payload = convert_legacy_enchantment_traits(change.club, payload)
        return {**DEFAULTS, **{k: payload[k] for k in ENCHANTMENT_FIELDS if k in payload}}, []
    old = before.get("state")
    if old is None:
        from items.models import Enchantment

        live = Enchantment.objects.filter(
            club=change.club, pk=payload.get("enchantment_id")
        ).first()
        old = enchantment_state(live) if live else {}
    old = comparable_state(old)
    payload = convert_legacy_enchantment_traits(change.club, payload, current=old)
    if change.kind == "enchantment_retire":
        return dict(old), []
    state = dict(old)
    changed = []
    for key in ENCHANTMENT_FIELDS:
        if key in payload:
            state[key] = payload[key]
            if payload[key] != old.get(key):
                changed.append(key)
    return state, changed


def _example_name(base, pattern, choices):
    from types import SimpleNamespace

    from items.enchanting import generated_name

    return generated_name(base, SimpleNamespace(name_pattern=pattern), (choices or [""])[0])


def preview_enchantment(change):
    """Card for enchantment create/update/retire, with an example result on one base."""
    from ledger.coins import format_coins

    from .change_kinds.enchantment import ENCHANTMENT_FIELDS, FIELD_LABELS

    before = change.before or {}
    old_state = before.get("state") or {}
    state, changed = _enchantment_state(change)
    bases = _example_bases(change.club, state)
    base = bases.first()
    pattern = state.get("name_pattern", "")
    choices = state.get("choices") or []
    example_name = _example_name(base, pattern, choices) if base else ""
    old_example_name = ""
    if base and "name_pattern" in changed:
        old_example_name = _example_name(base, old_state.get("name_pattern", ""), choices)
    retire = change.kind == "enchantment_retire"
    if retire:
        status_text = "Retired" if change.status == "approved" else "Will be retired"
    else:
        status_text = ""
    return (
        "agent_access/changes/preview/enchantment.html",
        {
            "change": change,
            "title": pattern,
            "state": state,
            "gm_details": state.get("gm_details", ""),
            "flat_price": format_coins(state.get("flat_cp") or 0),
            "tag_rows": [
                (FIELD_LABELS[f], state.get(f) or [])
                for f in (
                    "tags_added",
                    "tags_removed",
                    "require_all",
                    "require_any",
                    "require_none",
                )
                if state.get(f)
            ],
            "choices": choices,
            "example_base": base,
            "example_name": example_name,
            "example_price": format_coins(
                base.value_cp + (state.get("flat_cp") or 0) * base.value_units
            )
            if base
            else "",
            "old_example_name": old_example_name,
            "eligible_count": bases.count(),
            "changed": [FIELD_LABELS[f] for f in ENCHANTMENT_FIELDS if f in changed],
            "is_update": change.kind == "enchantment_update",
            "counts": {
                "generated_items": before.get("generated_items"),
                "shop_lines": before.get("shop_lines"),
            }
            if change.kind != "enchantment_create"
            else None,
            "status_text": status_text,
        },
    )


def _sibling_field(change, ref, field):
    sibling = change.parent.children.filter(temp_id=ref).first() if change.parent_id else None
    return (sibling.payload or {}).get(field, ref) if sibling else ref


def preview_enchanted_item(change):
    """Result item card for enchanted_item_create."""
    from items.enchanting import generated_fields, generated_tag_ids
    from items.models import Enchantment, Item, ItemTag

    payload = change.effective_payload or {}
    club = change.club
    applied = change.applied or {}
    ctx = {"change": change, "note": "", "item": None, "refs": None}
    base_id, ench_id = payload.get("base_item_id"), payload.get("enchantment_id")
    base = Item.objects.for_club(club).filter(pk=base_id).first() if base_id else None
    ench = Enchantment.objects.for_club(club).filter(pk=ench_id).first() if ench_id else None
    choice = payload.get("choice") or ""
    if base is None or ench is None:
        ctx["refs"] = {
            "base": base.name
            if base
            else _sibling_field(change, payload.get("base_item_ref"), "name"),
            "enchantment": ench.name_pattern
            if ench
            else _sibling_field(change, payload.get("enchantment_ref"), "name_pattern"),
            "choice": choice,
        }
        ctx["title"] = f"{ctx['refs']['base']} + {ctx['refs']['enchantment']}"
        return ("agent_access/changes/preview/enchanted_item.html", ctx)
    item = Item(**generated_fields(base, ench, choice))
    ids = generated_tag_ids(base, ench)
    ctx["proposed_tags"] = [
        {"name": t.name, "new": False, "color": t.pill_color}
        for t in ItemTag.objects.filter(pk__in=ids).order_by("name")
    ]
    ctx["item"] = item
    ctx["title"] = item.name
    if applied.get("item_id"):
        ctx["note"] = (
            "Created by this change" if applied.get("created") else "Reused an existing item"
        )
    elif Item.objects.filter(base_item=base, enchantment=ench, enchantment_choice=choice).exists():
        ctx["note"] = "Already exists (approval reuses it)"
    return ("agent_access/changes/preview/enchanted_item.html", ctx)


def _feature_sort_key(row):
    """Level, then given sort_order (a missing one sorts last), then name."""
    order = row.get("sort_order")
    return (row.get("level") or 1, order is None, order or 0, str(row.get("name", "")).casefold())


def feature_levels(rows):
    """Group feature row dicts by level, sorted, as ``[{"level": n, "rows": [...]}]``."""
    levels = []
    for row in sorted(rows, key=_feature_sort_key):
        level = row.get("level") or 1
        if not levels or levels[-1]["level"] != level:
            levels.append({"level": level, "rows": []})
        levels[-1]["rows"].append(row)
    return levels


def _feature_row(feature, default_edition, child=None):
    # An absent edition takes the subclass's; an explicit "" means both editions.
    edition = feature["edition"] if "edition" in feature else default_edition
    return {
        "name": feature.get("name", ""),
        "level": feature.get("level"),
        "sort_order": feature.get("sort_order"),
        "description": feature.get("description", ""),
        "edition_label": edition_label(edition or ""),
        "child": child,
    }


def preview_subclass(change, feature_children=()):
    """A subclass with its features grouped by level."""
    from character_options.models import CharacterClass

    payload = change.effective_payload or {}
    edition = payload.get("edition") or ""
    class_name = ""
    class_id = payload.get("class_id")
    if class_id:
        found = CharacterClass.objects.for_club(change.club).filter(pk=class_id).first()
        class_name = found.name if found else ""
    if not class_name:
        class_name = _sibling_field(change, payload.get("class_ref"), "name") or ""
    rows = [
        _feature_row(f, edition) for f in (payload.get("features") or []) if isinstance(f, dict)
    ]
    rows += [_feature_row(fp or {}, edition, card) for fp, card in feature_children]
    return (
        "agent_access/changes/preview/subclass.html",
        {
            "change": change,
            "name": payload.get("name", ""),
            "class_name": class_name,
            "description": payload.get("description", ""),
            "edition_label": edition_label(edition),
            "levels": feature_levels(rows),
            "feature_count": len(rows),
        },
    )


PREVIEWS = {
    "subclass_create": preview_subclass,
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
    "rotation_create": preview_rotation,
    "rotation_update": preview_rotation,
    "rotation_retire": preview_rotation,
    "enchantment_create": preview_enchantment,
    "enchantment_update": preview_enchantment,
    "enchantment_retire": preview_enchantment,
    "enchanted_item_create": preview_enchanted_item,
    "feature_request": preview_plain_text,
    "retire": preview_plain_text,
    # Starting equipment kinds share one review template (stubs for now).
    "starting_class_entry": starting_class_entry.preview,
    "starting_class_entry_remove": starting_class_entry_remove.preview,
    "starting_background_entry": starting_background_entry.preview,
    "starting_background_entry_remove": starting_background_entry_remove.preview,
    "starting_level_grant": starting_level_grant.preview,
    "starting_level_remove": starting_level_remove.preview,
    "starting_magic_entitlement": starting_magic_entitlement.preview,
    "starting_magic_remove": starting_magic_remove.preview,
}


def preview_for(change, **extra):
    """Return ``(template_name, context)`` for a change, or ``None``."""
    fn = PREVIEWS.get(change.kind)
    if fn is None:
        return None
    try:
        return fn(change, **extra)
    except Exception:
        # Never let a preview failure break the review page.
        return None


def kind_warnings(kind, change):
    """Review-page warnings from the kind's optional hook. A failing hook gives none."""
    hook = getattr(kind, "warnings", None)
    if hook is None:
        return []
    try:
        return list(hook(change))
    except Exception:
        return []
