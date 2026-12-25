"""Magic starting items: DMG table, entitlement lookup, claim status, and exceptions.

This module contains the shared contract for magic starting items (stories U188, U189, U194).
Slices S3, S4, S5 implement the stubs below.
"""

from django.db import IntegrityError, transaction

from accounts.models import Membership, Message
from agent_access.mcp.limits import MAX_DESCRIPTION, MAX_NAME
from core.request_memo import request_memo
from items.enchanting import EnchantingError, eligible_bases, get_or_create_generated_item
from items.magic_types import MagicType
from items.models import Enchantment, Item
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
    if template is None or level is None or level < 2:
        return {}

    return dict(_entitlement_items(template.pk, level))


@request_memo(lambda template_pk, level: ("_entitlement_items", template_pk, level))
def _entitlement_items(template_pk: int, level: int) -> tuple:
    """Return ((rarity, count), ...) in MAGIC order, skipping zeros."""
    totals: dict[str, int] = {}
    for r in MagicEntitlement.objects.filter(
        template_id=template_pk, min_level__lte=level, max_level__gte=level
    ):
        totals[r.rarity] = totals.get(r.rarity, 0) + r.count
    return tuple((r, totals[r]) for r in MAGIC if r in totals and totals[r] > 0)


@request_memo(lambda club: ("active_template", getattr(club, "pk", club)))
def active_template(club) -> StartingEquipmentTemplate | None:
    """Return the active starting equipment template for a club, or None."""
    return StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()


def starting_level_of(character):
    """Return the level the character was made at, or its level before a play level-up."""
    starting = getattr(character, "starting_level", None)
    return starting if starting is not None else character.level


@request_memo(
    lambda character: (
        "magic_claim_done",
        character.pk,
        character.club_id,
        character.level,
        character.starting_level,
    )
)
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

    template = active_template(character.club_id)
    entitlement = entitlement_for_level(template, starting_level_of(character))
    return not entitlement


class MagicStartingError(Exception):
    """Base exception for magic starting item operations."""


class SlotNotOpen(MagicStartingError):
    """Raised when an operation requires an open slot but it is not open."""


class ItemNotPickable(MagicStartingError):
    """Raised when an item cannot be picked for a slot (wrong rarity, retired, flagged, etc.)."""


PENDING_MESSAGE = "You already asked for an item for this slot. Wait for a club admin to answer it."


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
        existing = list(locked.magic_slots.select_related("request").all())
        if existing:
            return existing

        # Get entitlement for the level the character was made at
        entitlement = entitlement_for_level(template, starting_level_of(locked) or 1)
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

    # Exclude generated items whose enchantment is retired or flagged as no_starting_equipment.
    # Generated items have base_item set and enchantment on the item itself (not on base_item).
    items = (
        search_items(
            club=club,
            membership=membership,
            query=query,
            include_retired=False,
            limit=None,  # Get all matching items
            deep=False,
            allowed_as_starting=True,
            rarity=rarity,
        )
        .select_related("enchantment")
        .prefetch_related("tags")
    )
    # Filter out generated items with flagged enchantments
    filtered_items = [
        item
        for item in items
        if not (
            item.base_item_id
            and (item.enchantment.no_starting_equipment or item.enchantment.retired)
        )
    ]
    return filtered_items


def pickable_enchantments(club, rarity) -> list:
    """Queryset of the enchantments that may be applied to bases of the given rarity.

    Active (not retired), no_starting_equipment=False, rarity matches.
    Ordered by name pattern.
    """
    qs = Enchantment.objects.for_club(club).filter(retired=False)
    if rarity:
        qs = qs.filter(rarity=rarity)
    qs = qs.filter(no_starting_equipment=False)
    return qs.order_by("name_pattern")


def pickable_bases(club, enchantment, query="") -> list:
    """Queryset of base items eligible for the given enchantment.

    Filtered by no_starting_equipment=False and ordered by name.
    Limited to 30 items (same as picker view).
    """
    qs = eligible_bases(club, enchantment)
    if query:
        qs = qs.filter(name__icontains=query)
    qs = qs.filter(no_starting_equipment=False)
    return qs.order_by("name")[:30]


class InvalidRequestText(MagicStartingError):
    """Raised when the request name or description is empty or over the limit.

    Carries a field->message dict so the view can re-render the modal with errors.
    """

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__(str(errors))


