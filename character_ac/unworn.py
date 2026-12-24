"""Held armour and shields that a character does not wear, for the "not wearing it" notice."""

from dataclasses import dataclass

from django.db.models import Q, Sum

from items.models import Item
from ledger.models import LedgerLine

from . import worn as worn_module
from .models import UnwornGearDismissal


@dataclass(frozen=True)
class UnwornGear:
    """The held armour and shield to suggest. Either may be None."""

    armor: Item | None = None
    shield: Item | None = None

    @property
    def items(self):
        return tuple(item for item in (self.armor, self.shield) if item is not None)

    def __bool__(self):
        return bool(self.items)


def _is_shield(item):
    return (
        item.armor_base_ac is None and item.ac_bonus is not None and "shield" in item.name.lower()
    )


def _held_candidate_ids(character):
    """Return the ids of held armour and shields, read through the ledger.

    The sheet loads the item rows itself. This read leaves them alone, so most sheets
    load no item for the notice.
    """
    lines = LedgerLine.objects.filter(entry__character=character, item__isnull=False).filter(
        Q(item__armor_base_ac__isnull=False)
        | Q(
            item__armor_base_ac__isnull=True,
            item__ac_bonus__isnull=False,
            item__name__icontains="shield",
        )
    )
    totals = lines.values("item_id").annotate(total=Sum("quantity"))
    return [row["item_id"] for row in totals if row["total"] and row["total"] > 0]


def _candidates():
    """Return the items that can be suggested: armour, or something named shield."""
    return Item.objects.filter(armor_base_ac__isnull=False) | Item.objects.filter(
        armor_base_ac__isnull=True, ac_bonus__isnull=False, name__icontains="shield"
    )


def _pick(state, items_by_id, dismissed_ids):
    armor = shield = None
    marked_ids = {mark.item_id for mark in state.marks}
    armors, shields = [], []
    for item_id in state.held_ids:
        item = items_by_id.get(item_id)
        if item is None or item_id in dismissed_ids:
            continue
        if item.armor_base_ac is not None:
            armors.append(item)
        elif _is_shield(item) and item_id not in marked_ids:
            shields.append(item)
    if state.armor_item is None and armors:
        armor = min(armors, key=lambda i: (-i.armor_base_ac, i.name, i.pk))
    if state.shield_item is None and shields:
        shield = min(shields, key=lambda i: (-i.ac_bonus, i.name, i.pk))
    return UnwornGear(armor=armor, shield=shield)


def unworn_gear(character, worn=None):
    """Return the held armour and shield that are not worn and not dismissed."""
    state = worn if worn is not None else worn_module.worn_state(character)
    if not worn_module.works_out(character, state) or not state.held_ids:
        return UnwornGear()
    candidate_ids = _held_candidate_ids(character)
    if not candidate_ids:
        return UnwornGear()
    items_by_id = {i.pk: i for i in Item.objects.filter(pk__in=candidate_ids)}
    dismissed = set(
        UnwornGearDismissal.objects.filter(character=character).values_list("item_id", flat=True)
    )
    return _pick(state, items_by_id, dismissed)


def unworn_for(characters):
    """Return ``{character pk: UnwornGear}`` for many characters in a few queries."""
    characters = [c for c in characters if c.pk is not None]
    worn_module.preload_worn(characters)
    states = {c.pk: worn_module.worn_state(c) for c in characters}
    held = set()
    for character in characters:
        if worn_module.works_out(character, states[character.pk]):
            held |= states[character.pk].held_ids
    items_by_id = {i.pk: i for i in _candidates().filter(pk__in=held)} if held else {}
    dismissed = {}
    if items_by_id:
        for char_id, item_id in UnwornGearDismissal.objects.filter(
            character__in=characters
        ).values_list("character_id", "item_id"):
            dismissed.setdefault(char_id, set()).add(item_id)
    result = {}
    for character in characters:
        state = states[character.pk]
        if not worn_module.works_out(character, state):
            result[character.pk] = UnwornGear()
        else:
            result[character.pk] = _pick(state, items_by_id, dismissed.get(character.pk, set()))
    return result


def dismiss(character, items, by):
    """Stop asking about these items for this character."""
    for item in items:
        UnwornGearDismissal.objects.get_or_create(
            character=character, item=item, defaults={"by": by}
        )


def notice_text(gear):
    """Return the one-line notice for ``gear``."""
    if gear.armor and gear.shield:
        return f"You have {gear.armor.name} but are not wearing it or your {gear.shield.name}."
    if gear.armor:
        return f"You have {gear.armor.name} but are not wearing armour."
    if gear.shield:
        return f"You have {gear.shield.name} but are not wearing it."
    return ""


def wear_label(gear):
    """Return the dashboard label."""
    names = " and ".join(item.name for item in gear.items)
    return f"Wear your {names}"
