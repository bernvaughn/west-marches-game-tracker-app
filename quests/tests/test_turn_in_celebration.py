"""Tests for the quest turn-in celebration (Q6).

A successful turn-in stores a one-shot celebration in the session that the
quest board index renders as a panel reusing the loot fanfare markup.
Failed turn-ins never celebrate. The panel animates via container_fanfare.js
(replay button, sound off by default, reduced motion respected).
"""

import json
import time
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from accounts.models import Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, SelectedCharacter
from quests.models import Quest, QuestRequirement, QuestReward

DEMO_CLUB_SLUG = "demo"
FANFARE = "[data-fanfare]"
REVEAL_ITEM = "[data-wm-reveal-item]"
REPLAY_BUTTON = "[data-wm-fanfare-replay]"
SOUND_TOGGLE = "[data-wm-fanfare-sound]"

# Strict visibility check: every reveal item really occupies space, the fanfare
# is no longer armed, and the reveal row is not hidden. Replaces the old
# computed-style check, which passed even while the reveal parent was
# `display: none` (getComputedStyle reports opacity/transform on hidden nodes).
REVEAL_VISIBLE = (
    "(function () {"
    "  var fanfare = document.querySelector('[data-fanfare]');"
    "  var reveal = document.querySelector('[data-wm-reveal]');"
    "  var items = Array.from(document.querySelectorAll('[data-wm-reveal-item]'));"
    "  if (!fanfare || !reveal || !items.length) return false;"
    "  if (fanfare.classList.contains('wm-fanfare--armed')) return false;"
    "  if (getComputedStyle(reveal).display === 'none') return false;"
    "  return items.every(function (el) {"
    "    var r = el.getBoundingClientRect();"
    "    return r.width > 0 && r.height > 0;"
    "  });"
    "})()"
)


def _url(name, *args):
    return reverse(f"quests:{name}", args=["club-a", *args])


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _turn_in(client, quest, character, *, htmx=False):
    headers = {"HTTP_HX-Request": "true"} if htmx else {}
    return client.post(_url("turn_in", quest.pk), {"character": character.pk}, **headers)


def _assert_panel(body, quest, character, names, coins_cp=None):
    """The panel shows one reward card per item name, plus a coins card when coins_cp is set."""
    assert "data-fanfare" in body
    assert "data-wm-reveal" in body
    assert "data-wm-live" in body
    assert body.count("data-wm-reveal-item") == len(names)
    assert quest.name in body
    assert character.name in body
    assert "Quest complete:" in body
    assert "js/container_fanfare.js" in body
    assert "css/container_fanfare.css" in body
    assert 'id="quest-celebration"' in body
    for name in names:
        assert f'<span class="wm-reward-card__name">{name}</span>' in body
    if coins_cp is None:
        assert "data-wm-coins-cp" not in body
    else:
        assert f'data-wm-coins-cp="{coins_cp}"' in body


def _assert_no_console_csp(messages):
    csp = [m for m in messages if "content security policy" in m.lower()]
    assert not csp, csp


# ---------------------------------------------------------------------------
# Server-side markup tests
# ---------------------------------------------------------------------------


@pytest.mark.story("Q6")
def test_success_shows_celebration_panel(login, player, quest, character, item, give):
    """Item + coin rewards: panel with one reveal row per reward, fanfare assets linked."""
    give(character, item, 2)
    client = login(player)
    r = _turn_in(client, quest, character)
    assert r.status_code == 302
    assert r["Location"] == _url("index")

    body = client.get(_url("index")).content.decode()
    _assert_panel(body, quest, character, ["Healing potion"], coins_cp=1000)
    # The turn-in toast stays, now shown as a toast on the board.
    assert "wm-message-toast" in body
    assert f"{character.name} completed {quest.name}." in body


@pytest.mark.story("Q6")
def test_success_htmx_shows_celebration_panel(login, player, quest, character, item, give):
    """HTMX turn-in: 204 + HX-Redirect to the index, toast trigger kept, panel on the next load."""
    give(character, item, 2)
    client = login(player)
    r = _turn_in(client, quest, character, htmx=True)
    assert r.status_code == 204
    assert r["HX-Redirect"] == _url("index")
    trigger = json.loads(r["HX-Trigger"])
    assert set(trigger) == {"toast", "questCompleted"}
    assert trigger["toast"]["type"] == "success"
    assert trigger["toast"]["message"] == (
        f"✦ {character.name} completed {quest.name}! Reward: 10 gp, 1 Healing potion"
    )
    assert trigger["questCompleted"] is True

    body = client.get(_url("index")).content.decode()
    _assert_panel(body, quest, character, ["Healing potion"], coins_cp=1000)
    assert "wm-message-toast" in body
    assert trigger["toast"]["message"] in body


