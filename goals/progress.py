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


def goal_needs(goal) -> list[Need]:
    """Coins, then items by name, then points. Coin and point rows show only when needed."""
    totals = GoalGift.objects.filter(goal=goal).aggregate(coins=Sum("coins"), points=Sum("points"))
    item_given = {
        row["item"]: row["total"]
        for row in GoalGiftItem.objects.filter(gift__goal=goal)
        .values("item")
        .annotate(total=Sum("quantity"))
    }
    needs = []
    if goal.coins_needed > 0:
        needs.append(_need("coins", "Coins", goal.coins_needed, totals["coins"] or 0))
    rows = GoalItemNeed.objects.filter(goal=goal).select_related("item").order_by("item__name")
    for row in rows:
        needs.append(
            _need("item", row.item.name, row.quantity, item_given.get(row.item_id, 0), row.item)
        )
    if goal.points_needed > 0:
        needs.append(_need("points", "Downtime points", goal.points_needed, totals["points"] or 0))
    return needs


def goal_percent(goal, needs=None) -> int:
    """Mean of each need's percent, each capped at 100 and rounded down."""
    needs = goal_needs(goal) if needs is None else needs
    if not needs:
        return 0
    return sum(min(100, n.given * 100 // n.needed) for n in needs) // len(needs)


def goal_is_full(goal, needs=None) -> bool:
    needs = goal_needs(goal) if needs is None else needs
    return bool(needs) and all(n.met for n in needs)


def goal_helpers(goal) -> list[Helper]:
    """One row per character that gave, ordered by that character's first gift."""
    gifts = (
        GoalGift.objects.filter(goal=goal)
        .values("character")
        .annotate(first=Min("id"), coins=Sum("coins"), points=Sum("points"))
        .order_by("first")
    )
    gifts = list(gifts)
    characters = Character.objects.in_bulk([g["character"] for g in gifts])
    items = {}
    rows = (
        GoalGiftItem.objects.filter(gift__goal=goal)
        .values("gift__character", "item", "item__name")
        .annotate(total=Sum("quantity"))
        .order_by("item__name", "item")
    )
    item_objs = {}
    for row in rows:
        items.setdefault(row["gift__character"], []).append((row["item"], row["total"]))
    if items:
        from items.models import Item

        item_objs = Item.objects.in_bulk({i for lst in items.values() for i, _ in lst})
    return [
        Helper(
            character=characters[g["character"]],
            coins=g["coins"] or 0,
            points=g["points"] or 0,
            items=[(item_objs[i], q) for i, q in items.get(g["character"], [])],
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
