"""What a goal needs, what was given and who helped. Read-only helpers."""

from dataclasses import dataclass, field

from django.db.models import Min, Sum

from player_characters.models import Character

from .models import GoalGift, GoalGiftItem, GoalItemNeed


@dataclass(frozen=True)
class Need:
    kind: str  # "coins", "item" or "points"
    label: str
    needed: int
    given: int
    remaining: int
    met: bool
    item: object = None


@dataclass(frozen=True)
class Helper:
    character: Character
    coins: int
    points: int
    items: list = field(default_factory=list)  # (Item, quantity) by item name


def _need(kind, label, needed, given, item=None):
    return Need(kind, label, needed, given, max(needed - given, 0), given >= needed, item)


def goal_needs_many(goals) -> dict[int, list[Need]]:
    """Needs of each goal, in three queries however many goals there are.

    Each list is coins, then items by name, then points, as `goal_needs` gives.
    """
    goals = list(goals)
    if not goals:
        return {}
    totals = {
        row["goal"]: row
        for row in GoalGift.objects.filter(goal__in=goals)
        .values("goal")
        .annotate(coins=Sum("coins"), points=Sum("points"))
    }
    item_given = {
        (row["gift__goal"], row["item"]): row["total"]
        for row in GoalGiftItem.objects.filter(gift__goal__in=goals)
        .values("gift__goal", "item")
        .annotate(total=Sum("quantity"))
    }
    item_rows = {}
    for row in (
        GoalItemNeed.objects.filter(goal__in=goals).select_related("item").order_by("item__name")
    ):
        item_rows.setdefault(row.goal_id, []).append(row)
    result = {}
    for goal in goals:
        total = totals.get(goal.pk, {})
        needs = []
        if goal.coins_needed > 0:
            needs.append(_need("coins", "Coins", goal.coins_needed, total.get("coins") or 0))
        for row in item_rows.get(goal.pk, []):
            given = item_given.get((goal.pk, row.item_id), 0)
            needs.append(_need("item", row.item.name, row.quantity, given, row.item))
        if goal.points_needed > 0:
            needs.append(
                _need("points", "Downtime points", goal.points_needed, total.get("points") or 0)
            )
        result[goal.pk] = needs
    return result


def goal_needs(goal) -> list[Need]:
    """Coins, then items by name, then points. Coin and point rows show only when needed."""
    return goal_needs_many([goal])[goal.pk]


POINT_VALUE_CP = 1000
ITEM_FALLBACK_CP = 100


def need_unit_cp(need) -> int:
    """Copper value of one unit of a need: a coin 1, a point 10 gp, an item its cost or 1 gp."""
    if need.kind == "coins":
        return 1
    if need.kind == "points":
        return POINT_VALUE_CP
    return need.item.value_cp or ITEM_FALLBACK_CP


def built_share(needs, amount_of=None) -> tuple[int, int]:
    """(built, total) in copper. Each amount counts up to what the need asks for."""
    built = total = 0
    for need in needs:
        amount = need.given if amount_of is None else amount_of(need)
        unit = need_unit_cp(need)
        built += min(amount, need.needed) * unit
        total += need.needed * unit
    return built, total


def goal_percent(goal, needs=None) -> int:
    """Percent of the goal's copper value given, rounded down so it stays below 100 until full."""
    needs = goal_needs(goal) if needs is None else needs
    built, total = built_share(needs)
    return built * 100 // total if total else 0


def goal_is_full(goal, needs=None) -> bool:
    needs = goal_needs(goal) if needs is None else needs
    return bool(needs) and all(n.met for n in needs)


def goal_helpers(goal) -> list[Helper]:
    """One row per character that gave, ordered by that character's first gift."""
    gifts = list(
        GoalGift.objects.filter(goal=goal)
        .values("character")
        .annotate(first=Min("id"), coins=Sum("coins"), points=Sum("points"))
        .order_by("first")
    )
    characters = Character.objects.in_bulk([g["character"] for g in gifts])
    totals = {}
    objs = {}
    for row in GoalGiftItem.objects.filter(gift__goal=goal).select_related("item", "gift"):
        key = (row.gift.character_id, row.item_id)
        totals[key] = totals.get(key, 0) + row.quantity
        objs[row.item_id] = row.item
    items = {}
    for (character_id, item_id), total in sorted(
        totals.items(), key=lambda kv: (objs[kv[0][1]].name, kv[0][1])
    ):
        items.setdefault(character_id, []).append((objs[item_id], total))
    return [
        Helper(
            character=characters[g["character"]],
            coins=g["coins"] or 0,
            points=g["points"] or 0,
            items=items.get(g["character"], []),
        )
        for g in gifts
    ]


def need_key(need) -> tuple:
    """A stable key for a need across two reads of the same goal."""
    return (need.kind, need.item.pk if need.item else None)


def need_rows(needs, before=None) -> list[dict]:
    """Rows for the needs list: the need, its percent and the percent it had before."""
    before = before or {}
    return [
        {
            "need": n,
            "pct": min(100, n.given * 100 // n.needed),
            "from_pct": before.get(need_key(n)),
        }
        for n in needs
    ]
