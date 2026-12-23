"""Turn in all ready quests at once (story U48)."""

import json

import pytest
from django.urls import reverse
from django.utils import timezone

from ledger.services import coin_balance, item_quantities
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

pytestmark = pytest.mark.story("U48")


def _url(name, *args):
    return reverse(f"quests:{name}", args=["club-a", *args])


def _body(client, url="index"):
    return client.get(_url(url)).content.decode()


@pytest.fixture
def quest_a(club, item, reward_item):
    q = Quest.objects.create(
        club=club,
        name="Ready Quest A",
        start_date=timezone.localdate() - timezone.timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=q, item=item, quantity=1)
    QuestReward.objects.create(quest=q, coins=1000)
    return q


@pytest.fixture
def quest_b(club, item, reward_item):
    q = Quest.objects.create(
        club=club,
        name="Ready Quest B",
        start_date=timezone.localdate() - timezone.timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=q, item=item, quantity=1)
    QuestReward.objects.create(quest=q, coins=500)
    return q


@pytest.fixture
def quest_c(club, item, reward_item):
    q = Quest.objects.create(
        club=club,
        name="Ready Quest C",
        start_date=timezone.localdate() - timezone.timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=q, item=item, quantity=1)
    QuestReward.objects.create(quest=q, coins=250)
    return q


# ---------------------------------------------------------------------------
# Button visibility
# ---------------------------------------------------------------------------


def test_button_shown_with_two_ready(login, player, character, quest_a, quest_b, item, give):
    """Two ready quests: button shows."""
    give(character, item, 2)
    c = login(player)
    body = _body(c)
    assert 'action="/c/club-a/quests/turn-in-all/"' in body
    assert "Turn in all ready quests (2)" in body


def test_button_hidden_with_one_ready(login, player, character, quest_a, item, give):
    """One ready quest: no button."""
    give(character, item, 1)
    c = login(player)
    body = _body(c)
    assert "turn-in-all" not in body


def test_button_hidden_with_zero_ready(login, player, character, quest_a, item):
    """Zero ready quests: no button."""
    c = login(player)
    body = _body(c)
    assert "turn-in-all" not in body


def test_button_hidden_dead_character(login, player, character, quest_a, quest_b, item, give):
    """Dead character: no button."""
    give(character, item, 2)
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    c = login(player)
    body = _body(c)
    assert "turn-in-all" not in body


def test_button_hidden_archived_character(login, player, character, quest_a, quest_b, item, give):
    """Archived character: no button."""
    give(character, item, 2)
    character.archived_at = timezone.now()
    character.save(update_fields=["archived_at"])
    c = login(player)
    body = _body(c)
    assert "turn-in-all" not in body


# ---------------------------------------------------------------------------
# Happy path: POST turns in all ready quests
# ---------------------------------------------------------------------------


def test_turn_in_all_creates_completions(
    login, player, character, quest_a, quest_b, quest_c, item, give
):
    """Three ready quests: three QuestCompletion rows, redirect to index."""
    give(character, item, 3)
    c = login(player)
    before = QuestCompletion.objects.count()
    r = c.post(_url("turn_in_all"), follow=True)
    assert r.request["PATH_INFO"] == _url("index")
    assert QuestCompletion.objects.count() == before + 3
    assert QuestCompletion.objects.filter(quest=quest_a, character=character).count() == 1
    assert QuestCompletion.objects.filter(quest=quest_b, character=character).count() == 1
    assert QuestCompletion.objects.filter(quest=quest_c, character=character).count() == 1


def test_turn_in_all_deducts_requirements(login, player, character, quest_a, quest_b, item, give):
    """Requirements are deducted once per quest."""
    give(character, item, 2)
    before = item_quantities(character)
    c = login(player)
    c.post(_url("turn_in_all"))
    after = item_quantities(character)
    assert after.get(item.pk, 0) == before[item.pk] - 2


def test_turn_in_all_credits_rewards_once_each(
    login, player, character, quest_a, quest_b, item, give
):
    """Rewards credited once per quest."""
    give(character, item, 2)
    before = coin_balance(character)
    c = login(player)
    c.post(_url("turn_in_all"))
    # Quest A: 1000 gp, Quest B: 500 gp
    assert coin_balance(character) == before + 1500


# ---------------------------------------------------------------------------
# Toast: one message lists every reward
# ---------------------------------------------------------------------------


