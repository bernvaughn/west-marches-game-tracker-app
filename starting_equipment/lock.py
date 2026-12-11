"""Inventory lock helpers: starting_items_done, open_step."""

from starting_equipment.magic import active_template, magic_claim_done
from starting_equipment.services import would_grant


def starting_items_done(character) -> bool:
    """
    Return True when the character's starting items step is fully done.

    Order (cheap first):
    1. Admin mark done (starting_items_marked_done_at set)
    2. Regular claim done (starting_equipment_claimed) or nothing to grant
    3. Magic claim done (magic_claim_done)

    The admin mark overrides both claims; it does not rewrite them.
    """
    if character is None:
        return True

    # Admin mark overrides both claims
    if character.starting_items_marked_done_at:
        return True

    # Regular claim: either already claimed, or template would grant nothing
    regular_done = character.starting_equipment_claimed or not would_grant(
        character, active_template(character.club)
    )

    # Magic claim
    magic_done = magic_claim_done(character)

    return regular_done and magic_done


def open_step(character) -> str | None:
    """
    Return which starting step is open for the character.

    Returns:
        "regular" - regular starting equipment claim is open
        "magic" - magic starting items step is open
        None - both steps are done (or character is None)
    """
    if character is None:
        return None

    # Admin mark overrides both
    if character.starting_items_marked_done_at:
        return None

    # Regular step open?
    template = active_template(character.club)
    regular_claimed = character.starting_equipment_claimed
    regular_would_grant = would_grant(character, template)

    if not regular_claimed and regular_would_grant:
        return "regular"

    # Magic step open?
    if not magic_claim_done(character):
        return "magic"

    return None
