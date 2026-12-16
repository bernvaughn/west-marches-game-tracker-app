"""Shared checks for a shop's buy mode and buy list (A72).

A buy list entry names one item (``item_id``) or one club tag (``tag``, by
name), with an optional ``buy_percent`` (0..1000 or null).
"""

from .base import ChangeInvalid

MAX_BUY_LIST = 50
_ENTRY_KEYS = {"item_id", "tag", "buy_percent"}


def clean_buy_mode(value, errors, key="buy_mode"):
    """Return a valid buy mode, or record an error and return None."""
    from shops.models import Shop

    values = list(Shop.BuyMode.values)
    if not isinstance(value, str) or value not in values:
        errors[key] = f"'{value}' is not a valid buy_mode. Valid values: {', '.join(values)}."
        return None
    return value


def clean_buy_list(club, entries, errors, key="buy_list"):
    """Check every entry and record each problem in ``errors``.

    Returns the cleaned entries (canonical tag names), or None when the
    list itself is not usable.
    """
    from items.models import Item, ItemTag, normalize_tag_name

    if not isinstance(entries, list):
        errors[key] = "buy_list must be a list of entries."
        return None
    if len(entries) > MAX_BUY_LIST:
        errors[key] = f"A buy list can have at most {MAX_BUY_LIST} entries."
        return None

    tags = {normalize_tag_name(t.name): t for t in ItemTag.objects.for_club(club)}
    items = {i.pk: i for i in Item.objects.for_club(club)}
    seen_items = set()
    seen_tags = set()
    cleaned = []
    for idx, entry in enumerate(entries):
        where = f"{key}[{idx}]"
        if not isinstance(entry, dict):
            errors[where] = "Each entry must be an object."
            continue
        unknown = set(entry) - _ENTRY_KEYS
        if unknown:
            errors[where] = f"unknown fields: {', '.join(sorted(unknown))}."
            continue
        has_item = "item_id" in entry
        has_tag = "tag" in entry
        if has_item == has_tag:
            errors[where] = "give exactly one of item_id or tag."
            continue
        percent = entry.get("buy_percent")
        if percent is not None and (
            isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 1000
        ):
            errors[where] = "buy_percent must be a whole number from 0 to 1000, or null."
            continue
        if has_item:
            item_id = entry["item_id"]
            item = None if isinstance(item_id, bool) else items.get(item_id)
            if item is None:
                errors[where] = f"unknown item_id {item_id!r}."
            elif item.retired:
                errors[where] = f'item "{item.name}" (id={item.pk}) is retired.'
            elif item.pk in seen_items:
                errors[where] = f'item "{item.name}" appears more than once.'
            else:
                seen_items.add(item.pk)
                cleaned.append({"item_id": item.pk, "buy_percent": percent})
        else:
            name = entry["tag"]
            tag = tags.get(normalize_tag_name(name)) if isinstance(name, str) else None
            if tag is None:
                errors[where] = f'unknown tag "{name}". Use a tag name from this club.'
            elif tag.retired:
                errors[where] = f'tag "{tag.name}" is retired.'
            elif tag.pk in seen_tags:
                errors[where] = f'tag "{tag.name}" appears more than once.'
            else:
                seen_tags.add(tag.pk)
                cleaned.append({"tag": tag.name, "buy_percent": percent})
    return cleaned


def resolve_buy_list(club, entries):
    """Re-resolve cleaned entries at apply time.

    Returns ``(item_rows, tag_rows)`` as lists of ``(object, percent)``.
    Raises ChangeInvalid when an item or tag is gone or retired.
    """
    from items.models import Item, ItemTag, tag_named

    item_rows = []
    tag_rows = []
    for idx, entry in enumerate(entries or []):
        where = f"buy_list[{idx}]"
        percent = entry.get("buy_percent")
        if "item_id" in entry:
            item = Item.objects.for_club(club).filter(pk=entry["item_id"]).first()
            if item is None or item.retired:
                msg = f"item id={entry['item_id']} is missing or retired."
                raise ChangeInvalid(msg, errors={where: msg})
            item_rows.append((item, percent))
        else:
            tag = tag_named(ItemTag.objects.for_club(club), entry["tag"]).first()
            if tag is None or tag.retired:
                msg = f'tag "{entry["tag"]}" is missing or retired.'
                raise ChangeInvalid(msg, errors={where: msg})
            tag_rows.append((tag, percent))
    return item_rows, tag_rows


def buy_list_state(shop) -> dict:
    """Return the shop's buy list as sorted, JSON-safe pairs. Undo compares it."""
    items = sorted([e.item_id, e.buy_percent] for e in shop.buy_entries.all())
    tags = sorted([e.tag_id, e.buy_percent] for e in shop.buy_tag_entries.all())
    return {"items": items, "tags": tags}