def test_toast_lists_all_rewards(login, player, character, quest_a, quest_b, item, give):
    """One success message contains every quest name and reward label."""
    give(character, item, 2)
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    assert quest_a.name in body
    assert quest_b.name in body
    assert "wm-message-toast" in body


def test_turn_in_all_htmx(login, player, character, quest_a, quest_b, item, give):
    """HTMX: 204, no redirect, HX-Trigger has toast and questCompleted."""
    give(character, item, 2)
    c = login(player)
    r = c.post(_url("turn_in_all"), HTTP_HX_Request="true")
    assert r.status_code == 204
    assert "HX-Redirect" not in r
    trigger = json.loads(r["HX-Trigger"])
    assert trigger["toast"]["type"] == "success"
    assert trigger["questCompleted"] is True
    assert trigger["toast"]["message"].endswith("turned in 2 quests.")


def test_toast_plain_post_no_escaped_semicolon(
    login, player, character, quest_a, quest_b, item, give
):
    """Plain POST: toast on index shows no escaped semicolon and names all quests."""
    give(character, item, 2)
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    # Toast rendered via data-message attribute - no \u003B sequence
    assert "\\u003b" not in body.lower()
    assert "Ready Quest A" in body
    assert "Ready Quest B" in body
    assert "10 gp" in body
    assert "5 gp" in body


# ---------------------------------------------------------------------------
# Fanfare: after follow-up GET
# ---------------------------------------------------------------------------


def test_fanfare_appears_once(login, player, character, quest_a, quest_b, item, give):
    """After follow-up GET, data-fanfare appears exactly once."""
    give(character, item, 2)
    c = login(player)
    c.post(_url("turn_in_all"))
    body = _body(c)
    assert body.count("data-fanfare") == 1
    # Two coin-only rewards: no item cards, one coins card holding 10 gp + 5 gp
    assert body.count("data-wm-reveal-item") == 0
    assert body.count("data-wm-coins-cp=") == 1


def test_fanfare_title_quests_list(login, player, character, quest_a, quest_b, item, give):
    """Celebration title lists all quest names."""
    give(character, item, 2)
    c = login(player)
    c.post(_url("turn_in_all"))
    body = _body(c)
    assert "2 quests complete" in body
    assert "<strong>Ready Quest A</strong>: " in body
    assert "<strong>Ready Quest B</strong>: " in body
    assert f"{character.name} turned them in." in body


@pytest.mark.story("U1019")
def test_fanfare_title_one_finished_keeps_name(
    login, player, character, quest_a, quest_b, item, give
):
    """Two ready, one finishes (shared item): heading is the single-quest form."""
    QuestRequirement.objects.filter(quest=quest_a).update(quantity=2)
    QuestRequirement.objects.filter(quest=quest_b).update(quantity=2)
    give(character, item, 3)
    c = login(player)
    c.post(_url("turn_in_all"))
    body = _body(c)
    assert "quests complete" not in body
    assert "Quest complete: Ready Quest" in body


@pytest.mark.story("U1019")
def test_celebration_without_quest_lines_still_lists_names(
    login, player, character, quest_a, quest_b, item, give
):
    """A session set before the deploy has no quest_lines."""
    give(character, item, 2)
    c = login(player)
    c.post(_url("turn_in_all"))
    session = c.session
    session["quest_celebration"].pop("quest_lines")
    session.save()
    body = _body(c)
    assert "2 quests complete" in body
    assert "<strong>Ready Quest A</strong>" in body


@pytest.mark.story("U1019")
def test_same_item_from_two_quests_is_one_card(
    login, player, character, quest_a, quest_b, item, reward_item, give
):
    """The same reward item from two quests shows one card with the total."""
    QuestReward.objects.create(quest=quest_a, item=reward_item, quantity=1)
    QuestReward.objects.create(quest=quest_b, item=reward_item, quantity=1)
    give(character, item, 2)
    c = login(player)
    c.post(_url("turn_in_all"))
    body = _body(c)
    assert body.count("data-wm-reveal-item") == 1
    assert "×2" in body or "x2" in body or ">2<" in body


# ---------------------------------------------------------------------------
# Failure: shared item, first finishes, second named
# ---------------------------------------------------------------------------


