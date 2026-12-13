import pytest
from django.urls import reverse

from downtime import services
from downtime.models import (
    AdventureRun,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimeResult,
)
from ledger import services as ledger
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("D2")]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


def form_data(**over):
    data = {
        "name": "Fishing",
        "description": "Cast a line.",
        "cost": "2",
        "start_date": "",
        "end_date": "",
        "entries-TOTAL_FORMS": "1",
        "entries-INITIAL_FORMS": "0",
        "entries-MIN_NUM_FORMS": "0",
        "entries-MAX_NUM_FORMS": "1000",
        "entries-0-label": "Trout",
        "entries-0-weight": "3",
        "entries-0-order": "0",
        "entries-0-coins_pp": "",
        "entries-0-coins_gp": "1",
        "entries-0-coins_sp": "",
        "entries-0-coins_cp": "",
        "entries-0-items-TOTAL_FORMS": "1",
        "entries-0-items-INITIAL_FORMS": "0",
        "entries-0-items-MIN_NUM_FORMS": "0",
        "entries-0-items-MAX_NUM_FORMS": "1000",
        "entries-0-items-0-item": "",
        "entries-0-items-0-quantity": "1",
    }
    data.update(over)
    return data


# ---- admin ----


def test_admin_creates_action_with_entry_and_item(login, club, club_admin, item):
    data = form_data(**{"entries-0-items-0-item": str(item.pk)})
    r = login(club_admin).post(url("action_new", club), data)
    assert r.status_code == 302
    action = DowntimeAction.objects.get(name="Fishing")
    entry = action.entries.get()
    assert entry.weight == 3 and entry.coins == 100
    assert entry.items.get().item == item


def test_form_shows_chance_percent(login, club, club_admin, action, entries):
    body = login(club_admin).get(url("action_edit", club, action.pk)).content.decode()
    assert "75.0%" in body and "25.0%" in body
    assert "downtime_chances.js" in body


def test_admin_edits_and_deletes_entry(login, club, club_admin, action, entries):
    c = login(club_admin)
    data = form_data(
        name="Bakery",
        **{
            "entries-TOTAL_FORMS": "2",
            "entries-INITIAL_FORMS": "2",
            "entries-0-id": str(entries[0].pk),
            "entries-0-label": "Rolls",
            "entries-0-weight": "3",
            "entries-0-order": "0",
            "entries-0-coins": "10",
            "entries-0-items-TOTAL_FORMS": "0",
            "entries-0-items-INITIAL_FORMS": "0",
            "entries-1-id": str(entries[1].pk),
            "entries-1-label": "Nothing",
            "entries-1-weight": "1",
            "entries-1-order": "1",
            "entries-1-DELETE": "on",
            "entries-1-items-TOTAL_FORMS": "0",
            "entries-1-items-INITIAL_FORMS": "0",
            "entries-0-items-0-item": "",
        },
    )
    r = c.post(url("action_edit", club, action.pk), data)
    assert r.status_code == 302, r.content.decode()[:3000]
    entries[0].refresh_from_db()
    assert entries[0].label == "Rolls"
    assert not DowntimeEntry.objects.filter(pk=entries[1].pk).exists()


def test_admin_edits_and_deletes_entry_without_items(login, club, club_admin, action):
    c = login(club_admin)
    # First create an entry to delete
    from downtime.models import DowntimeEntry

    entry = DowntimeEntry.objects.create(action=action, label="To delete", weight=1, order=0)
    data = form_data(
        name="Bakery",
        **{
            "entries-TOTAL_FORMS": "1",
            "entries-INITIAL_FORMS": "1",
            "entries-0-id": str(entry.pk),
            "entries-0-label": "Rolls",
            "entries-0-weight": "1",
            "entries-0-order": "0",
            "entries-0-DELETE": "on",
            "entries-0-items-TOTAL_FORMS": "0",
            "entries-0-items-INITIAL_FORMS": "0",
            "entries-0-items-0-item": "",
        },
    )
    r = c.post(url("action_edit", club, action.pk), data)
    assert r.status_code == 302
    # Verify the entry is deleted
    action.refresh_from_db()
    assert action.entries.count() == 0


@pytest.mark.parametrize("name", ["actions", "action_new"])
def test_non_admins_blocked(login, club, player, game_master, name):
    for user in (player, game_master):
        assert login(user).get(url(name, club)).status_code in (302, 403)


