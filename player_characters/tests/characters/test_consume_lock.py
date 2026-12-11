"""Tests for player consume inventory lock (slice S3)."""

import pytest
from django.urls import reverse
from django.contrib.messages import get_messages

from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.life import InventoryLocked
from player_characters.consume import require_can_consume
from player_characters.models import Character

pytestmark = [pytest.mark.story("S3"), pytest.mark.django_db]


def consume_url(club, character, item):
    return reverse("characters:player_consume", args=[club.slug, character.pk, item.pk])


def sheet_url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


# ---------------------------------------------------------------------------
# require_can_consume unit test
# ---------------------------------------------------------------------------


def test_require_can_consume_raises_inventory_locked(locked_character):
    """require_can_consume raises InventoryLocked for a locked character."""
    with pytest.raises(InventoryLocked) as exc_info:
        require_can_consume(locked_character)
    exc = exc_info.value
    assert "cannot trade yet" in str(exc)
    assert exc.url


def test_require_can_consume_allows_unlocked(character):
    """require_can_consume allows an unlocked character."""
    # Should not raise
    require_can_consume(character)


def test_require_can_consume_allows_dead_character(character):
    """Dead characters can still consume (lock is separate from life state)."""
    # The helper is lock-only; dead characters are not blocked from consuming
    # Mark character as dead
    character.died_on = "2024-01-01"
    character.save()
    require_can_consume(character)


# ---------------------------------------------------------------------------
# View tests: owner GET and POST while locked
# ---------------------------------------------------------------------------


def test_locked_character_owner_get_shows_reason_with_link(login, player, club, locked_character, item, club_admin):
    """Owner GET while locked shows the reason and claim link."""
    award(locked_character, item, actor=club_admin)
    c = login(player)
    r = c.get(consume_url(club, locked_character, item), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "cannot trade yet" in content
    assert "Claim starting items" in content
    # Form fields hidden (lock notice shown instead)
    assert 'name="quantity"' not in content
    # Modal footer has Close button, not Consume
    assert 'data-bs-dismiss="modal">Close</button>' in content
    assert 'type="submit">Consume</button>' not in content


def test_locked_character_owner_post_shows_reason_nothing_recorded(login, player, club, locked_character, item, club_admin):
    """Owner POST while locked shows the reason, nothing recorded."""
    award(locked_character, item, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, locked_character, item), {"quantity": "1", "note": "test"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "cannot trade yet" in content
    assert "Claim starting items" in content
    # No ledger entry
    assert LedgerEntry.objects.filter(kind="consumed", character=locked_character).count() == 0


def test_locked_character_plain_post_redirects_with_link(login, player, club, locked_character, item, club_admin):
    """Non-HTMX POST for locked character redirects with message containing link."""
    award(locked_character, item, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, locked_character, item), {"quantity": "1"})
    assert r.status_code == 302
    # Check flash message has the link
    messages_list = list(get_messages(r.wsgi_request))
    assert len(messages_list) == 1
    assert "cannot trade yet" in str(messages_list[0])
    assert "Claim now" in str(messages_list[0])
    assert "<a href=" in str(messages_list[0])


# ---------------------------------------------------------------------------
# Unlocked character consume works
# ---------------------------------------------------------------------------


def test_unlocked_character_can_consume(login, player, club, character, item, club_admin):
    """Unlocked character can consume normally."""
    award(character, item, quantity=5, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, character, item), {"quantity": "2", "note": "Drank them"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204  # HX-Redirect
    assert "HX-Redirect" in r.headers
    entry = LedgerEntry.objects.get(kind="consumed", character=character)
    assert entry.note == "Drank them"
    assert [(line.item, line.quantity) for line in entry.lines.all()] == [(item, -2)]


def test_unlocked_after_claim_can_consume(login, player, club, locked_character, item, club_admin):
    """After claiming starting equipment, character can consume."""
    award(locked_character, item, actor=club_admin)
    locked_character.starting_equipment_claimed = True
    locked_character.save()
    c = login(player)
    r = c.post(consume_url(club, locked_character, item), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    assert LedgerEntry.objects.filter(kind="consumed", character=locked_character).count() == 1


# ---------------------------------------------------------------------------
# Admin/GM consume via character_adjust stays open
# ---------------------------------------------------------------------------


def test_admin_consume_via_adjust_works_for_locked(login, club_admin, club, locked_character, item):
    """Admin consume via character_adjust still works for locked character."""
    from ledger.services import available_items
    from player_characters.views.character_adjust import consume as adjust_consume

    award(locked_character, item, quantity=5, actor=club_admin)

    # Verify character is locked for player consume
    from player_characters.life import buy_block_reason
    assert "cannot trade yet" in buy_block_reason(locked_character)

    # Admin consume via adjust view
    c = login(club_admin)
    r = c.post(
        reverse("characters:consume", args=[club.slug, locked_character.pk]),
        {
            "kind": "consumed",
            "note": "Admin consumed",
            "date": "2024-01-15",
            "items-0-item": str(item.pk),
            "items-0-quantity": "1",
            "items-0-value_override": "",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
        },
    )
    # Should redirect on success
    assert r.status_code == 302
    # Ledger entry created
    assert LedgerEntry.objects.filter(kind="consumed", character=locked_character).count() == 1


def test_gm_consume_via_adjust_works_for_locked(login, game_master, club, locked_character, item):
    """GM consume via character_adjust still works for locked character."""
    from ledger.services import available_items

    award(locked_character, item, quantity=5, actor=game_master)

    # GM consume via adjust view
    c = login(game_master)
    r = c.post(
        reverse("characters:consume", args=[club.slug, locked_character.pk]),
        {
            "kind": "consumed",
            "note": "GM consumed",
            "date": "2024-01-15",
            "items-0-item": str(item.pk),
            "items-0-quantity": "1",
            "items-0-value_override": "",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
        },
    )
    # Should redirect on success
    assert r.status_code == 302
    # Ledger entry created
    assert LedgerEntry.objects.filter(kind="consumed", character=locked_character).count() == 1


# ---------------------------------------------------------------------------
# Other actors forbidden (not owner)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["game_master", "club_admin", "other_player"])
def test_non_owner_forbidden_still_works(login, club, locked_character, item, who, request):
    """Non-owner still gets 403 (not affected by lock)."""
    user = request.getfixturevalue(who)
    award(locked_character, item, actor=user)
    c = login(user)
    assert c.get(consume_url(club, locked_character, item)).status_code == 403
    assert c.post(consume_url(club, locked_character, item), {"quantity": "1"}).status_code == 403
    assert LedgerEntry.objects.filter(kind="consumed").count() == 0