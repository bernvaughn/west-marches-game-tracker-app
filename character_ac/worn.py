"""What a character wears for AC. Only held items count."""

from dataclasses import dataclass, field, replace

from core import request_memo
from ledger import services as ledger_services

from .models import CharacterAc, WornItem


@dataclass(frozen=True)
class Worn:
    """The worn state of a character.

    ``marks`` are all ``WornItem`` rows, held or not. ``armor_item`` and ``shield_item``
    are the held marked items. ``bonuses`` are held bonus items in mark order.
    """

    armor: bool = False
    shield: bool = False
    bonuses: tuple = ()
    method: str = CharacterAc.Method.HAND
    marks: tuple = ()
    armor_item: object = None
    shield_item: object = None
    held_ids: frozenset = field(default_factory=frozenset)

    def without_shield(self):
        """Return a copy with no shield."""
        return replace(self, shield=False, shield_item=None)

    def is_held(self, item_id):
        return item_id in self.held_ids


def _compute(character):
    if getattr(character, "pk", None) is None:
        return Worn()
    row = CharacterAc.objects.filter(character=character).first()
    method = row.method if row is not None else CharacterAc.Method.HAND
    marks = tuple(WornItem.objects.filter(character=character).select_related("item"))
    held = ledger_services.item_quantities(character)
    held_ids = frozenset(item_id for item_id, qty in held.items() if qty >= 1)
    armor_item = shield_item = None
    bonuses = []
    for mark in marks:
        if mark.item_id not in held_ids:
            continue
        if mark.role == "armor":
            armor_item = mark.item
        elif mark.role == "shield":
            shield_item = mark.item
        else:
            bonuses.append(mark.item)
    return Worn(
        armor=armor_item is not None,
        shield=shield_item is not None,
        bonuses=tuple(bonuses),
        method=method,
        marks=marks,
        armor_item=armor_item,
        shield_item=shield_item,
        held_ids=held_ids,
    )


def worn_state(character, *, build=None):
    """Return the ``Worn`` of a character. Memoised per request."""
    pk = getattr(character, "pk", None)
    if pk is None:
        return Worn()
    return request_memo.memo(("worn_state", pk), lambda: _compute(character))


def loader(character, state):
    """Return the worn state when the character works AC out, else None."""
    worn = worn_state(character, build=state)
    return worn if worn.method == CharacterAc.Method.WORKED else None
