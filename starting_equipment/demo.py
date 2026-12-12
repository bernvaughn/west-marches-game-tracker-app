"""Demo seeding for starting_equipment: MagicItemStartingOption, magic
starting slots, and pending requests."""

from accounts.models import Membership, Message
from items.models import Item
from items.rarity import Rarity
from player_characters.models import Character

from .magic import ensure_slots, request_item_for_slot
from .models import (
    MagicItemRequest,
    MagicItemStartingOption,
    MagicStartingSlot,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)


def seed(club):
    """Add a magic item option and a pending starting equipment request for the demo."""
    # Get the active template (seeded by seed_starting_equipment --force)
    template = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()
    if template is None:
        return

    # The Moonstone amulet comes from the shops demo seeder. The request needs it.
    moonstone = Item.objects.filter(club=club, name="Moonstone amulet").first()
    if moonstone is None:
        return
    MagicItemStartingOption.objects.get_or_create(
        template=template,
        item=moonstone,
        defaults={"max_per_character": 1, "notes": "Level 5+ only"},
    )

    # Create a pending StartingEquipmentRequest for Tilda (unclaimed starting equipment)
    tilda = Character.objects.filter(club=club, name="Tilda Brightwater").first()
    if tilda is None or tilda.owner is None:
        return

    # Check if a pending request for Tilda already exists
    if StartingEquipmentRequest.objects.filter(
        club=club,
        character=tilda,
        status=StartingEquipmentRequest.Status.PENDING,
    ).exists():
        return

    note = "Would like this for my first adventure."
    request = StartingEquipmentRequest.objects.create(
        club=club,
        character=tilda,
        item=moonstone,
        quantity=1,
        note=note,
        status=StartingEquipmentRequest.Status.PENDING,
    )

    # Linked inbox message. The sender is the requesting player's membership.
    msg = Message.objects.create(
        club=club,
        sender=tilda.owner,
        character=tilda,
        body=f"{tilda.name} requests 1x {moonstone.name} as starting equipment. Note: {note}",
        kind=Message.Kind.STARTING_REQUEST,
    )
    request.message = msg
    request.save(update_fields=["message"])

    _seed_magic_slots(club)


def _seed_magic_slots(club):
    """Magic starting slots for Aria and Wren, plus a pending request on Aria's
    uncommon slot.

    Aria (level 5) gets one common and one uncommon slot. Wren (level 2) gets
    one common slot. On Aria's uncommon slot, if it is open and has no pending
    request, a new magic item is requested so the admin decision screen and the
    sheet claim state have something to show. The common slots stay open so the
    pick flow shows.

    Idempotent: ensure_slots never duplicates slots, and the request is only
    created when the uncommon slot is open and request-free.
    """
    template = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()
    if template is None:
        return

    aria = Character.objects.filter(club=club, name="Aria Windrunner").first()
    wren = Character.objects.filter(club=club, name="Wren Thistledown").first()
    alice = Membership.objects.filter(club=club, user__email="alice@example.com").first()
    if aria is None or wren is None or alice is None:
        return

    aria_slots = ensure_slots(aria, template)
    ensure_slots(wren, template)

    uncommon = [
        slot
        for slot in aria_slots
        if slot.rarity == Rarity.UNCOMMON and slot.state == MagicStartingSlot.State.OPEN
    ]
    if (
        uncommon
        and not uncommon[0].requests.filter(status=MagicItemRequest.Status.PENDING).exists()
    ):
        request_item_for_slot(
            uncommon[0],
            "Cloak of the Wandering Star",
            "A cloak that lets its wearer wander unseen by moonlight.",
            actor=alice.user,
        )