@pytest.mark.story("U967")
def test_quest_page_htmx_post_still_redirects(login, player, quest, character, item, give):
    give(character, item, 2)
    r = _turn_in(login(player), quest, character, htmx=True)
    assert r["HX-Redirect"] == _url("index")


@pytest.mark.story("U967")
def test_board_htmx_celebration_shows_once(login, player, quest, character, item, give):
    give(character, item, 2)
    client = login(player)
    r = client.post(_url("turn_in", quest.pk), {"from": "board"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    first = client.get(_url("index")).content.decode()
    assert 'id="quest-celebration"' in first
    assert "data-fanfare" in first
    second = client.get(_url("index")).content.decode()
    assert 'id="quest-celebration"' in second
    assert "data-fanfare" not in second


@pytest.mark.story("U967")
def test_board_reload_selects_board_and_celebration(login, player, quest, character, item, give):
    body = login(player).get(_url("index")).content.decode()
    assert 'hx-select=".wm-board"' in body
    assert 'hx-select-oob="#quest-celebration"' in body


@pytest.mark.story("Q6")
def test_coin_only_reward_still_celebrates(login, player, quest, character, item, give):
    """A coin-only reward still celebrates: the coins card and no item cards."""
    quest.rewards.all().delete()
    QuestReward.objects.create(quest=quest, coins=500)
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)

    body = client.get(_url("index")).content.decode()
    _assert_panel(body, quest, character, [], coins_cp=500)
    assert "5 gp" in body


@pytest.mark.story("U976")
def test_item_card_has_tier_and_quantity(login, player, quest, character, item, give, reward_item):
    """A stacked reward shows xN and a rare item gets the glow tier."""
    reward_item.rarity = "rare"
    reward_item.save()
    quest.rewards.filter(item=reward_item).update(quantity=3)
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)
    body = client.get(_url("index")).content.decode()
    assert '<span class="wm-reward-card__qty">x3</span>' in body
    assert 'data-wm-rarity="glow"' in body
    assert 'data-wm-announce="3 Healing potion"' in body


@pytest.mark.story("U976")
def test_session_holds_ids_and_numbers_only(login, player, quest, character, item, give):
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)
    stored = client.session["quest_celebration"]
    assert "rows" not in stored
    assert stored["coins"] == 1000
    assert stored["points"] == 0
    assert [qty for _pk, qty in stored["items"]] == [1]
    assert "Healing potion" not in json.dumps(stored)


@pytest.mark.story("U976")
def test_deleted_item_is_skipped_and_empty_panel_hidden(login, player, quest, character):
    client = login(player)
    session = client.session
    session["quest_celebration"] = {
        "club": character.club.slug,
        "quest": quest.name,
        "character": character.name,
        "coins": 0,
        "items": [[999999, 1]],
        "points": 0,
    }
    session.save()
    body = client.get(_url("index")).content.decode()
    assert "data-fanfare" not in body


@pytest.mark.story("U976")
def test_downtime_points_card_only_when_downtime_on(login, player, quest, character, item, give):
    from accounts.features import feature_enabled

    QuestReward.objects.create(quest=quest, downtime_points=3)
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)
    stored_points = client.session["quest_celebration"]["points"]
    body = client.get(_url("index")).content.decode()
    if feature_enabled(character.club, "downtime"):
        assert stored_points == 3
        assert 'data-wm-announce="3 Downtime points"' in body
    else:
        assert stored_points == 0
        assert "Downtime points" not in body


@pytest.mark.story("U976")
def test_old_rows_celebration_still_renders(login, player, quest, character):
    client = login(player)
    session = client.session
    session["quest_celebration"] = {
        "club": character.club.slug,
        "quest": "Old quest",
        "character": character.name,
        "rows": [{"symbol": "💰", "label": "5 gp"}],
    }
    session.save()
    body = client.get(_url("index")).content.decode()
    assert "Quest complete: Old quest" in body
    assert "5 gp" in body


@pytest.mark.story("Q6")
def test_no_rewards_no_panel_no_crash(login, player, quest, character, item, give):
    """A quest with no rewards: no panel, and the turn-in still succeeds."""
    quest.rewards.all().delete()
    give(character, item, 2)
    client = login(player)
    r = _turn_in(client, quest, character)
    assert r.status_code == 302
    assert client.session.get("quest_celebration") is None

    body = client.get(_url("index")).content.decode()
    assert "data-fanfare" not in body
    assert "Quest complete:" not in body


