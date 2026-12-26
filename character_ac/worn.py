"""What a character wears for AC. Only held items count."""

from dataclasses import dataclass, field, replace

from django.db.models import Sum

from core import request_memo
from ledger import services as ledger_services
from ledger.models import LedgerLine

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

    @property
    def heavy_armor(self):
        """True when the held armor has no Dexterity bonus (a blank rule is not heavy)."""
        return self.armor_item is not None and self.armor_item.armor_dex == "none"

    def without_shield(self):
        """Return a copy with no shield."""
        return replace(self, shield=False, shield_item=None)

    def is_held(self, item_id):
        return item_id in self.held_ids


def _compute(character):
    if getattr(character, "pk", None) is None:
        return Worn()
    row = CharacterAc.objects.filter(character=character).first()
    marks = tuple(WornItem.objects.filter(character=character).select_related("item"))
    return _assemble(row, marks, ledger_services.item_quantities(character))


def _assemble(row, marks, held):
    method = row.method if row is not None else CharacterAc.Method.HAND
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


def works_out(character, state):
    """Return True when the sheet works AC out: worked method, or a blank hand AC."""
    if getattr(character, "pk", None) is None:
        return False
    return state.method == CharacterAc.Method.WORKED or character.armor_class is None


def loader(character, state):
    """Return the worn state when the character works AC out, else None."""
    worn = worn_state(character, build=state)
    return worn if works_out(character, worn) else None


def preload_worn(characters):
    """Seed the request memo with the worn state of many characters in three queries.

    Does nothing outside a request memo. Each seeded state equals ``_compute``.
    """
    if not request_memo.is_active():
        return
    chars = [c for c in characters if c.pk is not None]
    if not chars:
        return
    rows = {r.character_id: r for r in CharacterAc.objects.filter(character__in=chars)}
    marks = {}
    for mark in WornItem.objects.filter(character__in=chars).select_related("item"):
        marks.setdefault(mark.character_id, []).append(mark)
    totals = {}
    lines = (
        LedgerLine.objects.filter(entry__character__in=chars, item__isnull=False)
        .values("entry__character_id", "item_id")
        .annotate(total=Sum("quantity"))
    )
    for line in lines:
        if line["total"]:
            totals.setdefault(line["entry__character_id"], {})[line["item_id"]] = line["total"]
    for character in chars:
        held = totals.get(character.pk, {})
        request_memo.memo(("item_quantities", character.pk), lambda held=held: held)
        state = _assemble(rows.get(character.pk), tuple(marks.get(character.pk, ())), held)
        request_memo.memo(("worn_state", character.pk), lambda state=state: state)
