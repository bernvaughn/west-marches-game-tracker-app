"""Tests for the magic starting items slots box on the character sheet (story U194)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from player_characters.models import Character
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemRequest,
    MagicStartingSlot,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U194")]


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def magic_step_url(club, character):
    return reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": club.slug, "character_pk": character.pk},
    )


def _make_character(club, player, level=5, claimed=True, dead=False, archived=False):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=owner,
        name="Test Char",
        char_class="Fighter",
        background="Acolyte",
        level=level,
        starting_equipment_claimed=claimed,
        died_on=timezone.localdate() if dead else None,
        archived_at=timezone.now() if archived else None,
    )


def _make_template(club, with_level_coins=False):
    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Magic Template", is_active=True
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    if with_level_coins:
        StartingEquipmentLevelCoins.objects.create(template=template, level=5, coins_cp=5000)
    return template


def _make_item(club, name, rarity):
    return Item.objects.create(club=club, name=name, value_cp=5000, rarity=rarity)


def _make_slot(character, rarity="common", position=1, state="open", item=None, request=None):
    return MagicStartingSlot.objects.create(
        character=character,
        rarity=rarity,
        position=position,
        state=state,
        item=item,
        request=request,
    )


# ---------------------------------------------------------------------------
# Slots box: state, item and decline note
# ---------------------------------------------------------------------------


def test_sheet_shows_slot_state_item_and_decline_note(club, login, player):
    character = _make_character(club, player)
    magic_item = _make_item(club, "Potion of Healing", "uncommon")

    # A declined request reopens the slot and keeps the declined request + note.
    _make_slot(character, rarity="common", position=1, state="open")
    declined_slot = _make_slot(character, rarity="uncommon", position=1, state="open")
    declined = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=declined_slot,
        name="Old Item",
        description="...",
        status=MagicItemRequest.Status.DECLINED,
        decision_note="Too powerful for a starting item",
    )
    declined_slot.request = declined
    declined_slot.save(update_fields=["request"])
    _make_slot(character, rarity="uncommon", position=2, state="picked", item=magic_item)

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()

    assert "Magic starting items" in content
    assert "Pick an item" in content
    assert "Waiting for a club admin to decide" not in content
    assert "Picked" in content
    assert magic_item.name in content
    assert "Too powerful for a starting item" in content
    assert "wm-badge--info" in content  # Open
    assert "wm-badge--success" in content  # Picked


@pytest.mark.story("U695")
def test_sheet_shows_requested_slot_as_waiting_on_admin(club, login, player):
    character = _make_character(club, player)
    _make_slot(character, rarity="rare", position=1, state="requested")

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Waiting for a club admin to decide" in content
    assert "Waiting on" not in content
    assert "wm-badge--warning" in content


def test_sheet_legacy_request_rows_still_show(club, login, player, item):
    from starting_equipment.models import StartingEquipmentRequest

    character = _make_character(club, player)
    StartingEquipmentRequest.objects.create(
        club=club,
        character=character,
        item=item,
        quantity=2,
        note="Need for survival",
        status=StartingEquipmentRequest.Status.PENDING,
    )

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()

    assert "Legacy magic item requests" in content
    assert item.name in content
    assert "2" in content
    assert "Need for survival" in content
    assert "Waiting for your game master to decide" in content


def test_sheet_empty_state_when_no_slots(club, login, player):
    character = _make_character(club, player)

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert "No magic starting items." in content


# ---------------------------------------------------------------------------
# Magic items toolbar button visibility
# ---------------------------------------------------------------------------


def test_magic_button_present_for_owner(club, login, player):
    character = _make_character(club, player)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="open")

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert magic_step_url(club, character) in content
    assert "Choose magic items" in content


def test_magic_button_present_for_game_master_and_admin(
    club, login, player, game_master, club_admin
):
    character = _make_character(club, player)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="open")

    for user in [game_master, club_admin]:
        client = login(user)
        response = client.get(detail_url(club, character))
        assert response.status_code == 200, f"Failed for {user}"
        assert magic_step_url(club, character) in response.content.decode()


def test_magic_button_absent_for_other_player(club, login, player, other_player):
    character = _make_character(club, player)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="open")

    client = login(other_player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Only the owner, game masters and club admins see this sheet." in content
    assert magic_step_url(club, character) not in content


def test_magic_button_absent_when_step_closed_gear_unclaimed_with_gear_to_grant(
    club, login, player
):
    # Not claimed and regular claim would grant gear (level coins) -> magic step closed.
    character = _make_character(club, player, claimed=False)
    _make_template(club, with_level_coins=True)
    _make_slot(character, rarity="common", position=1, state="open")

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert magic_step_url(club, character) not in content


def test_magic_button_absent_when_dead(club, login, player):
    character = _make_character(club, player, dead=True)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="open")

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    assert magic_step_url(club, character) not in response.content.decode()


def test_magic_button_absent_when_archived(club, login, player):
    character = _make_character(club, player, archived=True)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="open")

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    assert magic_step_url(club, character) not in response.content.decode()


def test_magic_button_absent_when_no_slot_open(club, login, player, item):
    # All slots picked -> claim done -> button absent.
    character = _make_character(club, player)
    _make_template(club)
    _make_slot(character, rarity="common", position=1, state="picked", item=item)

    client = login(player)
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    content = response.content.decode()
    assert magic_step_url(club, character) not in content
    assert "Magic items" not in content
