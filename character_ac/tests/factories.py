"""Plain helpers for the AC tests. Not pytest fixtures."""

from items.models import Item
from ledger.services import Line, record

from ..models import CharacterAc, WornItem


def make_armor(club, name, base, dex, bonus=None):
    """Make an armor item, such as ``make_armor(club, "Chain mail", 16, "none")``."""
    return Item.objects.create(
        club=club, name=name, armor_base_ac=base, armor_dex=dex, ac_bonus=bonus
    )


def make_shield(club, name="Shield", bonus=2):
    """Make a shield: an item with an AC bonus and no base AC."""
    return Item.objects.create(club=club, name=name, ac_bonus=bonus)


def give(character, item, quantity=1):
    """Put copies of an item in the character's holdings."""
    record(character, "award", [Line(item=item, quantity=quantity)])


def mark(character, item, role, by=None):
    """Mark an item as worn for AC."""
    return WornItem.objects.create(character=character, item=item, role=role, by=by)


def set_method(character, method, by=None):
    """Set how the character's AC is worked out: ``hand`` or ``worked``."""
    row, _created = CharacterAc.objects.update_or_create(
        character=character, defaults={"method": method, "by": by}
    )
    return row