def test_non_admin_cannot_edit(login, club, player, action):
    assert login(player).get(url("action_edit", club, action.pk)).status_code in (302, 403)


def test_admin_isolation(login, club, club_admin, action, other_club_action):
    c = login(club_admin)
    body = strip_tokens(c.get(url("actions", club)).content.decode())
    assert action.name in body and "Other" not in body
    assert c.get(url("action_edit", club, other_club_action.pk)).status_code == 404


# ---- player ----


def test_player_page_lists_live_actions_only(
    login,
    club,
    player,
    character,
    action,
    entries,
    upcoming_action,
    ended_action,
    other_club_action,
):
    DowntimeEntry.objects.create(action=upcoming_action, label="x")
    DowntimeEntry.objects.create(action=ended_action, label="x")
    DowntimeEntry.objects.create(action=other_club_action, label="x")
    empty = DowntimeAction.objects.create(club=club, name="Empty one")
    body = strip_tokens(login(player).get(url("play", club)).content.decode())
    assert "Work at a bakery" in body and "75.0%" in body
    # Job list section only: chip labels ("Upcoming", "Ended", "Other") live in
    # the filter form, so check inside #downtime-jobs rather than the whole page.
    import re as _re

    jobs = _re.search(r'<div id="downtime-jobs".*?</div>', body, _re.S).group(0)
    for hidden in ("Upcoming", "Ended", "Other", empty.name):
        assert hidden not in jobs


def test_spend_redirects_to_result_and_lowers_balance(
    login,
    club,
    player,
    character,
    action,
    entries,
):
    services.award(character, 3)
    c = login(player)
    r = c.post(url("spend", club, action.pk))
    res = DowntimeResult.objects.get()
    assert r.status_code == 302 and r.url == url("result", club, res.pk)
    assert services.balance(character) == 2
    body = c.get(r.url).content.decode()
    assert res.entry.label in body
    assert ledger.coin_balance(character) in (0, 10)


def test_spend_without_points_shows_error(login, club, player, character, action, entries):
    r = login(player).post(url("spend", club, action.pk), follow=True)
    assert "enough downtime points" in r.content.decode()
    assert not DowntimeResult.objects.exists()


def test_spend_get_refused(login, club, player, character, action, entries):
    assert login(player).get(url("spend", club, action.pk)).status_code == 405


def test_other_players_result_404(login, club, player, other_player, character, action, entries):
    services.award(character, 1)
    c = login(player)
    c.post(url("spend", club, action.pk))
    res = DowntimeResult.objects.get()
    assert login(other_player).get(url("result", club, res.pk)).status_code == 404


def test_cross_club_isolation(
    login,
    club,
    other_club,
    player,
    character,
    other_club_action,
    other_club_character,
):
    DowntimeEntry.objects.create(action=other_club_action, label="x")
    services.award(character, 1)
    c = login(player)
    assert c.post(url("spend", club, other_club_action.pk)).status_code == 404
    res = DowntimeResult.objects.create(character=other_club_character, action=other_club_action)
    assert c.get(url("result", club, res.pk)).status_code == 404


def test_result_lists_items(login, club, player, character, action, entries, item):
    DowntimeEntryItem.objects.create(entry=entries[0], item=item, quantity=1)
    DowntimeEntry.objects.filter(pk=entries[1].pk).delete()
    services.award(character, 1)
    c = login(player)
    r = c.post(url("spend", club, action.pk))
    assert "Rope" in c.get(r.url).content.decode()


# ---- navigation ----


def test_topbar_quests_before_downtime(login, club, player):
    # Quests and Downtime left the top bar (U238/U239); Town sits between
    # Character and Sessions now.
    body = login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    bar = body[body.index('<nav class="site-header') :]
    bar = bar[: bar.index("</nav>")]
    assert 'aria-label="Quests"' not in bar
    assert 'aria-label="Downtime"' not in bar
    assert 'aria-label="Town"' in bar
    assert (
        bar.index('aria-label="Character"')
        < bar.index('aria-label="Town"')
        < bar.index('aria-label="Sessions"')
    )


