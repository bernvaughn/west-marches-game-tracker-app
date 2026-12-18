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


class GateState(NamedTuple):
    state: str
    requirement: str


def gate_state(
    character: "Character",
    choice: "AdventureChoice",
    holdings: Mapping[int, int] | None = None,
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
        held_ids = [item_id for item_id, count in holdings.items() if count >= 1]
        met = Item.objects.filter(pk__in=held_ids, tags=choice.gate_tag_id).exists()
        requirement = f"Needs an item tagged {choice.gate_tag.name}"
    return GateState(OPEN if met else LOCKED, requirement)
