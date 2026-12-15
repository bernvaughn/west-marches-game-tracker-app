"""Shared checks for a shop's enchantment lines and pre-enchanted stock (A56).

An enchantment line names one club enchantment (``enchantment_id``) with an
optional ``quantity`` (null means unlimited) and optional ``sell_percent`` and
``buy_percent`` (0..1000, null means the shop rate).
"""

from agent_access.mcp.limits import MAX_STOCK_LINES

from .base import ChangeInvalid, DiffRow

MAX_ENCHANTMENT_LINES = MAX_STOCK_LINES
_ACTIONS = {"add", "change", "remove"}
_FIELDS = ("quantity", "sell_percent", "buy_percent")
_KEYS = {"action", "enchantment_id", *_FIELDS}
STALE = (
    "The shop's enchantment lines changed after this proposal was made. "
    "Re-propose with current values."
)


def _whole(value, low, high) -> bool:
    return value is None or (
        isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
    )


def clean_enchantment_line_actions(club, shop, actions, errors, key="enchantment_lines"):
    """Check add/change/remove actions on a shop's enchantment lines.

    Records each problem in ``errors`` and returns the cleaned actions.
    ``shop`` may be None (unknown shop): the existing-line checks are skipped.
    """
    from items.models import Enchantment

    if not isinstance(actions, list):
        errors[key] = "enchantment_lines must be a list of actions."
        return []
    if len(actions) > MAX_ENCHANTMENT_LINES:
        errors[key] = f"At most {MAX_ENCHANTMENT_LINES} enchantment lines per proposal."
        return []

    known = {e.pk: e for e in Enchantment.objects.for_club(club)}
    have = set(shop.enchantment_lines.values_list("enchantment_id", flat=True)) if shop else set()
    seen = set()
    cleaned = []
    for idx, entry in enumerate(actions):
        where = f"{key}[{idx}]"
        if not isinstance(entry, dict):
            errors[where] = "Each enchantment line must be an object."
            continue
        unknown = set(entry) - _KEYS
        if unknown:
            errors[where] = f"unknown fields: {', '.join(sorted(unknown))}."
            continue
        action = entry.get("action", "add")
        if action not in _ACTIONS:
            errors[where] = f"invalid action '{action}'. Must be one of: add, change, remove."
            continue
        ench_id = entry.get("enchantment_id")
        ench = None if isinstance(ench_id, bool) else known.get(ench_id)
        if ench is None:
            errors[where] = (
                f"Unknown enchantment_id {ench_id!r}. Use list_enchantments to find ids."
            )
            continue
        if not _whole(entry.get("quantity"), 0, 2**31 - 1):
            errors[where] = "quantity must be a whole number 0 or more, or null for unlimited."
            continue
        if not (_whole(entry.get("sell_percent"), 0, 1000) and _whole(entry.get("buy_percent"), 0, 1000)):
            errors[where] = "sell_percent and buy_percent must be whole numbers from 0 to 1000."
            continue
        given = [f for f in _FIELDS if f in entry]
        if action == "remove" and given:
            errors[where] = "'remove' does not take quantity or percents."
            continue
        if action == "change" and not given:
            errors[where] = "'change' requires at least one of quantity, sell_percent, buy_percent."
            continue
        if ench.retired and action != "remove":
            errors[where] = f'Enchantment "{ench.name_pattern}" is retired.'
            continue
        if ench.pk in seen:
            errors[where] = f'Enchantment "{ench.name_pattern}" appears more than once.'
            continue
        seen.add(ench.pk)
        if shop is not None:
            if action == "add" and ench.pk in have:
                errors[where] = (
                    f'This shop already offers "{ench.name_pattern}"; use change.'
                )
                continue
            if action != "add" and ench.pk not in have:
                errors[where] = f'This shop does not offer "{ench.name_pattern}".'
                continue
        out = {"action": action, "enchantment_id": ench.pk}
        out.update({f: entry[f] for f in given})
        cleaned.append(out)
    return cleaned


def _live(shop, ench_id) -> dict:
    row = shop.enchantment_lines.filter(enchantment_id=ench_id).first()
    if row is None:
        return {"exists": False, "quantity": None, "sell_percent": None, "buy_percent": None}
    return {
        "exists": True,
        "quantity": row.quantity,
        "sell_percent": row.sell_percent,
        "buy_percent": row.buy_percent,
    }


def snapshot_lines(shop, actions) -> list:
    """Return the live state of each action's line, in order."""
    return [_live(shop, a["enchantment_id"]) for a in actions]


