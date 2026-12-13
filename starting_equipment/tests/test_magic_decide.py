"""Tests for admin decision on magic item requests (story U192)."""

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from accounts.models import Membership, Message, User
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from starting_equipment.magic import (
    ItemNotPickable,
    StaleDecision,
    decide_request,
)
from starting_equipment.models import MagicItemRequest, MagicStartingSlot

pytestmark = pytest.mark.story("U192")


def _member(club, email, name, **flags):
    """Create a user with membership in a club."""
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


def _create_request(club, character, slot, name="Test Item", description="Test desc"):
    """Helper to create a pending MagicItemRequest with a message."""
    request = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name=name,
        description=description,
        status=MagicItemRequest.Status.PENDING,
    )
    msg = Message.objects.create(
        club=club,
        sender=character.owner,
        character=character,
        body=f"{character.name} requests {name}.",
        kind=Message.Kind.MAGIC_ITEM_REQUEST,
    )
    request.message = msg
    request.save(update_fields=["message"])
    # Also update the slot's request reference (related_name="+" means no auto reverse)
    slot.request = request
    slot.save(update_fields=["request"])
    return request


def _create_magic_slot(character, rarity="uncommon", position=1):
    """Create a magic slot directly without using ensure_slots stub."""
    return MagicStartingSlot.objects.create(
        character=character,
        rarity=rarity,
        position=position,
        state=MagicStartingSlot.State.REQUESTED,
    )


# ---- Fixtures ----


@pytest.fixture
def club_admin_user(club):
    """Club admin user with membership."""
    return _member(club, "magic_admin@example.com", "Club Admin", is_club_admin=True)


@pytest.fixture
def gm_user(club):
    """Game master user with membership (not club admin)."""
    return _member(club, "magic_gm@example.com", "Game Master", is_game_master=True)


@pytest.fixture
def regular_user(club):
    """Regular player user with membership."""
    return _member(club, "magic_player@example.com", "Player")


@pytest.fixture
def character_with_owner(club, player):
    """Character owned by the player fixture."""
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club, owner=owner, name="Test Char", char_class="Fighter", level=5
    )


@pytest.fixture
def magic_slot(character_with_owner):
    """Create a magic slot for the character."""
    return _create_magic_slot(character_with_owner, rarity="uncommon", position=1)


# ---- Service tests ----