def request_item_for_slot(
    slot: MagicStartingSlot, name: str, description: str, actor, magic_type: str = ""
) -> MagicItemRequest:
    """Request a new magic item for an open slot.

    Enforces one pending request per slot. Creates the inbox message
    (Kind=MAGIC_ITEM_REQUEST). Owned by slice S4.
    magic_type is optional; a value outside MagicType is stored as "".
    """
    name = name.strip()
    if magic_type not in MagicType.values:
        magic_type = ""
    description = description.strip()

    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Name is required."
    elif len(name) > MAX_NAME:
        errors["name"] = f"Name must be at most {MAX_NAME} characters."
    if not description:
        errors["description"] = "Description is required."
    elif len(description) > MAX_DESCRIPTION:
        errors["description"] = f"Description must be at most {MAX_DESCRIPTION} characters."
    if errors:
        raise InvalidRequestText(errors)

    try:
        with transaction.atomic():
            locked_slot = MagicStartingSlot.objects.select_for_update().get(pk=slot.pk)

            # One pending request per slot
            if locked_slot.requests.filter(status=MagicItemRequest.Status.PENDING).exists():
                raise RequestPending(PENDING_MESSAGE)

            if locked_slot.state != MagicStartingSlot.State.OPEN:
                raise SlotNotOpen("Slot is not open.")

            # Resolve the sender membership for the inbox message
            membership = Membership.objects.get(user=actor, club=locked_slot.character.club)

            # Create the request
            request_obj = MagicItemRequest.objects.create(
                club=locked_slot.character.club,
                character=locked_slot.character,
                slot=locked_slot,
                name=name,
                description=description,
                magic_type=magic_type,
                status=MagicItemRequest.Status.PENDING,
            )

            # Create the inbox message and link it
            rarity_label = locked_slot.get_rarity_display()
            body = f"{locked_slot.character.name} requests a new {rarity_label} magic item: {name}"
            msg = Message.objects.create(
                club=locked_slot.character.club,
                sender=membership,
                character=locked_slot.character,
                body=body,
                kind=Message.Kind.MAGIC_ITEM_REQUEST,
            )
            request_obj.message = msg
            request_obj.save(update_fields=["message"])

            # Update slot state
            locked_slot.state = MagicStartingSlot.State.REQUESTED
            locked_slot.request = request_obj
            locked_slot.save(update_fields=["state", "request"])

        return request_obj
    except IntegrityError:
        raise RequestPending(PENDING_MESSAGE) from None


def _enchanted_item_for_slot(slot: MagicStartingSlot, base, enchantment, choice) -> Item:
    """Validate that an enchantment can be applied to a base for a slot.

    Runs inside the caller's transaction. Performs all checks:
    1. Club match
    2. Rarity match (enchantment to slot, not base)
    3. Enchantment not retired
    4. Enchantment not flagged as no_starting_equipment
    5. Base not retired
    6. Base not flagged as no_starting_equipment
    7. Eligibility check via get_or_create_generated_item

    Raises ItemNotPickable with appropriate message if any check fails.
    """
    # 1. Club check
    if base.club_id != enchantment.club_id:
        raise ItemNotPickable("The base item and the enchantment belong to different clubs.")

    # 2. Rarity check - enchantment rarity must match slot rarity
    if enchantment.rarity != slot.rarity:
        raise ItemNotPickable("Enchantment rarity does not match slot rarity.")

    # 3. Retired enchantment check
    if enchantment.retired:
        raise ItemNotPickable("Enchantment is retired.")

    # 4. Not allowed as starting equipment check
    if enchantment.no_starting_equipment:
        raise ItemNotPickable("Enchantment is not allowed as starting equipment.")

    # 5. Base retired check
    if base.retired:
        raise ItemNotPickable("Base item is retired.")

    # 6. Base no_starting_equipment check
    if base.no_starting_equipment:
        raise ItemNotPickable("Base item is flagged as not allowed for starting equipment.")

    # 7. Eligibility check - this will raise EnchantingError if not eligible
    try:
        get_or_create_generated_item(
            base, enchantment, choice=choice, actor=slot.character.owner.user
        )
    except EnchantingError as exc:
        raise ItemNotPickable(str(exc)) from None