@pytest.mark.story("Q6")
def test_failed_turn_in_does_not_celebrate(
    login, player, quest, character, ended_quest, other_player, give
):
    """Missing items, a not-live quest, and no character: no panel on the index."""
    client = login(player)

    # Missing items: error, no completion, no celebration on the next index load.
    r = _turn_in(client, quest, character)
    assert r.status_code == 302
    assert client.session.get("quest_celebration") is None
    assert "data-fanfare" not in client.get(_url("index")).content.decode()

    # Not live: redirects straight to the index, still no celebration.
    r = client.post(_url("turn_in", ended_quest.pk), {"character": character.pk})
    assert r.status_code == 302
    assert r["Location"] == _url("index")
    assert "data-fanfare" not in client.get(_url("index")).content.decode()

    # No character for the member: error, no celebration.
    other_client = login(other_player)
    assert other_client.session.get("quest_celebration") is None
    _turn_in(other_client, quest, character)
    assert "data-fanfare" not in other_client.get(_url("index")).content.decode()


@pytest.mark.story("Q6")
def test_celebration_is_one_shot(login, player, quest, character, item, give):
    """The panel shows once: a reload of the index does not replay it."""
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)
    assert "data-fanfare" in client.get(_url("index")).content.decode()
    assert "data-fanfare" not in client.get(_url("index")).content.decode()


@pytest.mark.story("Q6")
def test_club_mismatch_ignored(login, player, quest, character):
    """A celebration stored for another club is dropped on the index."""
    client = login(player)
    client.session["quest_celebration"] = {
        "club": "other-club",
        "quest": "Other quest",
        "character": "Someone",
        "coins": 500,
        "items": [],
        "points": 0,
    }
    client.session.save()

    body = client.get(_url("index")).content.decode()
    assert client.session.get("quest_celebration") is None
    assert "data-fanfare" not in body
    assert "Quest complete:" not in body


@pytest.mark.story("Q6")
def test_panel_markup_has_no_inline_style_or_script(login, player, quest, character, item, give):
    """CSP hygiene: the panel has no inline style attribute and no script block."""
    give(character, item, 2)
    client = login(player)
    _turn_in(client, quest, character)
    body = client.get(_url("index")).content.decode()

    start = body.index('<section class="wm-quest-celebration"')
    end = body.index("</section>", start) + len("</section>")
    panel = body[start:end]

    assert "<script" not in panel
    assert "style=" not in panel
    fanfare_start = panel.index("<div data-fanfare")
    fanfare_end = panel.index(">", fanfare_start)
    assert "aria-hidden" not in panel[fanfare_start:fanfare_end]


# ---------------------------------------------------------------------------
# Browser test: replay control and sound off by default
# ---------------------------------------------------------------------------