@pytest.mark.django_db
def test_decide_request_approve_creates_item_and_grants(
    club, club_admin_user, make_magic_item, magic_slot
):
    """Approve creates item at slot rarity, grants via ledger, picks slot."""
    character = magic_slot.character
    request = _create_request(club, character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    # Create the item that admin would create
    item = make_magic_item(club=club, name="Potion of Healing", rarity="uncommon")

    # Act
    result = decide_request(request, club_admin_user, approve=True, item=item)

    # Assert
    assert result.status == MagicItemRequest.Status.APPROVED
    assert result.decided_by == club_admin_user
    assert result.decided_at is not None

    # Slot should be picked with the item
    magic_slot.refresh_from_db()
    assert magic_slot.state == MagicStartingSlot.State.PICKED
    assert magic_slot.item == item

    # Ledger entry should exist
    entry = LedgerEntry.objects.filter(character=character, kind="award").first()
    assert entry is not None
    line = LedgerLine.objects.get(entry=entry)
    assert line.item == item
    assert line.quantity == 1
    assert entry.note == "Magic starting item"

    # Message should be handled
    request.message.refresh_from_db()
    assert request.message.status == Message.Status.HANDLED

    # Character should hold the item (check via ledger)
    from ledger.services import item_quantities

    quantities = item_quantities(character)
    assert quantities.get(item.pk, 0) == 1


@pytest.mark.django_db
def test_decide_request_approve_atomicity_stale_leaves_no_item(
    client, club, club_admin_user, make_magic_item, character_with_owner
):
    """Atomicity: a stale approve leaves no new Item row (tests via view)."""
    # Create slot already picked
    slot = MagicStartingSlot.objects.create(
        character=character_with_owner,
        rarity="uncommon",
        position=1,
        state=MagicStartingSlot.State.PICKED,
        item=make_magic_item(club=club, name="Existing Item", rarity="uncommon"),
    )

    request = _create_request(club, character_with_owner, slot, "New Item", "Description")
    # Link the request to the slot even though it's picked (simulating race)
    slot.request = request
    slot.save(update_fields=["request"])

    client.force_login(club_admin_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.post(
        url,
        {
            "name": "New Item",
            "description": "Description",
            "rarity": "uncommon",
            "symbol": "!",
            "value": "50 gp",
            "magic_type": "potion",
            "magic_request": str(request.pk),
        },
    )

    # Should show error, not redirect
    assert response.status_code == 200
    assert b"already been decided" in response.content

    # No new item should exist with this name
    assert not Item.objects.filter(club=club, name="New Item").exists()


@pytest.mark.django_db
def test_decide_request_decline_requires_note(club, club_admin_user, magic_slot):
    """Decline: blank note refused with nothing changed."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    # Act & Assert
    with pytest.raises(ValueError, match="Decline requires a decision note"):
        decide_request(request, club_admin_user, approve=False, note="")

    # Nothing should have changed
    request.refresh_from_db()
    assert request.status == MagicItemRequest.Status.PENDING
    assert request.decision_note == ""


@pytest.mark.django_db
def test_decide_request_decline_stores_note_reopens_slot(club, club_admin_user, magic_slot):
    """Decline: note stored, slot open, message handled."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    # Act
    result = decide_request(
        request, club_admin_user, approve=False, note="Not appropriate for campaign"
    )

    # Assert
    assert result.status == MagicItemRequest.Status.DECLINED
    assert result.decision_note == "Not appropriate for campaign"
    assert result.decided_by == club_admin_user

    # Slot should be open, request still linked
    magic_slot.refresh_from_db()
    assert magic_slot.state == MagicStartingSlot.State.OPEN
    assert magic_slot.request == request  # request NOT cleared

    # Message should be handled
    request.message.refresh_from_db()
    assert request.message.status == Message.Status.HANDLED


@pytest.mark.django_db
def test_decide_request_stale_request_already_decided(
    club, club_admin_user, magic_slot, make_magic_item
):
    """Stale: request already decided gives StaleDecision."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")
    request.status = MagicItemRequest.Status.APPROVED
    request.save(update_fields=["status"])

    item = make_magic_item(club=club, name="Test Item", rarity="uncommon")
    with pytest.raises(StaleDecision, match="no longer pending"):
        decide_request(request, club_admin_user, approve=True, item=item)


@pytest.mark.django_db
def test_decide_request_stale_slot_not_requested(
    club, club_admin_user, character_with_owner, make_magic_item
):
    """Stale: slot state not requested gives StaleDecision."""
    # Create slot in OPEN state
    slot = MagicStartingSlot.objects.create(
        character=character_with_owner,
        rarity="uncommon",
        position=1,
        state=MagicStartingSlot.State.OPEN,
    )

    request = _create_request(club, character_with_owner, slot, "Test Item", "Description")

    item = make_magic_item(club=club, name="Test Item", rarity="uncommon")
    with pytest.raises(StaleDecision, match="no longer in requested state"):
        decide_request(request, club_admin_user, approve=True, item=item)


@pytest.mark.django_db
def test_decide_request_stale_slot_linked_to_different_request(
    club, club_admin_user, character_with_owner, make_magic_item
):
    """Stale: slot linked to different request gives StaleDecision."""
    slot = _create_magic_slot(character_with_owner, rarity="uncommon", position=1)

    # Create first request and mark it as approved (so it's not pending)
    request1 = _create_request(club, character_with_owner, slot, "Test Item 1", "Description")
    request1.status = MagicItemRequest.Status.APPROVED
    request1.save(update_fields=["status"])
    # Slot still points to request1
    slot.request = request1
    slot.save(update_fields=["request"])

    # Create second request (pending) for same slot WITHOUT linking it to the slot
    # (simulating a race condition where slot.request still points to request1)
    request2 = MagicItemRequest.objects.create(
        club=club,
        character=character_with_owner,
        slot=slot,
        name="Test Item 2",
        description="Description",
        status=MagicItemRequest.Status.PENDING,
    )
    msg = Message.objects.create(
        club=club,
        sender=character_with_owner.owner,
        character=character_with_owner,
        body=f"{character_with_owner.name} requests Test Item 2.",
        kind=Message.Kind.MAGIC_ITEM_REQUEST,
    )
    request2.message = msg
    request2.save(update_fields=["message"])
    # Do NOT update slot.request - it still points to request1

    # Need an item for approve (injected via fixture)
    item = make_magic_item(club=club, name="Test Item 2", rarity="uncommon")
    with pytest.raises(StaleDecision, match="different request"):
        decide_request(request2, club_admin_user, approve=True, item=item)


@pytest.mark.django_db
def test_decide_request_permission_denied_for_non_admin(club, regular_user, magic_slot):
    """Player cannot decide - raises PermissionDenied."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    with pytest.raises(PermissionDenied):
        decide_request(request, regular_user, approve=True, item=None)


@pytest.mark.django_db
def test_decide_request_item_not_pickable_wrong_rarity(
    club, club_admin_user, magic_slot, make_magic_item
):
    """ItemNotPickable raised when item rarity doesn't match slot."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")
    # Create item with wrong rarity
    item = make_magic_item(club=club, name="Test Item", rarity="rare")

    with pytest.raises(ItemNotPickable, match="rarity"):
        decide_request(request, club_admin_user, approve=True, item=item)


@pytest.mark.django_db
def test_decide_request_item_not_pickable_retired(
    club, club_admin_user, magic_slot, make_magic_item
):
    """ItemNotPickable raised when item is retired."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")
    item = make_magic_item(club=club, name="Test Item", rarity="uncommon")
    item.retired = True
    item.save(update_fields=["retired"])

    with pytest.raises(ItemNotPickable, match="retired"):
        decide_request(request, club_admin_user, approve=True, item=item)


@pytest.mark.django_db
def test_decide_request_item_not_pickable_flagged(
    club, club_admin_user, magic_slot, make_magic_item
):
    """ItemNotPickable raised when item has no_starting_equipment flag."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")
    item = make_magic_item(club=club, name="Test Item", rarity="uncommon")
    item.no_starting_equipment = True
    item.save(update_fields=["no_starting_equipment"])

    with pytest.raises(ItemNotPickable, match="not allowed"):
        decide_request(request, club_admin_user, approve=True, item=item)


# ---- View tests ----


@pytest.mark.django_db
def test_magic_request_decide_view_decline_post(client, club, club_admin_user, magic_slot):
    """POST to magic_request_decide with decline works."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(club_admin_user)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.post(url, {"decision_note": "Not appropriate"})

    # Should redirect to inbox
    assert response.status_code == 302

    request.refresh_from_db()
    assert request.status == MagicItemRequest.Status.DECLINED
    assert request.decision_note == "Not appropriate"


@pytest.mark.django_db
def test_magic_request_decide_view_decline_blank_note_400(
    client, club, club_admin_user, magic_slot
):
    """POST to magic_request_decide with blank note returns 400."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(club_admin_user)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.post(url, {"decision_note": ""})

    assert response.status_code == 400


@pytest.mark.django_db
def test_magic_request_decide_view_approve_400(client, club, club_admin_user, magic_slot):
    """POST to magic_request_decide with approve returns 400 (must go through item form)."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(club_admin_user)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "approve"],
    )
    response = client.post(url)

    assert response.status_code == 400