def _commit_grant(slot: MagicStartingSlot, item, actor, source_message=None) -> MagicStartingSlot:
    """Commit the grant: write ledger entry and update slot state.

    Extracts the shared ledger writing logic from _grant_into_slot.
    source_message is typically the inbox message for admin grants.
    """
    from django.db import transaction

    from ledger.services import Line, record

    with transaction.atomic():
        slot = MagicStartingSlot.objects.select_for_update().get(pk=slot.pk)
        if slot.state not in (
            MagicStartingSlot.State.OPEN,
            MagicStartingSlot.State.REQUESTED,
        ):
            raise SlotNotOpen("Slot is not open or requested")

        # Grant via ledger
        record(
            character=slot.character,
            kind="award",
            lines=[Line(item=item, quantity=1, coins=0)],
            note="Magic starting item",
            actor=actor,
            source_message=source_message,
        )

        # Update slot
        slot.state = MagicStartingSlot.State.PICKED
        slot.item = item
        slot.save(update_fields=["state", "item"])
    return slot


def pick_enchanted_for_slot(
    slot: MagicStartingSlot,
    base: Item,
    enchantment: Enchantment,
    choice: str,
    actor,
) -> MagicStartingSlot:
    """Pick a base plus enchantment for a magic starting slot.

    In one transaction:
    - Locks the slot row
    - Checks slot is open
    - Validates base and enchantment through _enchanted_item_for_slot
    - Creates/gets the generated item
    - Writes one ledger entry with note "Magic starting item"
    - Sets slot state to PICKED and item
    Returns the slot.

    Used by magic_pick view and admin approve flow.
    """
    from django.db import transaction

    with transaction.atomic():
        # Lock the slot row before validation to prevent race conditions
        locked_slot = MagicStartingSlot.objects.select_for_update().get(pk=slot.pk)

        # Player picks only allow open slots
        if locked_slot.state != MagicStartingSlot.State.OPEN:
            raise SlotNotOpen("Slot is not open.")

        # Validate the base and enchantment combination
        _enchanted_item_for_slot(locked_slot, base, enchantment, choice)

        # Get or create the generated item
        generated_item = get_or_create_generated_item(base, enchantment, choice=choice, actor=actor)

        # Commit the grant
        locked_slot = _commit_grant(
            locked_slot,
            generated_item,
            actor,
            source_message=locked_slot.request.message if locked_slot.request_id else None,
        )

        return locked_slot


def decide_request(
    request: MagicItemRequest,
    actor,
    approve: bool,
    note: str = "",
    item=None,
    base=None,
    enchantment=None,
    choice: str = "",
    personal_item: bool = False,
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
    personal_item=True allows an item flagged no_starting_equipment: it is made
    for this character only. Club, rarity and retired checks still apply.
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

        if approve:
            # Exactly one of item or base+enchantment must be given
            if item is not None and base is not None:
                raise ValueError("Provide either item or base+enchantment, not both")
            if item is None and base is None:
                raise ValueError(
                    "Approving a magic item request requires an item or base+enchantment"
                )

        # Stale checks
        if request.status != MagicItemRequest.Status.PENDING:
            raise StaleDecision("Request is no longer pending")
        if slot.state != MagicStartingSlot.State.REQUESTED:
            raise StaleDecision("Slot is no longer in requested state")
        if slot.request_id != request.pk:
            raise StaleDecision("Slot is linked to a different request")

        if approve:
            if base is not None:
                # Base plus enchantment grant
                if enchantment is None:
                    raise ValueError("Base requires an enchantment")
                # Validate base+enchantment via shared check
                _enchanted_item_for_slot(slot, base, enchantment, choice)
                # Get or create the generated item
                generated_item = get_or_create_generated_item(
                    base, enchantment, choice=choice, actor=actor
                )
                # Grant the generated item into the slot
                _commit_grant(slot, generated_item, actor)
            else:
                # Regular item grant
                if item.club_id != request.club_id:
                    raise ItemNotPickable("Item must belong to the same club")
                # Validate item rarity matches slot rarity
                if item.rarity != slot.rarity:
                    raise ItemNotPickable("Item rarity does not match slot rarity")
                # Validate item is not retired
                if item.retired:
                    raise ItemNotPickable("Item is retired")
                # Validate item is not flagged as no_starting_equipment
                if item.no_starting_equipment and not personal_item:
                    raise ItemNotPickable("Item is flagged as not allowed for starting equipment")

                # Grant the item into the slot
                _commit_grant(slot, item, actor)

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
            slot.save(update_fields=["state"])

        # Mark the inbox message handled
        if request.message_id:
            msg = Message.objects.get(pk=request.message_id)
            msg.status = Message.Status.HANDLED
            msg.save(update_fields=["status"])

    return request