def buy_list_text(entries) -> str:
    """One line per entry, for diff rows."""
    from items.models import Item

    ids = [e["item_id"] for e in entries if "item_id" in e]
    names = dict(Item.objects.filter(pk__in=ids).values_list("pk", "name"))
    lines = []
    for entry in entries:
        percent = entry.get("buy_percent")
        rate = buy_rate_text(percent)
        if "item_id" in entry:
            name = names.get(entry["item_id"], f"item {entry['item_id']}")
            lines.append(f"{name} (item) at {rate}")
        else:
            lines.append(f"{entry['tag']} (tag) at {rate}")
    return "\n".join(lines)


_ACTIONS = {"add", "change", "remove"}
_ACTION_KEYS = {"action", "item_id", "tag", "buy_percent"}


def _percent_ok(percent) -> bool:
    if percent is None:
        return True
    return not isinstance(percent, bool) and isinstance(percent, int) and 0 <= percent <= 1000


def buy_rate_text(percent) -> str:
    """Return the rate for a diff row."""
    return "shop rate" if percent is None else f"{percent}%"


def buy_mode_label(value) -> str:
    """Return the label of a buy mode, or the raw value."""
    from shops.models import Shop

    try:
        return str(Shop.BuyMode(value).label)
    except ValueError:
        return str(value)


def clean_buy_list_actions(club, shop, actions, errors, key="buy_list"):
    """Check add/change/remove actions on an existing shop's buy list.

    Records each problem in ``errors`` and returns the cleaned actions.
    ``shop`` may be None (unknown shop): the existing-entry checks are skipped.
    """
    from items.models import Item, ItemTag, normalize_tag_name

    if not isinstance(actions, list):
        errors[key] = "buy_list must be a list of actions."
        return []
    if len(actions) > MAX_BUY_LIST:
        errors[key] = f"A buy list change can have at most {MAX_BUY_LIST} actions."
        return []

    tags = {normalize_tag_name(t.name): t for t in ItemTag.objects.for_club(club)}
    items = {i.pk: i for i in Item.objects.for_club(club)}
    have_items = set(shop.buy_entries.values_list("item_id", flat=True)) if shop else set()
    have_tags = set(shop.buy_tag_entries.values_list("tag_id", flat=True)) if shop else set()
    seen = set()
    cleaned = []
    for idx, entry in enumerate(actions):
        where = f"{key}[{idx}]"
        if not isinstance(entry, dict):
            errors[where] = "Each action must be an object."
            continue
        unknown = set(entry) - _ACTION_KEYS
        if unknown:
            errors[where] = f"unknown fields: {', '.join(sorted(unknown))}."
            continue
        action = entry.get("action")
        if action not in _ACTIONS:
            errors[where] = f"invalid action '{action}'. Must be one of: add, change, remove."
            continue
        has_item = "item_id" in entry
        has_tag = "tag" in entry
        if has_item == has_tag:
            errors[where] = "give exactly one of item_id or tag."
            continue
        percent = entry.get("buy_percent")
        if not _percent_ok(percent):
            errors[where] = "buy_percent must be a whole number from 0 to 1000, or null."
            continue
        if action == "change" and "buy_percent" not in entry:
            errors[where] = "'change' requires buy_percent (null for the shop rate)."
            continue
        if action == "remove" and "buy_percent" in entry:
            errors[where] = "'remove' does not take buy_percent."
            continue
        if has_item:
            item_id = entry["item_id"]
            target = None if isinstance(item_id, bool) else items.get(item_id)
            if target is None:
                errors[where] = f"unknown item_id {item_id!r}."
                continue
            label = f'item "{target.name}"'
            ident = ("item", target.pk)
            exists = target.pk in have_items
        else:
            name = entry["tag"]
            target = tags.get(normalize_tag_name(name)) if isinstance(name, str) else None
            if target is None:
                errors[where] = f'unknown tag "{name}". Use a tag name from this club.'
                continue
            label = f'tag "{target.name}"'
            ident = ("tag", target.pk)
            exists = target.pk in have_tags
        if target.retired and action != "remove":
            errors[where] = f"{label} is retired."
            continue
        if ident in seen:
            errors[where] = f"{label} appears more than once."
            continue
        seen.add(ident)
        if shop is not None:
            if action == "add" and exists:
                errors[where] = f"{label} is already on the buy list; use change."
                continue
            if action != "add" and not exists:
                errors[where] = f"{label} is not on the buy list."
                continue
        out = {"action": action}
        if has_item:
            out["item_id"] = target.pk
        else:
            out["tag"] = target.name
        if action != "remove":
            out["buy_percent"] = percent
        cleaned.append(out)
    return cleaned
