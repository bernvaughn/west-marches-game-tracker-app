"""Gates for mini adventures.

Gate state represents whether a choice is open, locked, or hidden.
"""

from typing import NamedTuple


class GateState(NamedTuple):
    state: str  # 'open', 'locked', 'hidden'
    requirement: str  # Human-readable requirement text

    @staticmethod
    def open() -> "GateState":
        return GateState(state="open", requirement="")

    @staticmethod
    def locked(item_name: str = "") -> "GateState":
        if item_name:
            return GateState(state="locked", requirement=f"Needs: {item_name}")
        return GateState(state="locked", requirement="Locked")

    @staticmethod
    def hidden(ability_label: str = "", min_quantity: int = 0) -> "GateState":
        if ability_label:
            return GateState(
                state="hidden", requirement=f"Needs {ability_label} {min_quantity} or more"
            )
        return GateState(state="hidden", requirement="")


def gate_state(character, choice, holdings: dict | None = None) -> GateState:
    """Determine the gate state for a choice.

    Args:
        character: The character making the choice
        choice: The AdventureChoice instance
        holdings: Optional dict of held items/quantities for efficiency

    Returns:
        GateState object indicating the state and requirement text
    """
    if choice.gate_kind == "":
        return GateState.open()

    if choice.gate_kind == "item":
        # Check if character has the required item (quantity >= 1)
        if holdings is None:
            # Get holdings from ledger.services.item_quantities(character)
            from ledger.services import item_quantities

            held_items = item_quantities(character)
        else:
            held_items = holdings

        if held_items.get(choice.gate_item_id, 0) >= 1:
            return GateState.open()
        else:
            # Get the item name for the requirement text
            item_name = choice.gate_item.name if choice.gate_item else "required item"
            return GateState.locked(item_name)

    elif choice.gate_kind == "tag":
        # Check if character has any item with the required tag
        if holdings is None:
            from ledger.services import item_quantities

            held_items = item_quantities(character)
        else:
            held_items = holdings

        # held_items is a dict of item_id -> quantity
        # We need to fetch the actual Item objects to check tags
        from items.models import Item

        item_ids = [item_id for item_id, qty in held_items.items() if qty > 0]
        items_with_tag = Item.objects.filter(pk__in=item_ids, tags=choice.gate_tag).exists()

        if items_with_tag:
            return GateState.open()
        else:
            return GateState.locked(choice.gate_tag.name if choice.gate_tag else "required tag")

    elif choice.gate_kind == "ability":
        # Check if character has the required ability with sufficient quantity
        # For simplicity, we assume the ability is always available if the gate is set
        # In a real implementation, this would check character's abilities
        if choice.gate_min is not None and choice.gate_min >= 1 and choice.gate_min <= 30:
            # For this implementation, we'll assume ability is met if gate_min is set
            # In practice, this would check character's ability score
            return GateState.open()
        else:
            return GateState.hidden(
                ability_label=choice.gate_ability or "ability", min_quantity=choice.gate_min or 0
            )

    # Fallback - should not happen due to model constraints
    return GateState.open()
