"""Magic item rules. Only counted ledger lines count (see achievements.sources)."""

from achievements.sources import counted_lines
from items.rarity import MAGIC, Rarity
from ledger.models import LedgerLine

from . import Rule, register

RARE = [Rarity.RARE, Rarity.VERY_RARE, Rarity.LEGENDARY]
_TRIGGERS = (("ledger.LedgerLine", "entry.character"),)


def _first_gain(rarities):
    def earned_on(character):
        lines = LedgerLine.objects.filter(
            entry__club=character.club,
            entry__character=character,
            quantity__gt=0,
            item__rarity__in=rarities,
        )
        return (
            counted_lines(lines)
            .order_by("entry__date", "entry__pk")
            .values_list("entry__date", flat=True)
            .first()
        )

    return earned_on


register(
    Rule(
        key="items_first_magic",
        title="First magic item",
        description="Gained a magic item",
        group="items",
        order=1,
        earned_on=_first_gain(list(MAGIC)),
        triggers=_TRIGGERS,
    )
)
register(
    Rule(
        key="items_rare_find",
        title="Rare find",
        description="Gained a rare, very rare or legendary item",
        group="items",
        order=2,
        earned_on=_first_gain(RARE),
        triggers=_TRIGGERS,
    )
)
