"""Tests for inventory lock blocking quest turn-in."""


import pytest
from django.urls import reverse
from django.utils import timezone

from ledger.models import LedgerEntry
from player_characters import life
from quests import services
from quests.models import QuestCompletion

# ---------------------------------------------------------------------------
# Service layer tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_turn_in_locked_character_raises(quest, locked_character, player, item, give):
    """Locked character cannot turn in; service raises CharacterBlocked with lock text and URL."""
    give(locked_character, item, 2)

    before_ledger = LedgerEntry.objects.count()
    before_completions = QuestCompletion.objects.count()

    with pytest.raises(services.CharacterBlocked) as excinfo:
        services.turn_in(quest, locked_character, player)

    exc = excinfo.value
    assert str(exc) == life.inventory_lock_reason(locked_character)
    assert exc.url == life.inventory_lock_url(locked_character)
    assert LedgerEntry.objects.count() == before_ledger
    assert QuestCompletion.objects.count() == before_completions


@pytest.mark.story("U195")
def test_turn_in_unlocked_after_admin_mark(quest, locked_character, player, item, give):
    """Admin marking starting items done unlocks turn-in; writes 2 ledger entries."""
    locked_character.starting_items_marked_done_at = timezone.now()
    locked_character.save(update_fields=["starting_items_marked_done_at"])
    give(locked_character, item, 2)

    services.turn_in(quest, locked_character, player)

    new = LedgerEntry.objects.order_by("pk").reverse()[:2]
    kinds = {e.kind for e in new}
    assert kinds == {"quest_turn_in", "quest_reward"}
    assert QuestCompletion.objects.filter(quest=quest, character=locked_character).count() == 1


@pytest.mark.story("U195")
def test_turn_in_unlocked_after_claim(quest, locked_character, player, item, give):
    """Claiming starting equipment unlocks turn-in; writes 2 ledger entries."""
    locked_character.starting_equipment_claimed = True
    locked_character.save(update_fields=["starting_equipment_claimed"])
    give(locked_character, item, 2)

    services.turn_in(quest, locked_character, player)

    new = LedgerEntry.objects.order_by("pk").reverse()[:2]
    kinds = {e.kind for e in new}
    assert kinds == {"quest_turn_in", "quest_reward"}
    assert QuestCompletion.objects.filter(quest=quest, character=locked_character).count() == 1


@pytest.mark.story("U195")
def test_turn_in_dead_beats_lock(quest, character, player, item, give):
    """Dead character cannot turn in; death reason beats lock."""
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    give(character, item, 2)

    with pytest.raises(services.CharacterBlocked) as excinfo:
        services.turn_in(quest, character, player)

    assert "died on" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Board (index) view tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_board_locked_character_sees_reason_and_link(
    login, player, locked_character, quest, item, give
):
    """Board shows lock reason + claim link for ready quest; no turn-in form."""
    give(locked_character, item, 2)
    c = login(player)
    body = c.get(reverse("quests:index", args=["club-a"])).content.decode()

    assert life.inventory_lock_reason(locked_character) in body
    assert life.inventory_lock_url(locked_character) in body
    assert "Claim your starting items" in body
    assert "Turn in as" not in body


@pytest.mark.story("U195")
def test_board_claimed_character_sees_form(login, player, character, quest, item, give):
    """Claimed character still sees the turn-in form on the board."""
    give(character, item, 2)
    c = login(player)
    body = c.get(reverse("quests:index", args=["club-a"])).content.decode()

    assert "Turn in as" in body
    assert "Claim your starting items" not in body


# ---------------------------------------------------------------------------
# Detail view tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_detail_locked_character_sees_reason_and_link(
    login, player, locked_character, quest, item, give
):
    """Detail shows lock reason + claim link, NO turn-in form (form hidden when locked)."""
    give(locked_character, item, 2)
    c = login(player)
    body = c.get(reverse("quests:detail", args=["club-a", quest.pk])).content.decode()

    assert life.inventory_lock_reason(locked_character) in body
    assert life.inventory_lock_url(locked_character) in body
    assert "Claim your starting items" in body
    assert "Turn in as" not in body


@pytest.mark.story("U195")
def test_detail_claimed_character_sees_enabled_button(login, player, character, quest, item, give):
    """Claimed character sees enabled turn-in button on detail."""
    give(character, item, 2)
    c = login(player)
    body = c.get(reverse("quests:detail", args=["club-a", quest.pk])).content.decode()

    assert "Turn in as" in body
    assert "disabled" not in body.split("Turn in as")[1][:50]


# ---------------------------------------------------------------------------
# Turn-in POST view tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_turn_in_post_locked_character_flashed_text(
    login, player, locked_character, quest, item, give
):
    """POST turn-in for locked character flashes lock text; no completion, no new ledger entries."""
    give(locked_character, item, 2)
    c = login(player)
    before_ledger = LedgerEntry.objects.count()
    r = c.post(reverse("quests:turn_in", args=["club-a", quest.pk]), follow=True)

    body = r.content.decode()
    assert life.inventory_lock_reason(locked_character) in body
    assert QuestCompletion.objects.count() == 0
    assert LedgerEntry.objects.count() == before_ledger


# ---------------------------------------------------------------------------
# Dashboard modal tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_dashboard_modal_get_locked_shows_reason_and_link(
    login, player, locked_character, quest, item, give, modal_response, club
):
    """Dashboard modal GET shows lock reason + claim link."""
    give(locked_character, item, 2)
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_response(c, url)
    body = response.content.decode()

    assert life.inventory_lock_reason(locked_character) in body
    assert life.inventory_lock_url(locked_character) in body
    assert "Claim your starting items" in body


@pytest.mark.story("U195")
def test_dashboard_modal_post_locked_refuses(
    login, player, locked_character, quest, item, give, modal_form_submit, club
):
    """Dashboard modal POST for locked character returns 400 with error in modal."""
    give(locked_character, item, 2)
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})

    assert response.status_code == 400
    body = response.content.decode()
    assert life.inventory_lock_reason(locked_character) in body
    assert "Claim your starting items" in body


# ---------------------------------------------------------------------------
# Existing tests stay green
# ---------------------------------------------------------------------------


@pytest.mark.story("U195")
def test_existing_turn_in_still_works(quest, character, player, item, give):
    """Regular turn-in for an unlocked character works as before."""
    give(character, item, 2)
    services.turn_in(quest, character, player)
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1