def lines_state(shop) -> list:
    """Return every line of the shop as sorted, JSON-safe lists. Undo compares it."""
    return sorted(
        [r.enchantment_id, r.quantity, r.sell_percent, r.buy_percent]
        for r in shop.enchantment_lines.all()
    )


def check_fresh(club, shop, actions, saved) -> list:
    """Re-check the actions against the live shop. Return ``(enchantment, live)`` pairs."""
    from items.models import Enchantment

    targets = []
    for idx, action in enumerate(actions):
        ench = Enchantment.objects.for_club(club).filter(pk=action["enchantment_id"]).first()
        if ench is None:
            raise ChangeInvalid(f"Enchantment id={action['enchantment_id']} no longer exists.")
        if ench.retired and action["action"] != "remove":
            raise ChangeInvalid(f'Enchantment "{ench.name_pattern}" is retired.')
        live = _live(shop, ench.pk)
        old = saved[idx] if saved and idx < len(saved) else None
        if old is not None:
            if live != old:
                raise ChangeInvalid(STALE)
        elif (action["action"] == "add") == live["exists"]:
            raise ChangeInvalid(STALE)
        targets.append((ench, live))
    return targets


def write_lines(shop, actions, targets) -> dict:
    """Write the actions. Return the undo record."""
    from shops.models import ShopEnchantment

    entries = []
    for action, (ench, live) in zip(actions, targets, strict=True):
        lookup = {"shop": shop, "enchantment": ench}
        if action["action"] == "remove":
            ShopEnchantment.objects.filter(**lookup).delete()
        else:
            values = {f: action[f] for f in _FIELDS if f in action}
            ShopEnchantment.objects.update_or_create(**lookup, defaults=values)
        entries.append({"enchantment_id": ench.pk, **live})
    return {"entries": entries, "state": lines_state(shop)}


def undo_lines(shop, record) -> None:
    """Put each line back as it was, newest change first."""
    from shops.models import ShopEnchantment

    for rec in reversed(record["entries"]):
        lookup = {"shop": shop, "enchantment_id": rec["enchantment_id"]}
        if rec["exists"]:
            ShopEnchantment.objects.update_or_create(
                **lookup, defaults={f: rec[f] for f in _FIELDS}
            )
        else:
            ShopEnchantment.objects.filter(**lookup).delete()


def _text(values) -> str:
    def part(label, value, none):
        return f"{label}: {none if value is None else value}"

    return ", ".join(
        [
            part("qty", values.get("quantity"), "unlimited"),
            part("sell%", values.get("sell_percent"), "shop default"),
            part("buy%", values.get("buy_percent"), "shop default"),
        ]
    )


def _name(change, action) -> str:
    """Name of the action's enchantment; a ``$temp`` ref reads from its bundle sibling."""
    from items.models import Enchantment

    ref = action.get("enchantment_ref")
    if ref is not None:
        sibling = change.parent.children.filter(temp_id=ref).first() if change.parent_id else None
        return (sibling.payload or {}).get("name_pattern", ref) if sibling else ref
    ench = Enchantment.objects.filter(pk=action.get("enchantment_id")).first()
    return ench.name_pattern if ench else f"enchantment {action.get('enchantment_id')}"


def diff_rows(change, actions, saved) -> list[DiffRow]:
    """One diff row per enchantment line action."""
    rows = []
    for idx, action in enumerate(actions):
        old = saved[idx] if saved and idx < len(saved) else None
        before = _text(old) if old and old["exists"] else "—"
        if action["action"] == "remove":
            after = "— (removed)"
        elif action["action"] == "change" and old:
            after = _text({f: action.get(f, old[f]) for f in _FIELDS})
        else:
            after = _text(action)
        rows.append(
            DiffRow(
                label=f"Enchantment line: {action['action']} {_name(change, action)}",
                before=before,
                after=after,
            )
        )
    return rows


def check_generated(base, enchantment, choice=""):
    """Dry-run the generated item for a stock line. Return ``(existing item or None, choice)``.

    Runs the real service in a savepoint that is rolled back, so a validate
    call never leaves an item behind. Raises ChangeInvalid with the service's message.
    """
    from django.db import transaction

    from items.enchanting import EnchantingError, get_or_create_generated_item
    from items.models import Item

    from .enchantment import enchanting_error_to_invalid

    existed = Item.objects.filter(
        base_item=base, enchantment=enchantment, enchantment_choice__iexact=choice
    ).first()
    try:
        with transaction.atomic():
            item = get_or_create_generated_item(base, enchantment, choice or "")
            transaction.set_rollback(True)
    except EnchantingError as exc:
        raise enchanting_error_to_invalid(exc) from exc
    return existed, item.enchantment_choice
