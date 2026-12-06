"""Magic starting items: DMG table, entitlement lookup, claim status, and exceptions.

This module contains the shared contract for magic starting items (stories U188, U189, U194).
Slices S3, S4, S5 implement the stubs below.
"""

from items.rarity import Rarity
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemRequest,
    MagicStartingSlot,
    StartingEquipmentTemplate,
)

MAGIC = [Rarity.COMMON, Rarity.UNCOMMON, Rarity.RARE, Rarity.VERY_RARE, Rarity.LEGENDARY]


# DMG 2024 Magic Item Table: (min_level, max_level, rarity, count)
# Only common, uncommon, rare, very_rare are used. Legendary is not offered by the form.
DMG_MAGIC_TABLE = (
    (2, 4, Rarity.COMMON, 1),
    (5, 10, Rarity.COMMON, 1),
    (5, 10, Rarity.UNCOMMON, 1),
    (11, 16, Rarity.COMMON, 2),
    (11, 16, Rarity.UNCOMMON, 3),
    (11, 16, Rarity.RARE, 1),
    (17, 20, Rarity.COMMON, 2),
    (17, 20, Rarity.UNCOMMON, 4),
    (17, 20, Rarity.RARE, 3),
    (17, 20, Rarity.VERY_RARE, 1),
)


def entitlement_for_level(template: StartingEquipmentTemplate | None, level: int) -> dict[str, int]:
    """Return {rarity: count} for the given template and character level.

    Level 1 or no template gives {}. Rows with min_level <= level <= max_level
    add their counts per rarity. Keys are in MAGIC order (common first), no zero values.
    """
    if template is None or level < 2:
        return {}

    rows = MagicEntitlement.objects.filter(
        template=template, min_level__lte=level, max_level__gte=level
    )
    if not rows.exists():
        return {}

    totals: dict[str, int] = {}
    for r in rows:
        totals[r.rarity] = totals.get(r.rarity, 0) + r.count

    # Return in rarity order, skipping zeros
    return {r: totals[r] for r in MAGIC if r in totals and totals[r] > 0}


def active_template(club) -> StartingEquipmentTemplate | None:
    """Return the active starting equipment template for a club, or None."""
    return StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()


def magic_claim_done(character) -> bool:
    """Return True when the magic starting step is done for this character.

    - If the character has any MagicStartingSlot, the step is done when NO slot is open.
      Slots are fixed once made; a later table edit never reopens a done step.
    - If the character has no slots, the step is done when the entitlement table
      gives nothing at the character's level (or no active template).
    """
    slots = MagicStartingSlot.objects.filter(character=character)
    if slots.exists():
        return not slots.filter(state=MagicStartingSlot.State.OPEN).exists()

    template = active_template(character.club)
    entitlement = entitlement_for_level(template, character.level)
    return not entitlement


class MagicStartingError(Exception):
    """Base exception for magic starting item operations."""


class SlotNotOpen(MagicStartingError):
    """Raised when an operation requires an open slot but it is not open."""


class ItemNotPickable(MagicStartingError):
    """Raised when an item cannot be picked for a slot (wrong rarity, retired, flagged, etc.)."""


class RequestPending(MagicStartingError):
    """Raised when a slot already has a pending request."""


class StaleDecision(MagicStartingError):
    """Raised when a decision arrives but the slot is no longer in the expected state."""


# --- Stubs for slices S3, S4, S5 ------------------------------------------------


def ensure_slots(character, template: StartingEquipmentTemplate) -> list[MagicStartingSlot]:
    """Create magic starting slots for a character from the template's entitlement.

    Called once when the character opens the magic step. Uses a row lock on the
    character to avoid duplicate slot creation. Never changes slots that already exist.

    Owned by slice S3. S3 may change keyword args only by editing this file in its PR.
    """
    from django.db import transaction

    from player_characters.models import Character

    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        # If slots already exist, return them unchanged
        existing = list(locked.magic_slots.all())
        if existing:
            return existing

        # Get entitlement for the character's current level
        entitlement = entitlement_for_level(template, locked.level or 1)
        if not entitlement:
            return []

        # Create one slot per count for each rarity
        slots = []
        for rarity, count in entitlement.items():
            for position in range(1, count + 1):
                slot = MagicStartingSlot.objects.create(
                    character=locked,
                    rarity=rarity,
                    position=position,
                    state=MagicStartingSlot.State.OPEN,
                )
                slots.append(slot)
        return slots