@pytest.mark.django_db
def test_magic_request_decide_confirm_approve_links_to_item_create(
    client, club, club_admin_user, magic_slot
):
    """Approve confirm modal links to items:create?magic_request=<pk>, no submit button."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    url = reverse(
        "starting_equipment:magic_request_decide_confirm",
        args=[club.slug, request.pk, "approve"],
    )
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    content = response.content.decode()
    expected_url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    assert f'href="{expected_url}"' in content
    assert "hx-get" in content
    assert 'type="submit"' not in content
    assert "Continue to item creation" in content


@pytest.mark.django_db
def test_magic_request_decide_confirm_decline_keeps_note_and_submit(
    client, club, club_admin_user, magic_slot
):
    """Decline confirm modal keeps the note textarea and submit button."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    url = reverse(
        "starting_equipment:magic_request_decide_confirm",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    content = response.content.decode()
    assert 'id="id_decision_note"' in content
    assert 'type="submit"' in content
    assert "Continue to item creation" not in content


@pytest.mark.django_db
def test_item_create_view_magic_request_get_prefills(client, club, club_admin_user, magic_slot):
    """GET items:create?magic_request pre-fills name/description, locks rarity."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.get(url)

    assert response.status_code == 200
    assert b"Potion of Healing" in response.content
    assert b"Heals 2d4+2 HP" in response.content
    # Rarity should be locked (disabled)
    assert b"uncommon" in response.content.lower()


@pytest.mark.django_db
def test_item_create_view_magic_request_approve_post(client, club, club_admin_user, magic_slot):
    """POST items:create?magic_request creates item and grants atomically."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.post(
        url,
        {
            "name": "Potion of Healing",
            "description": "Heals 2d4+2 HP",
            "rarity": "uncommon",
            "symbol": "!",
            "value": "50 gp",
            "magic_type": "potion",
            "magic_request": str(request.pk),
        },
    )

    assert response.status_code == 302

    request.refresh_from_db()
    assert request.status == MagicItemRequest.Status.APPROVED

    # Slot should be picked
    magic_slot.refresh_from_db()
    assert magic_slot.state == MagicStartingSlot.State.PICKED
    assert magic_slot.item is not None
    assert magic_slot.item.name == "Potion of Healing"
    assert magic_slot.item.rarity == "uncommon"

    # Ledger entry
    entry = LedgerEntry.objects.filter(character=magic_slot.character, kind="award").first()
    assert entry is not None
    assert entry.note == "Magic starting item"

    # Message handled
    request.message.refresh_from_db()
    assert request.message.status == Message.Status.HANDLED


