"""Tests for the inventory lock contract."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from player_characters.life import (
    InventoryLocked,
    LifeError,
    act_block_reason,
    buy_block_reason,
    can_act,
    can_buy,
    can_sell,
    inventory_lock_reason,
    inventory_lock_url,
    require_can_act,
    require_can_buy,
    require_can_sell,
    sell_block_reason,
)
from starting_equipment.models import MagicStartingSlot
from starting_equipment.services import claim_starting_equipment

pytestmark = pytest.mark.story("U195-U196")


# --- inventory_lock_reason: unlocked cases ---


def test_inventory_lock_reason_none():
    """None character returns empty lock reason."""
    assert inventory_lock_reason(None) == ""


def test_inventory_lock_reason_no_template(character):
    """No template: nothing to claim, not locked."""
    assert inventory_lock_reason(character) == ""


def test_inventory_lock_reason_claimed(character):
    """Regular claim done: not locked."""
    character.starting_equipment_claimed = True
    character.save()
    assert inventory_lock_reason(character) == ""


def test_inventory_lock_reason_no_matching_entry(character, club, player):
    """Template exists but no matching class entry: nothing to grant, not locked."""
    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=club, name="Other", is_active=True)
    # Character has no class_option → would_grant returns False → not locked
    character.class_option = None
    character.save()
    assert inventory_lock_reason(character) == ""


def test_inventory_lock_url_none():
    """None character returns empty lock URL."""
    assert inventory_lock_url(None) == ""


def test_inventory_lock_url_unlocked(character):
    """Unlocked character returns empty lock URL."""
    assert inventory_lock_url(character) == ""


# --- inventory_lock_reason: locked cases ---


def test_inventory_lock_reason_locked_character(locked_character):
    """locked_character is locked with regular-step text and sheet URL."""
    reason = inventory_lock_reason(locked_character)
    assert reason == "Locked cannot trade yet. Claim your starting equipment first."
    url = inventory_lock_url(locked_character)
    assert url == reverse(
        "characters:detail", args=[locked_character.club.slug, locked_character.pk]
    )


def test_inventory_lock_reason_magic_step_open(locked_character, club, player):
    """Claimed regular + open MagicStartingSlot: magic-step text and URL."""
    from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

    locked_character.starting_equipment_claimed = True
    locked_character.level = 3
    locked_character.save()

    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicStartingSlot.objects.create(
        character=locked_character,
        rarity="common",
        position=1,
        state=MagicStartingSlot.State.OPEN,
    )

    reason = inventory_lock_reason(locked_character)
    assert reason == "Locked cannot trade yet. Claim your magic starting items first."
    url = inventory_lock_url(locked_character)
    assert url == reverse(
        "starting_equipment:magic_step",
        args=[club.slug, locked_character.pk],
    )


def test_inventory_lock_reason_existing_character_open_magic_slot(character, club, player):
    """Existing character with open magic slot: magic lock."""
    from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

    character.starting_equipment_claimed = True
    character.level = 3
    character.save()

    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Magic Test", is_active=True
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicStartingSlot.objects.create(
        character=character,
        rarity="common",
        position=1,
        state=MagicStartingSlot.State.OPEN,
    )

    reason = inventory_lock_reason(character)
    assert "magic starting items" in reason


# --- Magic step done lifts the lock ---


def test_magic_step_done_by_pick_lifts_lock(locked_character, club, player, item):
    """Picked magic slot: magic claim done, lock lifted (regular already claimed)."""
    from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

    locked_character.starting_equipment_claimed = True
    locked_character.level = 3
    locked_character.save()

    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicStartingSlot.objects.create(
        character=locked_character,
        rarity="common",
        position=1,
        state=MagicStartingSlot.State.PICKED,
        item=item,
    )

    assert inventory_lock_reason(locked_character) == ""


def test_magic_step_done_by_pending_request_lifts_lock(locked_character, club, player):
    """Requested magic slot: not open, so magic claim done, lock lifted."""
    from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

    locked_character.starting_equipment_claimed = True
    locked_character.level = 3
    locked_character.save()

    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicStartingSlot.objects.create(
        character=locked_character,
        rarity="common",
        position=1,
        state=MagicStartingSlot.State.REQUESTED,
    )

    assert inventory_lock_reason(locked_character) == ""


# --- Archived and dead win over the lock ---


def test_buy_block_reason_archived_wins_over_lock(locked_character, player):
    """Archived reason wins over the lock in buy_block_reason."""
    membership = Membership.objects.get(user=player, club=locked_character.club)
    from player_characters.life import archive

    archive(locked_character, by=membership)
    reason = buy_block_reason(locked_character)
    assert reason == "Locked is archived"


def test_buy_block_reason_dead_wins_over_lock(locked_character, player):
    """Dead reason wins over the lock in buy_block_reason."""
    membership = Membership.objects.get(user=player, club=locked_character.club)
    from player_characters.life import mark_dead

    mark_dead(locked_character, by=membership)
    reason = buy_block_reason(locked_character)
    assert "died on" in reason


def test_sell_block_reason_archived_wins_over_lock(locked_character, player):
    """Archived reason wins over the lock in sell_block_reason."""
    membership = Membership.objects.get(user=player, club=locked_character.club)
    from player_characters.life import archive

    archive(locked_character, by=membership)
    reason = sell_block_reason(locked_character)
    assert reason == "Locked is archived"


def test_sell_block_reason_dead_locked_still_locked(locked_character, player):
    """Dead is not a sell reason, so a dead locked character is still locked for selling."""
    membership = Membership.objects.get(user=player, club=locked_character.club)
    from player_characters.life import mark_dead

    mark_dead(locked_character, by=membership)
    reason = sell_block_reason(locked_character)
    assert "cannot trade yet" in reason


# --- Admin mark lifts / restores the lock ---


def test_admin_mark_lifts_lock(locked_character, site_admin):
    """Admin mark sets starting_items_marked_done_at and lifts the lock."""
    locked_character.starting_items_marked_done_by = site_admin
    locked_character.starting_items_marked_done_at = timezone.now()
    locked_character.save()

    assert inventory_lock_reason(locked_character) == ""
    assert inventory_lock_url(locked_character) == ""
    # Claim flag and slots untouched
    assert locked_character.starting_equipment_claimed is False


def test_clearing_mark_restores_lock(locked_character, site_admin):
    """Clearing both mark fields restores the lock."""
    locked_character.starting_items_marked_done_by = site_admin
    locked_character.starting_items_marked_done_at = timezone.now()
    locked_character.save()

    locked_character.starting_items_marked_done_by = None
    locked_character.starting_items_marked_done_at = None
    locked_character.save()

    reason = inventory_lock_reason(locked_character)
    assert "cannot trade yet" in reason


# --- require_can_buy / require_can_sell raise InventoryLocked ---


def test_require_can_buy_raises_inventory_locked(locked_character):
    """require_can_buy raises InventoryLocked with url for a locked character."""
    with pytest.raises(InventoryLocked) as exc:
        require_can_buy(locked_character)
    assert "cannot trade yet" in str(exc.value)
    assert exc.value.url == reverse(
        "characters:detail",
        args=[locked_character.club.slug, locked_character.pk],
    )


def test_require_can_buy_is_life_error(locked_character):
    """InventoryLocked is a subclass of LifeError."""
    assert issubclass(InventoryLocked, LifeError)


def test_require_can_sell_raises_inventory_locked(locked_character):
    """require_can_sell raises InventoryLocked for a locked character."""
    with pytest.raises(InventoryLocked) as exc:
        require_can_sell(locked_character)
    assert "cannot trade yet" in str(exc.value)
    assert exc.value.url != ""


def test_require_can_buy_allows_unlocked(character):
    """require_can_buy does not raise for an unlocked character."""
    require_can_buy(character)  # should not raise


def test_require_can_sell_allows_unlocked(character):
    """require_can_sell does not raise for an unlocked character."""
    require_can_sell(character)  # should not raise


# --- act_block_reason / can_act / require_can_act ignore the lock ---


def test_act_block_reason_ignores_lock(locked_character):
    """act_block_reason returns '' for a locked but living, unarchived character."""
    assert act_block_reason(locked_character) == ""


def test_can_act_ignores_lock(locked_character):
    """can_act is True for a locked but living, unarchived character."""
    assert can_act(locked_character) is True


def test_require_can_act_ignores_lock(locked_character):
    """require_can_act does not raise for a locked character."""
    require_can_act(locked_character)  # should not raise


def test_can_act_dead_returns_false(locked_character):
    """can_act is False for a dead locked character."""
    locked_character.died_on = timezone.localdate()
    locked_character.save()
    assert can_act(locked_character) is False


def test_can_act_archived_returns_false(locked_character):
    """can_act is False for an archived locked character."""
    locked_character.archived_at = timezone.now()
    locked_character.save()
    assert can_act(locked_character) is False


# --- can_buy / can_sell are lock-aware ---


def test_can_buy_false_for_locked(locked_character):
    """can_buy is False for a locked character."""
    assert can_buy(locked_character) is False


def test_can_sell_false_for_locked(locked_character):
    """can_sell is False for a locked character."""
    assert can_sell(locked_character) is False


def test_can_buy_true_for_unlocked(character):
    """can_buy is True for an unlocked character."""
    assert can_buy(character) is True


def test_can_sell_true_for_unlocked(character):
    """can_sell is True for an unlocked character."""
    assert can_sell(character) is True


# --- claim_starting_equipment still works for locked character ---


def test_claim_starting_equipment_works_for_locked(locked_character, club, player):
    """claim_starting_equipment still works for a locked character (can_act is life-only)."""
    from starting_equipment.models import StartingEquipmentTemplate

    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    result = claim_starting_equipment(locked_character, template, player)
    assert result.entry is not None
    locked_character.refresh_from_db()
    assert locked_character.starting_equipment_claimed is True


# --- The lock is independent of the quests toggle (Q12) ---


def test_inventory_lock_independent_of_quests_toggle(locked_character, club_features_off):
    """Quests off: a locked character is still locked for sell."""
    club_features_off(locked_character.club, "quests")
    reason = inventory_lock_reason(locked_character)
    assert "cannot trade yet" in reason
    with pytest.raises(InventoryLocked):
        require_can_sell(locked_character)


def test_unlocked_character_not_locked_with_quests_off(character, club_features_off):
    """Quests off: an unlocked character is not locked."""
    club_features_off(character.club, "quests")
    assert inventory_lock_reason(character) == ""
    require_can_sell(character)  # does not raise


# --- Downtime stays unlocked ---


def test_downtime_spend_succeeds_for_locked(locked_character, club, player):
    """downtime.services.spend succeeds for a locked character (uses act_block_reason)."""
    from downtime import services as downtime_services
    from downtime.models import DowntimeAction, DowntimeEntry

    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1,
    )
    DowntimeEntry.objects.create(
        action=action,
        label="Test Outcome",
        weight=100,
    )
    # Give the character enough points to spend
    downtime_services.award(locked_character, 5, note="Test points", by=player)
    result = downtime_services.spend(locked_character, action, player)
    assert result is not None
    assert result.action == action


def test_downtime_jobs_page_shows_no_lock_note(locked_character, club, player, login):
    """Downtime jobs page uses act_block_reason filter; no lock note for locked character."""
    from django.urls import reverse

    from downtime.models import DowntimeAction, DowntimeEntry

    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1,
    )
    DowntimeEntry.objects.create(
        action=action,
        label="Test Outcome",
        weight=100,
    )
    client = login(player)
    url = reverse("downtime:play", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    # No lock note should appear since act_block_reason ignores the inventory lock
    assert "cannot trade yet" not in response.content.decode()