def test_failure_names_quest_and_others_still_finish(
    login, player, character, quest_a, quest_b, item, give
):
    """Two quests share an item: have 3, each needs 2. First finishes, second named."""
    QuestRequirement.objects.filter(quest=quest_a).update(quantity=2)
    QuestRequirement.objects.filter(quest=quest_b).update(quantity=2)
    give(character, item, 3)

    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()

    # One completion only
    assert QuestCompletion.objects.filter(character=character).count() == 1
    # Second quest named in error
    assert quest_b.name in body or quest_a.name in body
    assert "Missing" in body


# ---------------------------------------------------------------------------
# Blocks: dead, archived, inventory lock
# ---------------------------------------------------------------------------


def test_blocks_dead_character(login, player, character, quest_a, quest_b, item, give):
    """Dead character: zero completions, error shows reason."""
    give(character, item, 2)
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    assert QuestCompletion.objects.count() == 0
    assert "died" in body.lower()


def test_blocks_archived_character(login, player, character, quest_a, quest_b, item, give):
    """Archived character: zero completions, error shows reason."""
    give(character, item, 2)
    character.archived_at = timezone.now()
    character.save(update_fields=["archived_at"])
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    assert QuestCompletion.objects.count() == 0
    assert "archived" in body.lower()


def test_blocks_inventory_lock(login, player, character, quest_a, quest_b, item, give, monkeypatch):
    """Inventory lock (monkeypatched buy_block_reason): zero completions, reason shown."""
    give(character, item, 2)
    monkeypatch.setattr("player_characters.life.buy_block_reason", lambda c: "inventory locked")
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    assert QuestCompletion.objects.count() == 0
    assert "inventory locked" in body


def test_button_hidden_when_inventory_locked(
    login, player, character, quest_a, quest_b, item, give, monkeypatch
):
    """Inventory lock: button hidden."""
    give(character, item, 2)
    monkeypatch.setattr("player_characters.life.buy_block_reason", lambda c: "inventory locked")
    c = login(player)
    body = _body(c)
    assert "turn-in-all" not in body


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_turn_in_all_get_405(login, player, character, quest_a, quest_b, item, give):
    """GET on turn-in-all returns 405."""
    c = login(player)
    r = c.get(_url("turn_in_all"))
    assert r.status_code == 405


def test_turn_in_all_no_ready_quests(login, player, character, quest_a, item, give):
    """No ready quests: error message, no completions."""
    c = login(player)
    r = c.post(_url("turn_in_all"), follow=True)
    body = r.content.decode()
    assert "No quests are ready to turn in" in body
    assert QuestCompletion.objects.count() == 0


def test_turn_in_all_other_club_quest_not_turned_in(
    login, player, character, quest_a, other_club_quest, item, give
):
    """Quest of another club is never turned in."""
    give(character, item, 2)
    c = login(player)
    c.post(_url("turn_in_all"))
    assert QuestCompletion.objects.filter(quest=other_club_quest).count() == 0
    assert QuestCompletion.objects.filter(quest=quest_a, character=character).count() == 1


# ---------------------------------------------------------------------------
# Single turn-in unchanged
# ---------------------------------------------------------------------------


def test_single_turn_in_unchanged(login, player, quest, character, item, give):
    """Single turn-in still shows old Quest complete: title and toast."""
    give(character, item, 2)
    c = login(player)
    r = c.post(_url("turn_in", quest.pk), follow=True)
    body = r.content.decode()
    assert "Quest complete:" in body
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1


@pytest.mark.story("U967")
def test_turn_in_all_form_has_hx_post_and_plain_post_redirects(
    login, player, character, quest_a, quest_b, item, give
):
    give(character, item, 2)
    c = login(player)
    body = c.get(_url("index")).content.decode()
    assert f'hx-post="{_url("turn_in_all")}"' in body
    r = c.post(_url("turn_in_all"))
    assert r.status_code == 302
    assert r["Location"] == _url("index")


@pytest.mark.story("U967")
def test_turn_in_all_htmx_partial_failure_is_a_warning(
    login, player, character, quest_a, quest_b, item, give
):
    QuestRequirement.objects.filter(quest=quest_a).update(quantity=2)
    QuestRequirement.objects.filter(quest=quest_b).update(quantity=2)
    give(character, item, 3)
    c = login(player)
    r = c.post(_url("turn_in_all"), HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    assert "HX-Redirect" not in r
    toast = json.loads(r["HX-Trigger"])["toast"]
    assert toast["type"] == "warning"
    assert "Could not turn in:" in toast["message"]
