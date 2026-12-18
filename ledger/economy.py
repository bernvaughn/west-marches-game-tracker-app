"""Weekly coin flows for the economy page (U602)."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Case, Exists, OuterRef, Sum, When
from django.utils import timezone

from downtime.models import DowntimeResult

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
