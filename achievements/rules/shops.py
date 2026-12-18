"""Shop rules."""

from django.db.models import Exists, Min, OuterRef

from achievements.sources import counted_entries
from ledger.models import LedgerEntry
from shops.models import Shop

from . import Rule, club_today, register


def _needed_shops(club):
    return set(
        Shop.objects.filter(
            club=club, rotations__club=club, rotations__open_date__lte=club_today(club)
        ).values_list("pk", flat=True)
    )


def _first_trades(character, needed):
    club = character.club
    trades = counted_entries(
        LedgerEntry.objects.filter(
            club=club,
            character=character,
            kind__in=[LedgerEntry.Kind.PURCHASE, LedgerEntry.Kind.SALE],
            shop_id__in=needed,
        )
    )
    return dict(trades.values_list("shop_id").annotate(first=Min("date")))


def _every_shop(character):
    needed = _needed_shops(character.club)
    if len(needed) < 2:
        return None
    firsts = _first_trades(character, needed)
    if not needed <= firsts.keys():
        return None
    return max(firsts[pk] for pk in needed)


def _progress(character):
    club = character.club
    trades = counted_entries(
        LedgerEntry.objects.filter(
            club=club,
            character=character,
            kind__in=[LedgerEntry.Kind.PURCHASE, LedgerEntry.Kind.SALE],
            shop_id=OuterRef("pk"),
        )
    )
    traded = list(
        Shop.objects.filter(
            club=club, rotations__club=club, rotations__open_date__lte=club_today(club)
        )
        .annotate(traded=Exists(trades))
        .distinct()
        .values_list("pk", "traded")
    )
    if len(traded) < 2:
        return None
    return sum(1 for _pk, done in traded if done), len(traded)


register(
    Rule(
        key="shops_every_shop",
        title="Known in every shop",
        description="Bought or sold at every shop that has opened",
        group="shops",
        order=1,
        earned_on=_every_shop,
        progress=_progress,
        triggers=(("ledger.LedgerEntry", "character"),),
    )
)
