"""Shared helpers for the downtime action change kinds.

Not a registered change kind itself. Holds the field list, date parsing,
text/cost/date validation, the active-action name clash check, and the
action lookup used by create/update/retire.
"""

from datetime import date
from types import SimpleNamespace

from django.db import transaction

from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_ENTRIES,
    MAX_ENTRY_FLAVOUR,
    MAX_ENTRY_ITEMS,
    MAX_INT,
    MAX_NAME,
)
from play_sessions.core import club_today
from shops.buildings import Building

from .base import ChangeInvalid, DiffRow, validate_name  # noqa: F401 (re-exported)

FIELDS = ["name", "description", "cost", "start_date", "end_date"]


BUILDING_LABELS = dict(Building.choices)


def validate_building(value, *, default=None):
    if default is not None and value in (None, ""):
        return default
    if value not in Building.values:
        message = f"{value!r} is not a valid building. Valid values: {', '.join(Building.values)}."
        raise ChangeInvalid(message, errors={"building": message})
    return value


def fields_match(current, recorded, *, details=()):
    """Compare snapshots, allowing older records to omit building."""
    recorded_fields = {key: value for key, value in recorded.items() if key not in details}
    if "building" not in recorded_fields:
        current = {key: value for key, value in current.items() if key != "building"}
    return current == recorded_fields


def _parse_date(value):
    """Parse an ISO date string or date into a date, or None for empty."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _date_iso(value):
    """Return an ISO date string or None."""
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


CREATE_FIELDS = [*FIELDS, "building"]
DEFAULT_BUILDING = Building.INN


def action_fields(action) -> dict:
    """Read a DowntimeAction's proposal fields as JSON-safe values."""
    return {
        "name": action.name,
        "building": action.building,
        "description": action.description,
        "cost": action.cost,
        "start_date": _date_iso(action.start_date),
        "end_date": _date_iso(action.end_date),
    }


def active_name_clash(club, name):
    """Return the active action in the club with this name (case-insensitive)."""
    from downtime.models import DowntimeAction

    today = club_today(club)
    return DowntimeAction.objects.for_club(club).live_on(today).filter(name__iexact=name).first()


def find_action(club, name):
    """Return the action in the club with this name (case-insensitive), or None."""
    from downtime.models import DowntimeAction

    return DowntimeAction.objects.for_club(club).filter(name__iexact=name).first()


def validate_description(value):
    """Validate description: at most 5000 characters."""
    text = value or ""
    if len(text) > MAX_DESCRIPTION:
        raise ChangeInvalid(
            f"Description exceeds {MAX_DESCRIPTION} characters",
            errors={"description": f"Description exceeds {MAX_DESCRIPTION} characters"},
        )
    return text


def validate_cost(value):
    """Validate cost: a whole number of 1 or more."""
    if value is None:
        raise ChangeInvalid(
            "Cost must be a whole number.", errors={"cost": "Cost must be a whole number."}
        )
    try:
        cost = int(value)
    except (TypeError, ValueError) as err:
        raise ChangeInvalid(
            "Cost must be a whole number.", errors={"cost": "Cost must be a whole number."}
        ) from err
    if cost < 1:
        raise ChangeInvalid("Cost must be at least 1.", errors={"cost": "Cost must be at least 1."})
    return cost


def validate_dates(start_date, end_date):
    """Validate dates: end not before start. Returns parsed dates."""
    start = _parse_date(start_date)
    end = _parse_date(end_date)
    if start and end and start > end:
        raise ChangeInvalid(
            "The end date must not be before the start date.",
            errors={"end_date": "The end date must not be before the start date."},
        )
    return start, end