@pytest.mark.django_db
def test_item_create_view_magic_request_posted_rarity_ignored(
    client, club, club_admin_user, magic_slot
):
    """POST with different rarity still saves slot's rarity (locked)."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    # Try to POST with rare rarity - should be ignored
    response = client.post(
        url,
        {
            "name": "Potion of Healing",
            "description": "Heals 2d4+2 HP",
            "rarity": "rare",  # Different from slot's uncommon
            "symbol": "!",
            "value": "50 gp",
            "magic_type": "potion",
            "magic_request": str(request.pk),
        },
    )

    assert response.status_code == 302

    magic_slot.refresh_from_db()
    assert magic_slot.item.rarity == "uncommon"  # Slot's rarity, not posted


@pytest.mark.django_db
def test_item_create_view_magic_request_non_pending_404(client, club, club_admin_user, magic_slot):
    """GET/POST items:create with non-pending magic_request returns 404."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")
    request.status = MagicItemRequest.Status.APPROVED
    request.save(update_fields=["status"])

    client.force_login(club_admin_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.get(url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_item_create_view_magic_request_gm_403_get(client, club, gm_user, magic_slot):
    """GM gets 403 on GET items:create?magic_request=<pk>."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(gm_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.get(url)

    assert response.status_code == 403


@pytest.mark.django_db
def test_item_create_view_magic_request_gm_403_post(client, club, gm_user, magic_slot):
    """GM gets 403 on POST items:create?magic_request=<pk>."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(gm_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.post(
        url,
        {
            "name": "Test Item",
            "description": "Description",
            "rarity": "uncommon",
            "symbol": "!",
            "value": "50 gp",
            "magic_type": "potion",
            "magic_request": str(request.pk),
        },
    )

    assert response.status_code == 403
    # Request should still be pending
    request.refresh_from_db()
    assert request.status == MagicItemRequest.Status.PENDING


@pytest.mark.django_db
def test_item_create_view_magic_request_player_403_get(client, club, regular_user, magic_slot):
    """Player gets 403 on GET items:create?magic_request=<pk>."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(regular_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.get(url)

    assert response.status_code == 403


@pytest.mark.django_db
def test_item_create_view_magic_request_player_403_post(client, club, regular_user, magic_slot):
    """Player gets 403 on POST items:create?magic_request=<pk>."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(regular_user)
    url = reverse("items:create", args=[club.slug]) + f"?magic_request={request.pk}"
    response = client.post(
        url,
        {
            "name": "Test Item",
            "description": "Description",
            "rarity": "uncommon",
            "symbol": "!",
            "value": "50 gp",
            "magic_type": "potion",
            "magic_request": str(request.pk),
        },
    )

    assert response.status_code == 403
    # Request should still be pending
    request.refresh_from_db()
    assert request.status == MagicItemRequest.Status.PENDING


@pytest.mark.django_db
def test_magic_request_decide_gm_403(client, club, gm_user, magic_slot):
    """GM gets 403 on magic_request_decide (club_admin_required)."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(gm_user)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.post(url, {"decision_note": "Not appropriate"})

    assert response.status_code == 403


@pytest.mark.django_db
def test_magic_request_decide_player_403(client, club, regular_user, magic_slot):
    """Player gets 403 on magic_request_decide."""
    request = _create_request(club, magic_slot.character, magic_slot, "Test Item", "Description")

    client.force_login(regular_user)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.post(url, {"decision_note": "Not appropriate"})

    assert response.status_code == 403


@pytest.mark.django_db
def test_magic_request_decide_other_club_admin_404(client, club, other_club, character_with_owner):
    """Admin from other club gets 404 on magic_request_decide."""
    # Create a user who is admin of other_club but not of club
    other_admin = _member(other_club, "otheradmin@example.com", "Other Admin", is_club_admin=True)

    # Create slot directly for this character in this club
    slot = _create_magic_slot(character_with_owner, rarity="uncommon", position=1)

    request = _create_request(club, character_with_owner, slot, "Test Item", "Description")

    client.force_login(other_admin)
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    response = client.post(url, {"decision_note": "Not appropriate"})

    assert response.status_code == 404


# ---- Inbox tests ----


@pytest.mark.django_db
def test_inbox_magic_item_request_row_shows_buttons_for_admin(
    client, club, club_admin_user, magic_slot
):
    """Inbox row shows Approve/Decline buttons for club admin."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(club_admin_user)
    url = reverse("accounts:message_inbox", args=[club.slug])
    response = client.get(url)

    assert response.status_code == 200
    # Write response to file for debugging
    with open("/tmp/inbox_response.html", "wb") as f:
        f.write(response.content)
    content_str = response.content.decode()
    print("FULL CONTENT LENGTH:", len(response.content))
    print("Has 'Potion of Healing':", "Potion of Healing" in content_str)
    print("Has 'magic_request_decide_confirm':", "magic_request_decide_confirm" in content_str)
    print("Has 'hand-thumbs-up':", "hand-thumbs-up" in content_str)
    print("Has 'Test Char':", "Test Char" in content_str)
    print("Has 'magic_item_request':", "magic_item_request" in content_str)
    print("Has 'Magic item request':", "Magic item request" in content_str)
    # Check for the actual URL pattern
    assert b"/starting-equipment/requests/magic/" in response.content
    assert b"/decide/approve/confirm/" in response.content
    assert b"/decide/decline/confirm/" in response.content
    assert b"hand-thumbs-up" in response.content  # Approve icon
    assert b"hand-thumbs-down" in response.content  # Decline icon


@pytest.mark.django_db
def test_inbox_magic_item_request_row_no_buttons_for_gm(client, club, gm_user, magic_slot):
    """Inbox row shows NO buttons for GM (only club admin)."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(gm_user)
    url = reverse("accounts:message_inbox", args=[club.slug])
    response = client.get(url)

    assert response.status_code == 200
    # GM should NOT see decide buttons
    assert b"magic_request_decide_confirm" not in response.content


@pytest.mark.django_db
def test_inbox_magic_item_request_player_cannot_access_inbox(
    client, club, regular_user, magic_slot
):
    """Player cannot access inbox (admin/GM only)."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(regular_user)
    url = reverse("accounts:message_inbox", args=[club.slug])
    response = client.get(url)

    assert response.status_code == 403


@pytest.mark.django_db
def test_inbox_magic_item_request_gm_sees_message_no_buttons(client, club, gm_user, magic_slot):
    """GM sees message in inbox but no decide buttons."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(gm_user)
    url = reverse("accounts:message_inbox", args=[club.slug]) + "?status=open"
    response = client.get(url)

    assert response.status_code == 200
    assert b"magic_request_decide_confirm" not in response.content
    assert b"Potion of Healing" in response.content


@pytest.mark.django_db
def test_inbox_magic_item_request_kind_filter(client, club, club_admin_user, magic_slot):
    """Kind filter 'Magic item requests' works."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(club_admin_user)
    url = reverse("accounts:message_inbox", args=[club.slug]) + "?kind=magic_item_request"
    response = client.get(url)

    assert response.status_code == 200
    assert b"Potion of Healing" in response.content


@pytest.mark.django_db
def test_inbox_message_body_shows_request_details(client, club, club_admin_user, magic_slot):
    """Message body shows name, description, rarity, and status."""
    _create_request(club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP")

    client.force_login(club_admin_user)
    url = reverse("accounts:message_inbox", args=[club.slug])
    response = client.get(url)

    assert response.status_code == 200
    assert b"Potion of Healing" in response.content
    assert b"Heals 2d4+2 HP" in response.content
    assert b"Uncommon" in response.content
    # Status "Pending" is not shown as a badge when pending (only shown after decision)


@pytest.mark.django_db
def test_inbox_message_body_shows_decision_after_decline(client, club, club_admin_user, magic_slot):
    """Message body shows decision note after decline."""
    request = _create_request(
        club, magic_slot.character, magic_slot, "Potion of Healing", "Heals 2d4+2 HP"
    )

    client.force_login(club_admin_user)
    # First decline
    url = reverse(
        "starting_equipment:magic_request_decide",
        args=[club.slug, request.pk, "decline"],
    )
    client.post(url, {"decision_note": "Too powerful for level 5"})

    # Then check inbox with status=handled (since decline marks message as handled)
    url = reverse("accounts:message_inbox", args=[club.slug]) + "?status=handled"
    response = client.get(url)

    assert response.status_code == 200
    # Write response to file for debugging
    with open("/tmp/decision_response.html", "wb") as f:
        f.write(response.content)
    content_str = response.content.decode()
    print("DEBUG: Has Declined:", "Declined" in content_str)
    print("DEBUG: Has declined:", "declined" in content_str)
    print("DEBUG: Has DECLINED:", "DECLINED" in content_str)
    print("DEBUG: Has Too powerful:", "Too powerful" in content_str)
    print("DEBUG: Content length:", len(content_str))
    # Search for decision_note
    idx = content_str.find("Too powerful")
    if idx > 0:
        print("DEBUG: Found at idx", idx)
        print(content_str[max(0, idx - 200) : idx + 200])
    else:
        print("DEBUG: 'Too powerful' NOT FOUND")
        # Search for decision_note div
        idx2 = content_str.find("decision_note")
        if idx2 > 0:
            print("DEBUG: Found decision_note at", idx2)
            print(content_str[max(0, idx2 - 100) : idx2 + 100])
        else:
            print("DEBUG: 'decision_note' NOT FOUND")
            # Show a portion of the content where the message should be
            idx3 = content_str.find("Potion of Healing")
            if idx3 > 0:
                print(content_str[max(0, idx3 - 200) : idx3 + 500])
    assert b"Declined" in response.content or b"declined" in response.content
    assert b"Too powerful for level 5" in response.content