def test_topbar_css_has_five_ranks():
    from pathlib import Path

    css = Path("static/css/components.css").read_text()
    # Ranks 2-5 each hide at a width; Dashboard (rank 1) always stays (U121).
    # Ranks 2-5 hide at progressively smaller widths: Stats, Sessions, Town,
    # Character leave the bar as it narrows.
    for i in range(2, 6):
        assert f".wm-shortcut-rank-{i} {{ display: none; }}" in css
    assert ".wm-shortcut-rank-1 { display: none; }" not in css
    assert ".wm-shortcut-rank-6 { display: none; }" not in css


@pytest.mark.story("D2")
def test_find_in_town_link_on_action_card(login, club, player, character, action):
    """Test that Find in town link appears on action cards."""
    # Ensure the action has a primary key
    assert action.pk is not None
    # Add a plain entry so the action appears in the play view
    from downtime.models import DowntimeEntry

    DowntimeEntry.objects.create(action=action, label="Test outcome", outcome=None)
    # Create a result to ensure the action is valid
    services.award(character, 1)
    # The actual test checks that the link is present in the HTML response
    body = login(player).get(url("play", club)).content.decode()
    assert "#town-downtime-" in body
    assert "Find in town" in body


def test_player_page_shows_ended_action_with_unfinished_run(
    login, club, player, character, club_admin
):
    """Test that ended actions with unfinished runs are shown on the player board."""
    from datetime import timedelta

    from django.utils import timezone

    from downtime.models import (
        AdventureChoice,
        AdventureOutcome,
        AdventurePrompt,
        DowntimeEntry,
    )

    # Create an adventure action
    adventure_action = DowntimeAction.objects.create(
        club=club,
        name="Test Adventure",
        cost=1,
        end_date=timezone.localdate() - timedelta(days=1),
    )

    # Create a root prompt
    root_prompt = AdventurePrompt.objects.create(
        action=adventure_action,
        text="Test prompt",
        order=0,
        is_root=True,
    )

    # Create an outcome
    outcome = AdventureOutcome.objects.create(action=adventure_action)

    # Create a choice leading to the outcome
    AdventureChoice.objects.create(
        prompt=root_prompt,
        label="Test choice",
        order=0,
        outcome=outcome,
        gate_kind="",
    )

    # Create an entry for the outcome
    DowntimeEntry.objects.create(
        action=adventure_action,
        outcome=outcome,
        label="Test reward",
        weight=1,
        coins=100,
    )

    # Create an unfinished run for this character on the ended action
    AdventureRun.objects.create(
        character=character,
        action=adventure_action,
        current_prompt=root_prompt,
        result=None,
    )

    # Give the character enough points
    services.award(character, 1)

    # Debug: check action properties
    assert adventure_action.is_adventure, (
        f"is_adventure should be True, got {adventure_action.is_adventure}"
    )
    assert not adventure_action.plain_entries().exists(), "plain_entries should be empty"
    assert adventure_action.prompts.filter(is_root=True).exists(), "should have root prompt"

    # The player page should show the ended action because of the unfinished run
    # Need to disable HTMX for the test to get full page context
    client = login(player)
    client.defaults["HTTP_HX_REQUEST"] = "false"
    response = client.get(url("play", club))
    body = response.content.decode()

    # Debug: check context
    cards = response.context.get("cards", [])
    for card in cards:
        if card["action"].name == adventure_action.name:
            # Use assert with message to see values
            assert card["is_adventure"] is True, (
                f"is_adventure should be True but got {card['is_adventure']}"
            )
            assert card["awards_summary"] is not None, "awards_summary should not be None"
            break
    else:
        card_names = [c["action"].name for c in cards]
        raise AssertionError(f"Adventure card not found in context. Cards: {card_names}")

    # Use a more robust extraction that handles nested divs
    start = body.find('<div id="downtime-jobs"')
    assert start != -1, "downtime-jobs div not found"
    # Find the matching closing div by counting
    depth = 0
    end = start
    for i, _ch in enumerate(body[start:], start):
        if body[i : i + 5] == "<div " or body[i : i + 4] == "<div>":
            depth += 1
        elif body[i : i + 6] == "</div>":
            depth -= 1
            if depth == 0:
                end = i + 6
                break
    jobs = body[start:end]
    assert adventure_action.name in jobs
    # Check that the action is shown with adventure controls (Start Adventure or Continue)
    # The action should have adventure controls since it's an adventure action
    assert "adventure-controls" in jobs or "Continue" in jobs
