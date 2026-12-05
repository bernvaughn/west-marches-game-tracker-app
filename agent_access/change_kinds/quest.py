"""Shared helpers for the quest change kinds.

Not a registered change kind itself. Holds the field list, date parsing,
validation, the active-quest name clash check, the quest lookup, and the
requirement/reward snapshot/replace functions used by create/update/retire.
"""

from datetime import date
from types import SimpleNamespace

from django.db import transaction
from django.utils import timezone

from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_NAME,
    MAX_INT,
)

from .base import ChangeInvalid, DiffRow
from .downtime_action import (
    _date_iso,
    _parse_date,
    validate_dates,
    validate_description,
    validate_name,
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
    Every error names the requirement index.
    """
    from items.models import Item

    if not isinstance(rows, list):
        raise ChangeInvalid(
            "Requirements must be a list.", errors={"requirements": "Requirements must be a list."}
        )

    cleaned = []
    item_ids = set()
    for index, row in enumerate(rows):
        prefix = f"requirements[{index}]"
        if not isinstance(row, dict):
            raise ChangeInvalid(
                f"{prefix} must be an object.", errors={prefix: f"{prefix} must be an object."}
            )

        # Accept item_id or item_ref (bundle feature); enforce exactly one
        item_id = row.get("item_id")
        item_ref = row.get("item_ref")
        has_id = item_id is not None
        has_ref = item_ref is not None
        if has_id and has_ref:
            raise ChangeInvalid(
                f"{prefix}: provide item_id or item_ref, not both.",
                errors={prefix: "Provide item_id or item_ref, not both."},
            )
        if not has_id and not has_ref:
            raise ChangeInvalid(
                f"{prefix}: item_id is required (item_ref only works inside a bundle).",
                errors={prefix: "item_id is required (item_ref only works inside a bundle)."},
            )
        if has_ref:
            raise ChangeInvalid(
                f"{prefix}: item_ref only works inside a bundle (propose_bundle). Use item_id.",
                errors={prefix: "item_ref only works inside a bundle (propose_bundle). Use item_id."},
            )

        # Check for unknown keys
        unknown = set(row.keys()) - {"item_id", "item_ref", "quantity"}
        if unknown:
            raise ChangeInvalid(
                f"{prefix}: unknown fields: {', '.join(sorted(unknown))}",
                errors={prefix: f"unknown fields: {', '.join(sorted(unknown))}"},
            )

        if isinstance(item_id, bool) or not isinstance(item_id, int):
            raise ChangeInvalid(
                f"{prefix}: item_id must be a whole number.",
                errors={prefix: "item_id must be a whole number."},
            )

        item = Item.objects.for_club(club).filter(pk=item_id).first()
        if item is None:
            raise ChangeInvalid(
                f"{prefix}: unknown item id {item_id}.",
                errors={prefix: f"Unknown item id {item_id}."},
            )
        if item.retired:
            raise ChangeInvalid(
                f"{prefix}: item id {item_id} is retired.",
                errors={prefix: f"Item id {item_id} is retired."},
            )

        quantity = row.get("quantity", 1)
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ChangeInvalid(
                f"{prefix}: quantity must be a whole number.",
                errors={prefix: "Quantity must be a whole number."},
            )
        if quantity < 1:
            raise ChangeInvalid(
                f"{prefix}: quantity must be at least 1.",
                errors={prefix: "Quantity must be at least 1."},
            )
        if quantity > MAX_INT:
            raise ChangeInvalid(
                f"{prefix}: quantity must be at most {MAX_INT}.",
                errors={prefix: f"Quantity must be at most {MAX_INT}."},
            )

        if item_id in item_ids:
            raise ChangeInvalid(
                f"{prefix}: duplicate item id {item_id} in requirements.",
                errors={prefix: f"Duplicate item id {item_id} in requirements."},
            )
        item_ids.add(item_id)

        cleaned.append({"item_id": item_id, "quantity": quantity})

    return cleaned


def validate_rewards(club, rows):
    """Validate and clean the rewards list.

    Returns a list of {"item_id" (optional), "quantity", "coins"}.
    Every error names the reward index.
    """
    from items.models import Item

    if not isinstance(rows, list):
        raise ChangeInvalid(
            "Rewards must be a list.", errors={"rewards": "Rewards must be a list."}
        )

    cleaned = []
    for index, row in enumerate(rows):
        prefix = f"rewards[{index}]"
        if not isinstance(row, dict):
            raise ChangeInvalid(
                f"{prefix} must be an object.", errors={prefix: f"{prefix} must be an object."}
            )

        # Accept item_id or item_ref (bundle feature); enforce exactly one if item present
        item_id = row.get("item_id")
        item_ref = row.get("item_ref")
        has_id = item_id is not None
        has_ref = item_ref is not None
        if has_id and has_ref:
            raise ChangeInvalid(
                f"{prefix}: provide item_id or item_ref, not both.",
                errors={prefix: "Provide item_id or item_ref, not both."},
            )
        if has_ref:
            raise ChangeInvalid(
                f"{prefix}: item_ref only works inside a bundle (propose_bundle). Use item_id.",
                errors={prefix: "item_ref only works inside a bundle (propose_bundle). Use item_id."},
            )

        coins = row.get("coins", 0)
        if isinstance(coins, bool) or not isinstance(coins, int):
            raise ChangeInvalid(
                f"{prefix}: coins must be a whole number.",
                errors={prefix: "Coins must be a whole number."},
            )
        if coins < 0:
            raise ChangeInvalid(
                f"{prefix}: coins must be at least 0.",
                errors={prefix: "Coins must be at least 0."},
            )
        if coins > MAX_INT:
            raise ChangeInvalid(
                f"{prefix}: coins must be at most {MAX_INT}.",
                errors={prefix: f"Coins must be at most {MAX_INT}."},
            )

        quantity = row.get("quantity", 0)
        if item_id is not None:
            if isinstance(item_id, bool) or not isinstance(item_id, int):
                raise ChangeInvalid(
                    f"{prefix}: item_id must be a whole number.",
                    errors={prefix: "item_id must be a whole number."},
                )

            item = Item.objects.for_club(club).filter(pk=item_id).first()
            if item is None:
                raise ChangeInvalid(
                    f"{prefix}: unknown item id {item_id}.",
                    errors={prefix: f"Unknown item id {item_id}."},
                )
            if item.retired:
                raise ChangeInvalid(
                    f"{prefix}: item id {item_id} is retired.",
                    errors={prefix: f"Item id {item_id} is retired."},
                )

            if isinstance(quantity, bool) or not isinstance(quantity, int):
                raise ChangeInvalid(
                    f"{prefix}: quantity must be a whole number.",
                    errors={prefix: "Quantity must be a whole number."},
                )
            if quantity < 1:
                raise ChangeInvalid(
                    f"{prefix}: quantity must be at least 1.",
                    errors={prefix: "Quantity must be at least 1."},
                )
            if quantity > MAX_INT:
                raise ChangeInvalid(
                    f"{prefix}: quantity must be at most {MAX_INT}.",
                    errors={prefix: f"Quantity must be at most {MAX_INT}."},
                )
        else:
            # No item: quantity must be 0, coins must be >= 1
            quantity = 0
            if coins < 1:
                raise ChangeInvalid(
                    f"{prefix}: a reward needs an item or coins >= 1.",
                    errors={prefix: "A reward needs an item or coins >= 1."},
                )

        cleaned.append({"item_id": item_id, "quantity": quantity, "coins": coins})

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
    """Diff rows for requirements, showing item name and quantity."""
    from items.models import Item

    before = list(before or [])
    after = list(after or [])

    item_ids = {r["item_id"] for r in before + after}
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}

    def _row_string(row):
        name = names.get(row["item_id"], f"item {row['item_id']}")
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
    """Diff rows for rewards, showing item name, quantity, and coins."""
    from items.models import Item
    from ledger.coins import format_coins

    before = list(before or [])
    after = list(after or [])

    item_ids = {r["item_id"] for r in before + after if r.get("item_id") is not None}
    names = {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}

    def _row_string(row):
        parts = []
        if row.get("item_id") is not None:
            name = names.get(row["item_id"], f"item {row['item_id']}")
            if row["quantity"]:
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
