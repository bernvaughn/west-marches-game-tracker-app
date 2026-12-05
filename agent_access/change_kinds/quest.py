"""Shared helpers for the quest change kinds.

Not a registered change kind itself. Holds the field list, date parsing,
validation, the active-quest name clash check, the quest lookup, and the
requirement/reward snapshot/replace functions used by create/update/retire.
"""

from django.db import transaction
from django.utils import timezone

from agent_access.mcp.limits import (
    MAX_INT,
)

from .base import ChangeInvalid, DiffRow
from .downtime_action import (
    _date_iso,
)

FIELDS = [
    "name",
    "description",
    "start_date",
    "end_date",
    "max_completions",
    "max_per_character",
]


def quest_fields(quest) -> dict:
    """Read a Quest's proposal fields as JSON-safe values."""
    return {
        "name": quest.name,
        "description": quest.description,
        "start_date": _date_iso(quest.start_date),
        "end_date": _date_iso(quest.end_date),
        "max_completions": quest.max_completions,
        "max_per_character": quest.max_per_character,
    }


def find_quest(club, name):
    """Return the quest in the club with this name (case-insensitive), or None."""
    from quests.models import Quest

    return Quest.objects.for_club(club).filter(name__iexact=name).first()


def open_name_clash(club, name):
    """Return the open quest in the club with this name (case-insensitive).

    A quest is "open" if it has no end_date or its end_date is today or later.
    Ended quests (end_date < today) do not block a new quest with the same name.
    """
    from django.db.models import Q

    from quests.models import Quest

    today = timezone.localdate()
    return (
        Quest.objects.for_club(club)
        .filter(name__iexact=name)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .first()
    )


def validate_limits(max_completions, max_per_character):
    """Validate completion limits: blank or >= 1."""
    for field_name, value in [
        ("max_completions", max_completions),
        ("max_per_character", max_per_character),
    ]:
        if value is None or value == "":
            continue
        try:
            value = int(value)
        except (TypeError, ValueError) as err:
            raise ChangeInvalid(
                f"{field_name} must be a whole number.",
                errors={field_name: f"{field_name} must be a whole number."},
            ) from err
        if value < 1:
            raise ChangeInvalid(
                f"{field_name} must be at least 1.",
                errors={field_name: f"{field_name} must be at least 1."},
            )
    return (
        int(max_completions) if max_completions not in (None, "") else None,
        int(max_per_character) if max_per_character not in (None, "") else None,
    )


def requirements_snapshot(quest):
    """Return the quest's requirements as JSON-safe rows, ordered by id."""
    return [
        {"item_id": r.item_id, "quantity": r.quantity}
        for r in quest.requirements.select_related("item").order_by("id")
    ]


def rewards_snapshot(quest):
    """Return the quest's rewards as JSON-safe rows, ordered by id."""
    return [
        {"item_id": r.item_id, "quantity": r.quantity, "coins": r.coins}
        for r in quest.rewards.select_related("item").order_by("id")
    ]


def full_snapshot(quest):
    """Return a full snapshot of the quest, its requirements, and its rewards."""
    return quest_fields(quest) | {
        "requirements": requirements_snapshot(quest),
        "rewards": rewards_snapshot(quest),
    }