@pytest.mark.browser
@pytest.mark.story("Q6")
def test_turn_in_celebration_replay_and_sound_off(transactional_db, live_server):
    """Ready quest turn-in celebrates; replay works without POST, sound off by default."""
    _seed_demo()
    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    character.starting_items_marked_done_at = timezone.now()
    character.save(update_fields=["starting_items_marked_done_at"])
    session_id = _session_id(user)

    club = character.club
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    potion = Item.objects.create(club=club, name="Healing potion", symbol="🧪", value_cp=5000)
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club,
        name="Browser Celebration Quest",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=quest, item=rope, quantity=1)
    QuestReward.objects.create(quest=quest, coins=200)
    QuestReward.objects.create(quest=quest, item=potion, quantity=1)
    record(character, "award", [Line(item=rope, quantity=1)], actor=user)

    # Make sure the turn-in page acts as this character.
    membership = Membership.objects.get(user=user, club=club)
    SelectedCharacter.objects.update_or_create(
        membership=membership, defaults={"character": character}
    )

    detail_url = reverse("quests:detail", args=[DEMO_CLUB_SLUG, quest.pk])
    index_url = reverse("quests:index", args=[DEMO_CLUB_SLUG])

    console_messages = []
    page_errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.on("console", lambda msg: console_messages.append(msg.text()))
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")

            turn_in = page.locator(f'button:has-text("Turn in as {character.name}")')
            turn_in.wait_for(state="visible", timeout=5000)

            post_requests = []
            page.on(
                "request", lambda req: post_requests.append(req) if req.method == "POST" else None
            )

            turn_in.click()

            # HTMX returns 204 + HX-Redirect: the browser lands on the quest board.
            page.wait_for_url(live_server.url + index_url)
            page.wait_for_load_state("networkidle")

            fanfare = page.locator(FANFARE)
            fanfare.wait_for(timeout=5000)

            panel = page.locator(FANFARE)
            assert quest.name in panel.locator("h2").text_content()
            assert character.name in panel.text_content()

            # Celebration row shows formatted coin amount (copper converted to gp).
            assert "2 gp" in panel.text_content()
            assert "Healing potion" in panel.text_content()

            # Toast shows the same reward amount as the board.
            toast_msg = page.locator(".wm-toast-message")
            toast_msg.wait_for(state="visible", timeout=5000)
            assert "Reward: 2 gp, 1 Healing potion" in toast_msg.text_content()

            replay = page.locator(REPLAY_BUTTON)
            sound = page.locator(SOUND_TOGGLE)
            assert replay.count() == 1
            assert sound.count() == 1
            assert sound.get_attribute("role") == "switch"
            assert sound.get_attribute("aria-checked") == "false"

            # Wait for the initial animation to finish: every reveal item
            # really visible (not just opacity/transform on a hidden node).
            _wait_for(page, REVEAL_VISIBLE)

            # Replay re-animates without posting to the server.
            requests = []
            page.on("request", requests.append)
            replay.click()
            _wait_for(page, REVEAL_VISIBLE)
            assert requests == []

            _assert_no_console_csp(console_messages)
            assert not page_errors, page_errors
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U967")
def test_board_turn_in_updates_in_place(transactional_db, live_server):
    """Turn in from the board: the URL stays, the panel and toast show, focus moves."""
    _seed_demo()
    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    character.starting_items_marked_done_at = timezone.now()
    character.save(update_fields=["starting_items_marked_done_at"])
    session_id = _session_id(user)
    club = character.club
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club,
        name="Board In Place Quest",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=quest, item=rope, quantity=1)
    QuestReward.objects.create(quest=quest, coins=200)
    record(character, "award", [Line(item=rope, quantity=1)], actor=user)
    membership = Membership.objects.get(user=user, club=club)
    SelectedCharacter.objects.update_or_create(
        membership=membership, defaults={"character": character}
    )
    index_url = live_server.url + reverse("quests:index", args=[DEMO_CLUB_SLUG])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(index_url)
            page.wait_for_load_state("networkidle")
            page.evaluate("window.__noReload = true")
            page.locator(f'button:has-text("Turn in as {character.name}")').click()
            page.locator(FANFARE).wait_for(timeout=5000)
            assert page.url == index_url
            assert page.evaluate("window.__noReload === true")
            assert "2 gp" in page.locator(FANFARE).text_content()
            page.locator(".wm-toast-message").wait_for(state="visible", timeout=5000)
            _wait_for(page, "document.activeElement.id === 'quest-celebration-title'")
            page.reload()
            page.wait_for_load_state("networkidle")
            assert page.locator(FANFARE).count() == 0
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U976")
def test_cards_show_at_once_with_reduced_motion(transactional_db, live_server):
    """With reduced motion every reward card is visible as soon as the panel shows."""
    _seed_demo()
    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    character.starting_items_marked_done_at = timezone.now()
    character.save(update_fields=["starting_items_marked_done_at"])
    session_id = _session_id(user)
    club = character.club
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    potion = Item.objects.create(club=club, name="Healing potion", symbol="🧪", value_cp=5000)
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club,
        name="Reduced Motion Quest",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )
    QuestRequirement.objects.create(quest=quest, item=rope, quantity=1)
    QuestReward.objects.create(quest=quest, coins=200)
    QuestReward.objects.create(quest=quest, item=potion, quantity=2)
    record(character, "award", [Line(item=rope, quantity=1)], actor=user)
    membership = Membership.objects.get(user=user, club=club)
    SelectedCharacter.objects.update_or_create(
        membership=membership, defaults={"character": character}
    )
    index_url = live_server.url + reverse("quests:index", args=[DEMO_CLUB_SLUG])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 800}, reduced_motion="reduce"
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(index_url)
            page.wait_for_load_state("networkidle")
            page.locator(f'button:has-text("Turn in as {character.name}")').click()
            page.locator(FANFARE).wait_for(timeout=5000)
            assert page.locator(".wm-reward-card").count() == 2
            assert page.locator(REVEAL_ITEM).count() == 1
            assert page.evaluate(REVEAL_VISIBLE)
            assert page.locator("[data-wm-coins-text]").is_visible()
        finally:
            browser.close()


@pytest.mark.story("U1017")
def test_single_quest_heading_holds_full_name_and_title(login, player, quest, character):
    client = login(player)
    session = client.session
    session["quest_celebration"] = {
        "club": character.club.slug,
        "quest": "A very long quest name " * 6,
        "character": character.name,
        "rows": [{"symbol": "💰", "label": "5 gp"}],
    }
    session.save()
    body = client.get(_url("index")).content.decode()
    assert 'id="quest-celebration-title" title="A very long quest name' in body
    assert "Quest complete: A very long quest name" in body
