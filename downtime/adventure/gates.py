"""Evaluate choice requirements against the character's current sheet."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, NamedTuple

from character_build import numbers
from items.models import Item
from ledger.services import item_quantities

if TYPE_CHECKING:
    from downtime.models import AdventureChoice
    from player_characters.models import Character

OPEN = "open"
LOCKED = "locked"
HIDDEN = "hidden"


def tag_item_phrase(tag_name: str) -> str:
    """Plain words for an item with this tag: "a metal item", "an iron item"."""
    article = "an" if tag_name[:1].lower() in "aeiou" else "a"
    return f"{article} {tag_name} item"


class GateState(NamedTuple):
    state: str
    requirement: str


def held_tag_ids(holdings: Mapping[int, int]) -> set[int]:
    """Return the pks of every tag on an item that `holdings` has at least one of."""
    held_ids = [item_id for item_id, count in holdings.items() if count >= 1]
    through = Item.tags.through
    return set(through.objects.filter(item_id__in=held_ids).values_list("itemtag_id", flat=True))


def gate_state(
    character: "Character",
    choice: "AdventureChoice",
    holdings: Mapping[int, int] | None = None,
    *,
    held_tag_ids: set[int] | None = None,
) -> GateState:
    if not choice.gate_kind:
        return GateState(OPEN, "")
    if choice.gate_kind == "ability":
        score = numbers.ability_scores(character)[choice.gate_ability]
        requirement = f"Needs {choice.get_gate_ability_display()} {choice.gate_min} or more"
        state = OPEN if score is not None and score >= choice.gate_min else HIDDEN
        return GateState(state, requirement)

    if holdings is None:
        holdings = item_quantities(character)
    if choice.gate_kind == "item":
        met = holdings.get(choice.gate_item_id, 0) >= 1
        requirement = f"Needs: {choice.gate_item.name}"
    else:
        if held_tag_ids is None:
            held_ids = [item_id for item_id, count in holdings.items() if count >= 1]
            met = Item.objects.filter(pk__in=held_ids, tags=choice.gate_tag_id).exists()
        else:
            met = choice.gate_tag_id in held_tag_ids
        requirement = f"Needs {tag_item_phrase(choice.gate_tag.name)}"
    return GateState(OPEN if met else LOCKED, requirement)