def validate_requirements(club, rows):
    """Validate and clean the requirements list.

    Returns a list of {"item_id", "quantity"}.
    Collects all errors (one per bad row) and raises once with errors dict.
    """
    from items.models import Item

    errors = {}
    cleaned = []
    item_ids = set()

    if not isinstance(rows, list):
        errors["requirements"] = "Requirements must be a list."
    else:
        for index, row in enumerate(rows):
            prefix = f"requirements[{index}]"
            if not isinstance(row, dict):
                errors[prefix] = f"{prefix} must be an object."
                continue

            # Accept item_id or item_ref (bundle feature); enforce exactly one
            item_id = row.get("item_id")
            item_ref = row.get("item_ref")
            has_id = item_id is not None
            has_ref = item_ref is not None
            if has_id and has_ref:
                errors[prefix] = "Provide item_id or item_ref, not both."
                continue
            if not has_id and not has_ref:
                errors[prefix] = "item_id is required (item_ref only works inside a bundle)."
                continue
            if has_ref:
                errors[prefix] = (
                    "item_ref only works inside a bundle (propose_bundle). Use item_id."
                )
                continue

            # Check for unknown keys
            unknown = set(row.keys()) - {"item_id", "item_ref", "quantity"}
            if unknown:
                errors[prefix] = f"unknown fields: {', '.join(sorted(unknown))}"
                continue

            if isinstance(item_id, bool) or not isinstance(item_id, int):
                errors[prefix] = "item_id must be a whole number."
                continue

            item = Item.objects.for_club(club).filter(pk=item_id).first()
            if item is None:
                errors[prefix] = f"Unknown item id {item_id}."
                continue
            if item.retired:
                errors[prefix] = f"Item id {item_id} is retired."
                continue

            quantity = row.get("quantity", 1)
            if isinstance(quantity, bool) or not isinstance(quantity, int):
                errors[prefix] = "Quantity must be a whole number."
                continue
            if quantity < 1:
                errors[prefix] = "Quantity must be at least 1."
                continue
            if quantity > MAX_INT:
                errors[prefix] = f"Quantity must be at most {MAX_INT}."
                continue

            if item_id in item_ids:
                errors[prefix] = f"Duplicate item id {item_id} in requirements."
                continue
            item_ids.add(item_id)

            cleaned.append({"item_id": item_id, "quantity": quantity})

    if errors:
        raise ChangeInvalid("Requirements validation failed", errors=errors)
    return cleaned


def validate_rewards(club, rows):
    """Validate and clean the rewards list.

    Returns a list of {"item_id" (optional), "quantity", "coins"}.
    Collects all errors (one per bad row) and raises once with errors dict.
    """
    from items.models import Item

    errors = {}
    cleaned = []

    if not isinstance(rows, list):
        errors["rewards"] = "Rewards must be a list."
    else:
        for index, row in enumerate(rows):
            prefix = f"rewards[{index}]"
            if not isinstance(row, dict):
                errors[prefix] = f"{prefix} must be an object."
                continue

            # Accept item_id or item_ref (bundle feature); enforce exactly one if item present
            item_id = row.get("item_id")
            item_ref = row.get("item_ref")
            has_id = item_id is not None
            has_ref = item_ref is not None
            if has_id and has_ref:
                errors[prefix] = "Provide item_id or item_ref, not both."
                continue
            if has_ref:
                errors[prefix] = (
                    "item_ref only works inside a bundle (propose_bundle). Use item_id."
                )
                continue

            coins = row.get("coins", 0)
            if isinstance(coins, bool) or not isinstance(coins, int):
                errors[prefix] = "Coins must be a whole number."
                continue
            if coins < 0:
                errors[prefix] = "Coins must be at least 0."
                continue
            if coins > MAX_INT:
                errors[prefix] = f"Coins must be at most {MAX_INT}."
                continue

            quantity = row.get("quantity", 0)
            if item_id is not None:
                if isinstance(item_id, bool) or not isinstance(item_id, int):
                    errors[prefix] = "item_id must be a whole number."
                    continue

                item = Item.objects.for_club(club).filter(pk=item_id).first()
                if item is None:
                    errors[prefix] = f"Unknown item id {item_id}."
                    continue
                if item.retired:
                    errors[prefix] = f"Item id {item_id} is retired."
                    continue

                if isinstance(quantity, bool) or not isinstance(quantity, int):
                    errors[prefix] = "Quantity must be a whole number."
                    continue
                if quantity < 1:
                    errors[prefix] = "Quantity must be at least 1."
                    continue
                if quantity > MAX_INT:
                    errors[prefix] = f"Quantity must be at most {MAX_INT}."
                    continue
            else:
                # No item: quantity must be 0, coins must be >= 1
                quantity = 0
                if coins < 1:
                    errors[prefix] = "A reward needs an item or coins >= 1."
                    continue

            cleaned.append({"item_id": item_id, "quantity": quantity, "coins": coins})

    if errors:
        raise ChangeInvalid("Rewards validation failed", errors=errors)
    return cleaned


