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
    raise NotImplementedError("ensure_slots is implemented in slice S3")


def pick_item_for_slot(slot: MagicStartingSlot, item, actor) -> MagicStartingSlot:
    """Pick a catalogue item for an open slot.

    Locks the slot row, checks state == open, item rarity matches slot rarity,
    item not retired, item.no_starting_equipment is False. Grants with one ledger
    entry (kind=award, note="Magic starting item").

    Owned by slice S3. S3 may change keyword args only by editing this file in its PR.
    """
    raise NotImplementedError("pick_item_for_slot is implemented in slice S3")


def request_item_for_slot(
    slot: MagicStartingSlot, name: str, description: str, actor
) -> MagicItemRequest:
    """Request a new magic item for an open slot.

    Enforces one pending request per slot. Creates the inbox message
    (Kind=MAGIC_ITEM_REQUEST).

    Owned by slice S4. S4 may change keyword args only by editing this file in its PR.
    """
    raise NotImplementedError("request_item_for_slot is implemented in slice S4")


def _grant_into_slot(slot: MagicStartingSlot, item, actor) -> MagicStartingSlot:
    """Grant an item into a magic starting slot.

    Locks the slot row, checks state == open, item rarity matches slot rarity,
    item not retired, item.no_starting_equipment is False. Grants with one ledger
    entry (kind=award, note="Magic starting item").

    Private helper used by decide_request. If S3 lands pick_item_for_slot first,
    swap to use that shared helper at merge.
    """
    from django.db import transaction

    from ledger.services import Line, record

    with transaction.atomic():
        slot = MagicStartingSlot.objects.select_for_update().get(pk=slot.pk)
        if slot.state != MagicStartingSlot.State.OPEN:
            raise SlotNotOpen("Slot is not open")
        if item.rarity != slot.rarity:
            raise ItemNotPickable("Item rarity does not match slot rarity")
        if item.retired:
            raise ItemNotPickable("Item is retired")
        if item.no_starting_equipment:
            raise ItemNotPickable("Item is flagged as not allowed for starting equipment")

        # Grant via ledger
        record(
            character=slot.character,
            kind="award",
            lines=[Line(item=item, quantity=1, coins=0)],
            note="Magic starting item",
            actor=actor,
            source_message=slot.request.message if slot.request_id else None,
        )

        # Update slot
        slot.state = MagicStartingSlot.State.PICKED
        slot.item = item
        slot.save(update_fields=["state", "item"])
    return slot


def decide_request(
    request: MagicItemRequest, actor, approve: bool, note: str = "", item=None
) -> MagicItemRequest:
    """Decide a pending magic item request.

    Approve: grants the provided item into the slot in one transaction (ledger kind
    award, note "Magic starting item"). Updates request status to approved.
    Decline: requires a note, sets status=declined, decision_note=note,
    reopens the slot (state=open).
    Stale check: refuses if request status != pending, slot.state != requested,
    or slot.request_id != request.pk. Raises StaleDecision.
    Club admin only: raises PermissionDenied if actor is not a club admin.
    Marks the linked inbox message handled.
    """
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.utils import timezone

    from accounts.models import Message
    from accounts.permissions import is_club_admin

    if not is_club_admin(actor, request.club):
        raise PermissionDenied("Only club admins can decide magic item requests")

    with transaction.atomic():
        # Lock the slot row
        slot = MagicStartingSlot.objects.select_for_update().get(pk=request.slot_id)

        # Re-read the request inside the transaction
        request = MagicItemRequest.objects.select_for_update().get(pk=request.pk)

        # Stale checks
        if request.status != MagicItemRequest.Status.PENDING:
            raise StaleDecision("Request is no longer pending")
        if slot.state != MagicStartingSlot.State.REQUESTED:
            raise StaleDecision("Slot is no longer in requested state")
        if slot.request_id != request.pk:
            raise StaleDecision("Slot is linked to a different request")

        if approve:
            if item is None:
                raise ValueError("Approving a magic item request requires an item")
            # Validate item belongs to the same club
            if item.club_id != request.club_id:
                raise ItemNotPickable("Item must belong to the same club")
            if item.rarity != slot.rarity:
                raise ItemNotPickable("Item rarity must match slot rarity")
            if item.retired:
                raise ItemNotPickable("Item is retired")
            if item.no_starting_equipment:
                raise ItemNotPickable("Item is flagged as not allowed for starting equipment")

            # Grant the item into the slot
            _grant_into_slot(slot, item, actor)

            # Update request
            request.status = MagicItemRequest.Status.APPROVED
            request.decided_by = actor
            request.decided_at = timezone.now()
            request.save(update_fields=["status", "decided_by", "decided_at"])
        else:
            # Decline
            note = note.strip()
            if not note:
                raise ValueError("Decline requires a decision note")

            request.status = MagicItemRequest.Status.DECLINED
            request.decided_by = actor
            request.decided_at = timezone.now()
            request.decision_note = note
            request.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])

            # Reopen the slot
            slot.state = MagicStartingSlot.State.OPEN
            slot.request = None
            slot.save(update_fields=["state", "request"])

        # Mark the inbox message handled
        if request.message_id:
            msg = Message.objects.get(pk=request.message_id)
            msg.status = Message.Status.HANDLED
            msg.save(update_fields=["status"])

    return request