def validate_entries(club, entries):
    """Validate and clean the reward table entries.

    Returns a list of entry dicts:
        {"label", "weight", "coins", "items": [{"item_id", "quantity"}, ...]}
    plus "flavour" when the entry has one (a missing key means "").
    Every error names the entry index.
    """
    from items.models import Item

    if not isinstance(entries, list):
        raise ChangeInvalid(
            "Entries must be a list.", errors={"entries": "Entries must be a list."}
        )
    if len(entries) > MAX_ENTRIES:
        raise ChangeInvalid(
            f"Entries exceeds {MAX_ENTRIES}.",
            errors={"entries": f"Entries exceeds {MAX_ENTRIES}."},
        )

    item_rows = Item.objects.for_club(club).in_bulk()
    cleaned = []
    for index, entry in enumerate(entries):
        prefix = f"entries[{index}]"
        if not isinstance(entry, dict):
            raise ChangeInvalid(
                f"{prefix} must be an object.", errors={prefix: f"{prefix} must be an object."}
            )
        unknown = set(entry.keys()) - {"label", "weight", "coins", "items", "flavour"}
        if unknown:
            raise ChangeInvalid(
                f"{prefix}: unknown fields: {', '.join(sorted(unknown))}",
                errors={prefix: f"unknown fields: {', '.join(sorted(unknown))}"},
            )

        errors = {}

        label = (entry.get("label") or "").strip()
        if not label:
            errors[f"{prefix}.label"] = "Label is required."
        elif len(label) > MAX_NAME:
            errors[f"{prefix}.label"] = f"Label exceeds {MAX_NAME} characters."

        weight = entry.get("weight", 1)
        if isinstance(weight, bool) or not isinstance(weight, int):
            errors[f"{prefix}.weight"] = "Weight must be a whole number."
        elif weight < 1:
            errors[f"{prefix}.weight"] = "Weight must be at least 1."
        elif weight > MAX_INT:
            errors[f"{prefix}.weight"] = f"Weight must be at most {MAX_INT}."

        coins = entry.get("coins", 0)
        if isinstance(coins, bool) or not isinstance(coins, int):
            errors[f"{prefix}.coins"] = "Coins must be a whole number."
        elif coins < 0:
            errors[f"{prefix}.coins"] = "Coins must be at least 0."
        elif coins > MAX_INT:
            errors[f"{prefix}.coins"] = f"Coins must be at most {MAX_INT}."

        flavour = entry.get("flavour", "")
        if flavour is None:
            flavour = ""
        if not isinstance(flavour, str):
            errors[f"{prefix}.flavour"] = "Flavor must be text."
            flavour = ""
        else:
            flavour = flavour.strip()
            if len(flavour) > MAX_ENTRY_FLAVOUR:
                errors[f"{prefix}.flavour"] = f"Flavor exceeds {MAX_ENTRY_FLAVOUR} characters."

        items_raw = entry.get("items", [])
        cleaned_items = []
        if not isinstance(items_raw, list):
            errors[f"{prefix}.items"] = "Items must be a list."
        elif len(items_raw) > MAX_ENTRY_ITEMS:
            errors[f"{prefix}.items"] = f"Items exceeds {MAX_ENTRY_ITEMS}."
        else:
            for item_index, item in enumerate(items_raw):
                item_prefix = f"{prefix}.items[{item_index}]"
                if not isinstance(item, dict):
                    errors[item_prefix] = "must be an object."
                    continue
                item_id = item.get("item_id")
                if isinstance(item_id, bool) or not isinstance(item_id, int):
                    errors[item_prefix] = "item_id must be a whole number."
                elif item_id not in item_rows:
                    errors[item_prefix] = f"Unknown item id {item_id}."
                elif item_rows[item_id].retired:
                    errors[item_prefix] = f"Item id {item_id} is retired."
                else:
                    quantity = item.get("quantity", 1)
                    if isinstance(quantity, bool) or not isinstance(quantity, int):
                        errors[item_prefix] = "Quantity must be a whole number."
                    elif quantity < 1:
                        errors[item_prefix] = "Quantity must be at least 1."
                    elif quantity > MAX_INT:
                        errors[item_prefix] = f"Quantity must be at most {MAX_INT}."
                    else:
                        cleaned_items.append({"item_id": item_id, "quantity": quantity})

        if errors:
            raise ChangeInvalid(f"{prefix} is invalid.", errors=errors)

        row = {"label": label, "weight": weight, "coins": coins, "items": cleaned_items}
        if flavour:
            row["flavour"] = flavour
        cleaned.append(row)
    return cleaned


def entries_snapshot(action):
    """Return the action's reward table as JSON-safe rows, ordered by order, id."""
    rows = []
    for entry in action.plain_entries().order_by("order", "id"):
        row = {
            "label": entry.label,
            "weight": entry.weight,
            "coins": entry.coins,
            "items": [
                {"item_id": item.item_id, "quantity": item.quantity}
                for item in entry.items.all().order_by("id")
            ],
        }
        if entry.flavour:
            row["flavour"] = entry.flavour
        rows.append(row)
    return rows


