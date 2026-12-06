"""Tests for magic starting item picking: pick_item_for_slot behaviour."""

import pytest
from django.utils import timezone

from ledger.models import LedgerEntry
from player_characters.models import Character
from starting_equipment.magic import (
    ItemNotPickable,
    SlotNotOpen,
    ensure_slots,
    magic_step_open,
    pick_item_for_slot,
)
from starting_equipment.models import MagicStartingSlot

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Success: one LedgerEntry, slot becomes picked
# ---------------------------------------------------------------------------


def test_pick_success_makes_one_ledger_entry(
    club, character_level_5, magic_template, make_magic_item
):
    """Picking an item creates one award ledger entry and marks slot picked."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item = make_magic_item(name="Potion of Healing", rarity="common")

    picked_slot = pick_item_for_slot(slot, item, character_level_5.owner.user)

    assert picked_slot.state == "picked"
    assert picked_slot.item == item

    entries = LedgerEntry.objects.filter(character=character_level_5, kind="award")
    assert entries.count() == 1
    entry = entries.first()
    assert entry.note == "Magic starting item"
    lines = list(entry.lines.all())
    assert len(lines) == 1
    assert lines[0].item == item
    assert lines[0].quantity == 1
    assert lines[0].coins == 0


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------


def test_pick_wrong_rarity_refused(club, character_level_5, magic_template, make_magic_item):
    """Item with wrong rarity is refused."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]  # common rarity
    item = make_magic_item(name="Rare Item", rarity="rare")

    with pytest.raises(ItemNotPickable):
        pick_item_for_slot(slot, item, character_level_5.owner.user)


def test_pick_retired_item_refused(club, character_level_5, magic_template, make_magic_item):
    """Retired item is refused."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item = make_magic_item(name="Retired Item", rarity="common", retired=True)

    with pytest.raises(ItemNotPickable):
        pick_item_for_slot(slot, item, character_level_5.owner.user)


def test_pick_flagged_item_refused(club, character_level_5, magic_template, make_magic_item):
    """Item with no_starting_equipment flag is refused."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item = make_magic_item(name="Flagged Item", rarity="common", no_starting_equipment=True)

    with pytest.raises(ItemNotPickable):
        pick_item_for_slot(slot, item, character_level_5.owner.user)


def test_pick_other_club_item_refused(
    club, other_club, character_level_5, magic_template, make_magic_item
):
    """Item from another club is refused."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item = make_magic_item(club=other_club, name="Foreign Item", rarity="common")

    with pytest.raises(ItemNotPickable):
        pick_item_for_slot(slot, item, character_level_5.owner.user)


def test_pick_filled_slot_refused(club, character_level_5, magic_template, make_magic_item):
    """Already-picked slot refuses another pick."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item1 = make_magic_item(name="First Item", rarity="common")
    pick_item_for_slot(slot, item1, character_level_5.owner.user)

    item2 = make_magic_item(name="Second Item", rarity="common")
    with pytest.raises(SlotNotOpen):
        pick_item_for_slot(slot, item2, character_level_5.owner.user)


# ---------------------------------------------------------------------------
# Double submit: row lock prevents duplicate grant
# ---------------------------------------------------------------------------


def test_double_submit_grants_once(club, character_level_5, magic_template, make_magic_item):
    """Two concurrent picks on the same slot: only one succeeds."""
    slots = ensure_slots(character_level_5, magic_template)
    slot = slots[0]
    item = make_magic_item(name="Item", rarity="common")

    # Load two stale slot instances (simulating concurrent requests)
    slot_a = MagicStartingSlot.objects.get(pk=slot.pk)
    slot_b = MagicStartingSlot.objects.get(pk=slot.pk)

    # First pick succeeds
    pick_item_for_slot(slot_a, item, character_level_5.owner.user)

    # Second pick raises SlotNotOpen because slot is now picked
    with pytest.raises(SlotNotOpen):
        pick_item_for_slot(slot_b, item, character_level_5.owner.user)

    # Exactly one ledger entry exists
    entries = LedgerEntry.objects.filter(
        character=character_level_5, kind="award", note="Magic starting item"
    )
    assert entries.count() == 1


# ---------------------------------------------------------------------------
# Dead character cannot open step
# ---------------------------------------------------------------------------


def test_dead_character_step_closed(club, magic_template, player):
    """Dead character cannot open the magic step."""
    owner = club.memberships.get(user=player)
    dead_char = Character.objects.create(
        club=club,
        owner=owner,
        name="Dead Fighter",
        char_class="Fighter",
        level=5,
        died_on=timezone.localdate(),
    )
    ensure_slots(dead_char, magic_template)
    assert not magic_step_open(dead_char, magic_template)
