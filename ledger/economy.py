"""Weekly coin flows for the economy page (U602)."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from django.db.models import Case, Exists, OuterRef, Sum, When
from django.utils import timezone

from downtime.models import DowntimeResult
from items.models import Item
from player_characters.models import Character, CharacterLevelChange

from .models import LedgerEntry, LedgerLine

RANGES = (4, 12, 26, 52)
DEFAULT_WEEKS = 12

SOURCES = (
    ("downtime", "Downtime"),
    ("awards", "Awards"),
    ("quests", "Quests"),
    ("purchases", "Shop purchases"),
    ("sales", "Sales"),
    ("player_shop", "Player shop"),
    ("opened", "Containers opened"),
    ("enchanting", "Enchanting"),
    ("goals", "Club goals"),
    ("corrections", "Corrections"),
)
LABELS = dict(SOURCES)

_KIND_SOURCE = {
    "award": "awards",
    "quest_reward": "quests",
    "quest_turn_in": "quests",
    "purchase": "purchases",
    "sale": "sales",
    "player_shop": "player_shop",
    "opened": "opened",
    "enchanted": "enchanting",
    "disenchanted": "enchanting",
    "goal_gift": "goals",
    "adjustment": "corrections",
    "consumed": "corrections",
}


def source_for(kind, has_downtime=False):
    if kind == "award" and has_downtime:
        return "downtime"
    return _KIND_SOURCE.get(kind, "corrections")


@dataclass
class SourceRow:
    key: str
    label: str
    coins_in: int = 0
    coins_out: int = 0

    @property
    def net(self):
        return self.coins_in - self.coins_out


@dataclass
class Week:
    start: object
    end: object
    coins_in: int = 0
    coins_out: int = 0
    sources: list = field(default_factory=list)

    @property
    def net(self):
        return self.coins_in - self.coins_out


@dataclass
class Flows:
    weeks: list
    totals: list
    coins_in: int
    coins_out: int

    @property
    def net(self):
        return self.coins_in - self.coins_out


def _source_of_row(row):
    kind = row["entry__kind"]
    if kind == LedgerEntry.Kind.REVERSAL:
        reversed_kind = row["entry__reverses__kind"]
        if reversed_kind is None or reversed_kind == LedgerEntry.Kind.REVERSAL:
            return "corrections"
        return source_for(reversed_kind, row["rdt"])
    return source_for(kind, row["dt"])


def weekly_flows(club, weeks=DEFAULT_WEEKS, today=None):
    """Coins in and out per ISO week and source, newest week first."""
    today = today or timezone.localdate()
    monday = today - timedelta(days=today.weekday())
    first = monday - timedelta(days=(weeks - 1) * 7)
    last = monday + timedelta(days=6)

    rows = (
        LedgerLine.objects.filter(entry__club=club, entry__date__range=(first, last))
        .exclude(coins=0)
        .values("entry__date", "entry__kind", "entry__reverses__kind")
        .annotate(
            dt=Exists(DowntimeResult.objects.filter(ledger_entry=OuterRef("entry"))),
            rdt=Exists(DowntimeResult.objects.filter(ledger_entry=OuterRef("entry__reverses"))),
            sum_in=Sum(Case(When(coins__gt=0, then="coins"), default=0)),
            sum_out=Sum(Case(When(coins__lt=0, then="coins"), default=0)),
        )
        .order_by()
    )
    cells = defaultdict(lambda: [0, 0])
    for row in rows:
        date = row["entry__date"]
        week_start = date - timedelta(days=date.weekday())
        cell = cells[(week_start, _source_of_row(row))]
        cell[0] += row["sum_in"] or 0
        cell[1] -= row["sum_out"] or 0

    totals = {key: SourceRow(key, label) for key, label in SOURCES}
    result = []
    for i in range(weeks):
        start = monday - timedelta(days=i * 7)
        week = Week(start=start, end=start + timedelta(days=6))
        for key, label in SOURCES:
            coins_in, coins_out = cells.get((start, key), (0, 0))
            if not (coins_in or coins_out):
                continue
            week.sources.append(SourceRow(key, label, coins_in, coins_out))
            week.coins_in += coins_in
            week.coins_out += coins_out
            totals[key].coins_in += coins_in
            totals[key].coins_out += coins_out
        result.append(week)
    return Flows(
        weeks=result,
        totals=list(totals.values()),
        coins_in=sum(w.coins_in for w in result),
        coins_out=sum(w.coins_out for w in result),
    )


MAX_SNAPSHOTS = 6


def snapshot_dates(weeks, today):
    """Up to six week-end dates, oldest first. The newest is capped at today."""
    monday = today - timedelta(days=today.weekday())
    n = min(MAX_SNAPSHOTS, weeks)
    dates = []
    for k in range(n):
        offset = 0 if n == 1 else (k * (weeks - 1) + (n - 1) // 2) // (n - 1)
        dates.append(min(monday - timedelta(days=7 * offset) + timedelta(days=6), today))
    return sorted(set(dates))


@dataclass
class WealthCell:
    count: int
    avg_cp: int

    @property
    def gp_text(self):
        return f"{self.avg_cp // 100:,} gp"


@dataclass
class WealthRow:
    level: int
    cells: list


@dataclass
class WealthTable:
    dates: list
    rows: list


def _level_at(changes, end, current):
    """Level from the last change before `end`; before the first change, its total_before."""
    if not changes:
        return current
    last = None
    for at, _before, after in changes:
        if at < end:
            last = after if after is not None else last
        else:
            break
    if last is not None:
        return last
    first_before = changes[0][1]
    if changes[0][0] >= end and first_before is not None:
        return first_before
    return current


def wealth_by_level(club, dates):
    """Average coins plus held item value per level on each date (U603)."""
    characters = list(
        Character.objects.filter(club=club).values_list(
            "pk", "level", "created", "died_on", "archived_at"
        )
    )
    history = defaultdict(list)
    for cid, at, before, after in (
        CharacterLevelChange.objects.filter(character__club=club)
        .order_by("character_id", "at", "id")
        .values_list("character_id", "at", "total_before", "total_after")
    ):
        history[cid].append((at, before, after))

    # per date: {level: [count, total_cp_without_items]} and held (level, item, qty)
    counts = []
    held = []
    item_ids = set()
    for d in dates:
        start = timezone.make_aware(datetime.combine(d, time.min))
        end = start + timedelta(days=1)
        alive = {}
        for pk, level, created, died_on, archived_at in characters:
            if created >= end or (died_on is not None and died_on < d):
                continue
            if archived_at is not None and archived_at < start:
                continue
            lvl = _level_at(history.get(pk, []), end, level)
            if lvl is None:
                continue
            alive[pk] = lvl
        coins = defaultdict(int)
        items = defaultdict(list)
        groups = (
            LedgerLine.objects.filter(entry__club=club, entry__date__lte=d)
            .values("entry__character_id", "item_id")
            .annotate(coins=Sum("coins"), qty=Sum("quantity"))
            .order_by()
        )
        for g in groups:
            cid = g["entry__character_id"]
            if cid not in alive:
                continue
            coins[cid] += g["coins"] or 0
            if g["item_id"] is not None and (g["qty"] or 0) > 0:
                items[cid].append((g["item_id"], g["qty"]))
                item_ids.add(g["item_id"])
        counts.append(alive)
        held.append((coins, items))

    values = {
        pk: (cp, units or 1)
        for pk, cp, units in Item.objects.filter(club=club, pk__in=item_ids).values_list(
            "pk", "value_cp", "value_units"
        )
    }

    per_date = []
    levels = set()
    for alive, (coins, items) in zip(counts, held, strict=True):
        agg = defaultdict(lambda: [0, 0])
        for cid, lvl in alive.items():
            total = coins.get(cid, 0)
            for item_id, qty in items.get(cid, ()):
                cp, units = values.get(item_id, (0, 1))
                total += cp * qty // units
            agg[lvl][0] += 1
            agg[lvl][1] += total
        shown = {lvl: WealthCell(n, t // n) for lvl, (n, t) in agg.items() if n >= 2}
        levels.update(shown)
        per_date.append(shown)
    rows = [WealthRow(lvl, [shown.get(lvl) for shown in per_date]) for lvl in sorted(levels)]
    return WealthTable(dates=list(dates), rows=rows)