def replace_entries(action, entries):
    """Replace the action's reward table with the given entries.

    Re-checks that every item id exists in the club and is not retired;
    raises ChangeInvalid otherwise.
    """
    from downtime.models import DowntimeEntry, DowntimeEntryItem
    from items.models import Item

    entries = list(entries or [])
    if len(entries) > MAX_ENTRIES:
        raise ChangeInvalid(
            f"Entries exceeds {MAX_ENTRIES}.",
            errors={"entries": f"Entries exceeds {MAX_ENTRIES}."},
        )

    item_ids = {item["item_id"] for entry in entries for item in entry.get("items", [])}
    item_rows = Item.objects.for_club(action.club).in_bulk(item_ids) if item_ids else {}

    with transaction.atomic():
        action.plain_entries().delete()
        for index, entry in enumerate(entries):
            entry_obj = DowntimeEntry.objects.create(
                action=action,
                label=entry["label"],
                weight=entry["weight"],
                coins=entry["coins"],
                flavour=entry.get("flavour", ""),
                order=index,
            )
            for item in entry.get("items", []):
                item_obj = item_rows.get(item["item_id"])
                if item_obj is None or item_obj.retired:
                    raise ChangeInvalid(f"Unknown item id {item['item_id']}.")
                DowntimeEntryItem.objects.create(
                    entry=entry_obj, item=item_obj, quantity=item["quantity"]
                )


def entry_diff_rows(club, before, after):
    """Diff rows for the reward table, using chances for the percentages."""
    from downtime.services import chances
    from items.models import Item

    before = list(before or [])
    after = list(after or [])

    item_ids = {item["item_id"] for entry in before + after for item in entry.get("items", [])}
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}

    before_objs = [SimpleNamespace(weight=e.get("weight", 1)) for e in before]
    after_objs = [SimpleNamespace(weight=e.get("weight", 1)) for e in after]
    before_percents = [pct for _e, pct in chances(before_objs)]
    after_percents = [pct for _e, pct in chances(after_objs)]

    if not after:
        return [
            DiffRow(
                label="Rewards",
                before=_entry_table_string(before, names, before_percents) if before else "—",
                after="None yet. Players cannot spend on this action until it has rewards.",
            )
        ]

    rows = []
    for index in range(max(len(before), len(after))):
        label = f"Reward {index + 1}"
        if index >= len(before):
            rows.append(
                DiffRow(
                    label=label,
                    before="—",
                    after=_entry_string(after[index], names, after_percents[index]),
                )
            )
        elif index >= len(after):
            rows.append(
                DiffRow(
                    label=label,
                    before=_entry_string(before[index], names, before_percents[index]),
                    after="—",
                )
            )
        else:
            b_string = _entry_string(before[index], names, before_percents[index])
            a_string = _entry_string(after[index], names, after_percents[index])
            if b_string != a_string:
                rows.append(DiffRow(label=label, before=b_string, after=a_string))
    return rows


def _entry_string(entry, names, pct):
    """Render one entry as "label - pct% - reward" (chance from floatformat:1)."""
    reward = _entry_reward(entry, names)
    text = f"{entry['label']} - {pct:.1f}%"
    if reward:
        text = f"{text} - {reward}"
    if entry.get("flavour"):
        text = f'{text} - "{entry["flavour"]}"'
    return text


def _entry_reward(entry, names):
    """Render the reward part of an entry: "50 cp, 2 x Rope"."""
    parts = []
    if entry.get("coins"):
        parts.append(f"{entry.get('coins')} cp")
    parts.extend(
        f"{item['quantity']} x {names[item['item_id']]}" for item in entry.get("items", [])
    )
    return ", ".join(parts)


def _entry_table_string(entries, names, percents):
    """Render a whole table for a diff cell: entries joined by " | "."""
    return " | ".join(
        _entry_string(entry, names, pct) for entry, pct in zip(entries, percents, strict=True)
    )


# --- Mini adventure trees -------------------------------------------------


def clean_adventure(context, raw):
    """Validate a keyed adventure tree without writing. Return a JSON-safe copy.

    Each tree problem becomes its own `ChangeInvalid.errors` value.
    """
    import copy

    from downtime.adventure.tree import validate_tree

    problems = validate_tree(context, raw)
    if problems:
        errors = {f"adventure[{index}]": text for index, text in enumerate(problems)}
        raise ChangeInvalid("The adventure is invalid: " + " ".join(problems), errors=errors)
    return copy.deepcopy(raw)


