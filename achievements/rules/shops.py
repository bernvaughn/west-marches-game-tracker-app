"""Shop rules."""

from django.db.models import Min

from achievements.sources import counted_entries
from ledger.models import LedgerEntry
from shops.models import Shop

from . import Rule, club_today, register


def _every_shop(character):
    club = character.club
    needed = set(
        Shop.objects.filter(
            club=club, rotations__club=club, rotations__open_date__lte=club_today(club)
        ).values_list("pk", flat=True)
    )
    if len(needed) < 2:
        return None
    trades = counted_entries(
        LedgerEntry.objects.filter(
            club=club,
            character=character,
            kind__in=[LedgerEntry.Kind.PURCHASE, LedgerEntry.Kind.SALE],
            shop_id__in=needed,
        )
    )
    firsts = dict(trades.values_list("shop_id").annotate(first=Min("date")))
    if not needed <= firsts.keys():
        return None
    return max(firsts[pk] for pk in needed)


register(
    Rule(
        key="shops_every_shop",
        title="Known in every shop",
        description="Bought or sold at every shop that has opened",
        group="shops",
        order=1,
        earned_on=_every_shop,
        triggers=(("ledger.LedgerEntry", "character"),),
    )
)