def pick_item_for_slot(slot: MagicStartingSlot, item, actor) -> MagicStartingSlot:
    """Pick a catalogue item for an open slot.

    Locks the slot row, checks state == open, item rarity matches slot rarity,
    item not retired, item.no_starting_equipment is False. Grants with one ledger
    entry (kind=award, note="Magic starting item").

    Owned by slice S3. S3 may change keyword args only by editing this file in its PR.
    """
    from django.db import transaction

    from ledger.models import LedgerEntry, LedgerLine
    from ledger.services import record as ledger_record

    with transaction.atomic():
        # Re-read the slot with a row lock
        locked_slot = MagicStartingSlot.objects.select_for_update().get(pk=slot.pk)

        # Check slot is open
        if locked_slot.state != MagicStartingSlot.State.OPEN:
            raise SlotNotOpen("Slot is not open.")

        # Check item is from the same club
        if item.club_id != locked_slot.character.club_id:
            raise ItemNotPickable("Item belongs to a different club.")

        # Check rarity matches
        if item.rarity != locked_slot.rarity:
            msg = f"Item rarity ({item.rarity}) does not match slot rarity ({locked_slot.rarity})."
            raise ItemNotPickable(msg)

        # Check item is not retired
        if item.retired:
            raise ItemNotPickable("Item is retired.")

        # Check item is not flagged as no_starting_equipment
        if item.no_starting_equipment:
            raise ItemNotPickable("Item is not allowed as starting equipment.")

        # Grant the item via ledger
        ledger_record(
            character=locked_slot.character,
            kind=LedgerEntry.Kind.AWARD,
            lines=[LedgerLine(item=item, quantity=1, coins=0)],
            note="Magic starting item",
            actor=actor,
        )

        # Update slot
        locked_slot.state = MagicStartingSlot.State.PICKED
        locked_slot.item = item
        locked_slot.save(update_fields=["state", "item"])

    return locked_slot


def magic_step_open(character, template: StartingEquipmentTemplate | None) -> bool:
    """Return True when the magic starting step should be open for this character.

    Open when:
    - starting_equipment_claimed is True, OR
    - the regular claim has nothing to grant (would_grant is False)
    - AND the character can act (life.can_act is True)

    This is a pure check; the view handles redirects and flashes.
    """
    from player_characters import life
    from starting_equipment.services import would_grant

    if not life.can_act(character):
        return False

    if character.starting_equipment_claimed:
        return True

    # Regular claim grants nothing -> magic step is open
    return not would_grant(character, template)


def pickable_items(club, membership, rarity: str, query: str = "") -> list:
    """Return items of the given rarity that are pickable for starting equipment.

    Filters: not retired, no_starting_equipment=False, matching rarity.
    Uses the shared search_items with the new allowed_as_starting flag.
    """
    from items.picker import search_items

    return search_items(
        club=club,
        membership=membership,
        query=query,
        include_retired=False,
        limit=None,  # Get all matching items
        deep=False,
        allowed_as_starting=True,
        rarity=rarity,
    )


def request_item_for_slot(
    slot: MagicStartingSlot, name: str, description: str, actor
) -> MagicItemRequest:
    """Request a new magic item for an open slot.

    Enforces one pending request per slot. Creates the inbox message
    (Kind=MAGIC_ITEM_REQUEST).

    Owned by slice S4. S4 may change keyword args only by editing this file in its PR.
    """
    raise NotImplementedError("request_item_for_slot is implemented in slice S4")


def decide_request(
    request: MagicItemRequest, actor, approve: bool, note: str = ""
) -> MagicItemRequest:
    """Decide a pending magic item request.

    Approve: creates the new item, grants it into the slot, updates request status,
    sends decision message. Decline: sets status=declined, decision_note=note,
    reopens the slot (state=open). Stale check: refuses if slot is already filled.

    Owned by slice S5. S5 may change keyword args only by editing this file in its PR.
    """
    raise NotImplementedError("decide_request is implemented in slice S5")