def replace_requirements(quest, rows):
    """Replace the quest's requirements with the given rows.

    Re-checks that every item id exists in the club and is not retired;
    raises ChangeInvalid otherwise.
    """
    from items.models import Item
    from quests.models import QuestRequirement

    rows = list(rows or [])
    item_ids = {row["item_id"] for row in rows}
    item_rows = Item.objects.for_club(quest.club).in_bulk(item_ids) if item_ids else {}

    with transaction.atomic():
        quest.requirements.all().delete()
        for row in rows:
            item_obj = item_rows.get(row["item_id"])
            if item_obj is None or item_obj.retired:
                raise ChangeInvalid(f"Unknown item id {row['item_id']}.")
            QuestRequirement.objects.create(quest=quest, item=item_obj, quantity=row["quantity"])


def replace_rewards(quest, rows):
    """Replace the quest's rewards with the given rows.

    Re-checks that every item id exists in the club and is not retired;
    raises ChangeInvalid otherwise.
    """
    from items.models import Item
    from quests.models import QuestReward

    rows = list(rows or [])
    item_ids = {row["item_id"] for row in rows if row.get("item_id") is not None}
    item_rows = Item.objects.for_club(quest.club).in_bulk(item_ids) if item_ids else {}

    with transaction.atomic():
        quest.rewards.all().delete()
        for row in rows:
            item_obj = None
            if row.get("item_id") is not None:
                item_obj = item_rows.get(row["item_id"])
                if item_obj is None or item_obj.retired:
                    raise ChangeInvalid(f"Unknown item id {row['item_id']}.")
            QuestReward.objects.create(
                quest=quest,
                item=item_obj,
                quantity=row["quantity"],
                coins=row["coins"],
            )


def requirement_diff_rows(club, before, after):
    """Diff rows for requirements, showing item name and quantity.
    Tolerates item_ref (bundle) by showing the ref.
    """
    from items.models import Item

    before = list(before or [])
    after = list(after or [])

    item_ids = {r.get("item_id") for r in before + after if r.get("item_id") is not None}
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}

    def _row_string(row):
        item_id = row.get("item_id")
        item_ref = row.get("item_ref")
        if item_ref:
            name = f"{item_ref} (in this bundle)"
        else:
            name = names.get(item_id, f"item {item_id}") if item_id else "—"
        return f"{row['quantity']} x {name}"

    if not after:
        return [
            DiffRow(
                label="Requirements",
                before=_row_string(before[0]) if before else "—",
                after="None yet. Players cannot start this quest until it has requirements.",
            )
        ]

    rows = []
    for index in range(max(len(before), len(after))):
        label = f"Requirement {index + 1}"
        if index >= len(before):
            rows.append(
                DiffRow(
                    label=label,
                    before="—",
                    after=_row_string(after[index]),
                )
            )
        elif index >= len(after):
            rows.append(
                DiffRow(
                    label=label,
                    before=_row_string(before[index]),
                    after="—",
                )
            )
        else:
            b_string = _row_string(before[index])
            a_string = _row_string(after[index])
            if b_string != a_string:
                rows.append(DiffRow(label=label, before=b_string, after=a_string))
    return rows


def reward_diff_rows(club, before, after):
    """Diff rows for rewards, showing item name, quantity, and coins.
    Tolerates item_ref (bundle) by showing the ref.
    """
    from items.models import Item
    from ledger.coins import format_coins

    before = list(before or [])
    after = list(after or [])

    item_ids = {r.get("item_id") for r in before + after if r.get("item_id") is not None}
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}

    def _row_string(row):
        parts = []
        item_id = row.get("item_id")
        item_ref = row.get("item_ref")
        if item_ref:
            name = f"{item_ref} (in this bundle)"
        else:
            name = names.get(item_id, f"item {item_id}") if item_id else None
        if name and row.get("quantity", 0):
            parts.append(f"{row['quantity']} x {name}")
        if row.get("coins", 0):
            parts.append(f"{format_coins(row['coins'])} ({row['coins']} cp)")
        return ", ".join(parts) if parts else "—"

    if not after:
        return [
            DiffRow(
                label="Rewards",
                before=_row_string(before[0]) if before else "—",
                after="None yet. Players cannot complete this quest until it has rewards.",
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
                    after=_row_string(after[index]),
                )
            )
        elif index >= len(after):
            rows.append(
                DiffRow(
                    label=label,
                    before=_row_string(before[index]),
                    after="—",
                )
            )
        else:
            b_string = _row_string(before[index])
            a_string = _row_string(after[index])
            if b_string != a_string:
                rows.append(DiffRow(label=label, before=b_string, after=a_string))
    return rows
