"""Board turn-in button tests (story U48)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from player_characters.models import Character
from quests.models import QuestCompletion

pytestmark = pytest.mark.story("U48")


def _index(client):
    return client.get(reverse("quests:index", args=["club-a"])).content.decode()


def test_ready_quest_shows_turn_in_button(login, player, quest, character, item, give):
    """Ready quest on the board shows 'Turn in as <character>'."""
    c = login(player)
    give(character, item, 2)
    body = _index(c)
    url = reverse("quests:turn_in", args=["club-a", quest.pk])
    assert f'action="{url}"' in body
    assert f"Turn in as {character.name}" in body
    assert 'method="post"' in body
    assert "csrfmiddlewaretoken" in body
    # No hx-post in the notice (plain POST, works without JS)
    assert "hx-post" not in body


def test_one_press_turns_in(login, player, quest, character, item, give):
    """One press turns it in, returns to the board and plays the celebration."""
    c = login(player)
    give(character, item, 2)
    url = reverse("quests:turn_in", args=["club-a", quest.pk])
    resp = c.post(url, follow=True)
    # Returns to board
    assert resp.request["PATH_INFO"] == reverse("quests:index", args=["club-a"])
    # One QuestCompletion created
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1
    # Page contains celebration
    body = resp.content.decode()
    assert "wm-quest-celebration" in body


def test_not_ready_quest_no_button(login, player, quest, character, item, give):
    """Quest that is not ready (item short) has no button."""
    c = login(player)
    give(character, item, 1)  # Need 2, only have 1
    body = _index(c)
    assert "Turn in as" not in body


def test_done_stamp_no_button(login, player, limited_quest, character, item, give):
    """Quest with 'done' stamp (max_per_character reached) has no button."""
    c = login(player)
    give(character, item, 5)
    QuestCompletion.objects.create(
        quest=limited_quest, character=character, date=timezone.localdate()
    )
    body = _index(c)
    assert "Turn in as" not in body


def test_no_character_no_button(login, player, quest, item, give):
    """No character selected: no button, no stamp."""
    # Don't give character - player has no character selected
    body = _index(login(player))
    assert "Turn in as" not in body
    # Also no stamp since no character
    assert "Ready to turn in" not in body


def test_dead_character_no_button(login, player, quest, character, item, give):
    """Dead character gets no button (stamp still shows)."""
    c = login(player)
    give(character, item, 2)
    character.died_on = timezone.localdate()
    character.save()
    body = _index(c)
    assert "Turn in as" not in body
    # Stamp still shows ready
    assert "Ready to turn in" in body


def test_two_ready_quests_two_forms(login, player, quest, limited_quest, character, item, give):
    """Two ready quests show two forms, each posts to its own quest id."""
    c = login(player)
    give(character, item, 5)
    body = _index(c)
    url1 = reverse("quests:turn_in", args=["club-a", quest.pk])
    url2 = reverse("quests:turn_in", args=["club-a", limited_quest.pk])
    assert body.count(f'action="{url1}"') == 1
    assert body.count(f'action="{url2}"') == 1
    assert body.count("Turn in as") == 2


def test_taken_down_notice_no_button(login, player, ended_quest, character, item, give):
    """Taken-down (ended/full) notice has no button."""
    c = login(player)
    give(character, item, 5)
    QuestCompletion.objects.create(
        quest=ended_quest, character=character, date=timezone.localdate()
    )
    body = _index(c)
    assert "Turn in as" not in body


def test_ready_stamp_only_for_selected_character(
    login, player, quest, character, other_player, club, item, give
):
    """Turn in acts for the selected character only (other char has no button)."""
    from accounts.models import Membership

    Character.objects.create(
        club=club, owner=Membership.objects.get(user=other_player, club=club), name="Borin"
    )
    c = login(player)
    give(character, item, 2)
    body = _index(c)
    assert "Turn in as" in body
    assert character.name in body
    # Other character doesn't appear as a turn-in option
    assert "Turn in as Borin" not in body