def tree_snapshot(action):
    """Full admin snapshot of the action's tree (hidden rewards and row IDs), or None."""
    from downtime.adventure.tree import tree_to_dict

    return tree_to_dict(action, include_secret=True)


def full_snapshot(action):
    """Scalar fields, plain rewards and, when present, the full adventure tree."""
    snap = action_fields(action) | {"entries": entries_snapshot(action)}
    tree = tree_snapshot(action)
    if tree is not None:
        snap["adventure"] = tree
    return snap


def snapshot_mismatch(current, recorded):
    """Return "fields", "entries" or "adventure" for the first difference, else None.

    An older record may omit building or the adventure key; omission means no tree.
    """
    scalars = {k: v for k, v in current.items() if k not in ("entries", "adventure")}
    if not fields_match(scalars, recorded, details=("entries", "adventure")):
        return "fields"
    if current.get("entries", []) != recorded.get("entries", []):
        return "entries"
    if current.get("adventure") != recorded.get("adventure"):
        return "adventure"
    return None


def service_errors(err):
    """Flatten a Django ValidationError into one message."""
    return " ".join(err.messages)


def _strip_ids(tree, keep):
    """Copy a tree payload, dropping row IDs that are not in `keep` (by row type)."""
    import copy

    tree = copy.deepcopy(tree)
    for prompt in tree["prompts"]:
        if prompt.get("id") not in keep["prompt"]:
            prompt.pop("id", None)
        for choice in prompt["choices"]:
            if choice.get("id") not in keep["choice"]:
                choice.pop("id", None)
            outcome = (choice.get("goes_to") or {}).get("outcome")
            if outcome is not None:
                if outcome.get("id") not in keep["outcome"]:
                    outcome.pop("id", None)
                for entry in outcome.get("entries", []):
                    if entry.get("id") not in keep["entry"]:
                        entry.pop("id", None)
    return tree


def tree_ids(tree):
    """Row IDs in a tree payload, grouped by type."""
    ids = {"prompt": set(), "choice": set(), "outcome": set(), "entry": set()}
    for prompt in (tree or {}).get("prompts", []):
        ids["prompt"].add(prompt.get("id"))
        for choice in prompt["choices"]:
            ids["choice"].add(choice.get("id"))
            outcome = (choice.get("goes_to") or {}).get("outcome")
            if outcome is not None:
                ids["outcome"].add(outcome.get("id"))
                ids["entry"].update(e.get("id") for e in outcome.get("entries", []))
    return {kind: {i for i in values if i} for kind, values in ids.items()}


def restore_tree(action, wanted, current):
    """Restore `wanted` over `current`: retain live IDs, recreate removed rows."""
    from django.core.exceptions import ValidationError

    from downtime.adventure.tree import save_tree

    payload = _strip_ids(wanted, tree_ids(current))
    try:
        save_tree(action, payload)
    except ValidationError as err:
        from .base import ChangeNotUndoable

        raise ChangeNotUndoable(service_errors(err)) from err


def tree_diff_rows(before, after):
    """One Adventure diff row when the tree differs."""
    if before == after:
        return []

    def describe(tree):
        if not tree:
            return "—"
        prompts = tree["prompts"]
        choices = sum(len(p["choices"]) for p in prompts)
        return f"{len(prompts)} prompts, {choices} choices"

    return [DiffRow(label="Adventure", before=describe(before), after=describe(after))]


def project_adventure(tree):
    """Copy a stored tree without hidden (secret) entries, for non-admin MCP callers."""
    import copy

    if not tree:
        return tree
    tree = copy.deepcopy(tree)
    for prompt in tree.get("prompts", []):
        for choice in prompt.get("choices", []):
            outcome = (choice.get("goes_to") or {}).get("outcome")
            if outcome is not None:
                outcome["entries"] = [e for e in outcome.get("entries", []) if e.get("shown", True)]
    return tree


def project_snapshot_for(change, value):
    """Copy a stored snapshot or admin-edited payload, hiding secret rewards from non-admins."""
    if not isinstance(value, dict) or not value.get("adventure"):
        return value
    from accounts.permissions import is_club_admin

    connection = getattr(change, "connection", None)
    if connection is not None and is_club_admin(connection.user, change.club):
        return value
    return {**value, "adventure": project_adventure(value["adventure"])}
