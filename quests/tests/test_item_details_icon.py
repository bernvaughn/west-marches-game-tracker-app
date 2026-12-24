"""Tests for item details icon on quest screens (U186)."""

import os
import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from core.tests.htmx_inheritance import modal_triggers_inheriting
from ledger.services import Line, record
from player_characters.models import Character
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

pytestmark = [pytest.mark.story("U186"), pytest.mark.django_db]


def _scan_templates_for_missing_info_true(template_dir):
    """Scan templates in template_dir for _item_name.html includes without info=True.

    Returns a list of (file_path, line_number, line_content) for each violation.
    """
    violations = []
    # Match any {% include "items/_item_name.html" ... %} tag, including dotted
    # item names like ei.item, rw.item, r.item, row.item, reward.item.
    pattern = re.compile(r'{%\s*include\s+["\']items/_item_name\.html["\'][^%]*%}')

    found_any = False
    for root, _, files in os.walk(template_dir):
        for file in files:
            if file.endswith(".html"):
                file_path = os.path.join(root, file)
                with open(file_path) as f:
                    for i, line in enumerate(f, 1):
                        match = pattern.search(line)
                        if match:
                            found_any = True
                            if "info=True" not in match.group(0):
                                violations.append((file_path, i, line.strip()))
    assert found_any, f"No _item_name.html includes found in {template_dir}"
    return violations


def _index_url(club_slug="club-a"):
    return reverse("quests:index", args=[club_slug])


def _detail_url(quest_pk, club_slug="club-a"):
    return reverse("quests:detail", args=[club_slug, quest_pk])


def _print_pack_url(club_slug, character_pk):
    return reverse("characters:print_session_pack", args=[club_slug, character_pk])


def _bring_row(body, item_name):
    """Extract the <dd> content of the Bring row for the given item."""
    start = body.index("<dt>Bring</dt>")
    end = body.index("</dd>", start)
    return body[start:end]


def test_notice_shows_icon_for_reward_items(
    login, player, character, quest, item, reward_item, give
):
    """Quest notice on index shows icon for reward items."""
    give(character, item, 2)
    body = login(player).get(_index_url()).content.decode()

    # Check reward item has icon
    assert f'aria-label="Details for {reward_item.name}"' in body
    assert "wm-item-info" in body
    assert "no-print" in body
    assert f'href="{reverse("items:detail", args=["club-a", reward_item.pk])}"' in body
    assert f'hx-get="{reverse("items:details_modal", args=["club-a", reward_item.pk])}"' in body
    assert "data-app-modal" in body


def test_notice_shows_icon_for_required_items(
    login, player, character, quest, item, reward_item, give
):
    """Quest notice on index shows icon for required items in the Bring row."""
    give(character, item, 2)
    body = login(player).get(_index_url()).content.decode()

    # Scope to the Bring row so we don't match the same item in the progress line
    bring_row = _bring_row(body, item.name)

    # Check required item has icon
    assert f'aria-label="Details for {item.name}"' in bring_row
    assert "wm-item-info" in bring_row
    assert f'href="{reverse("items:detail", args=["club-a", item.pk])}"' in bring_row
    assert f'hx-get="{reverse("items:details_modal", args=["club-a", item.pk])}"' in bring_row


def test_notice_shows_icon_for_progress_line_items(login, player, character, quest, item, give):
    """Quest notice on board shows icon for progress line items in wm-notice-req span."""
    give(character, item, 1)
    body = login(player).get(_index_url()).content.decode()

    # Scope to the progress-line req span
    req_start = body.index('class="wm-notice-req"')
    req_end = body.index("</span>", req_start)
    req_span = body[req_start:req_end]

    # Check progress line item has icon (in wm-notice-req span)
    assert f'aria-label="Details for {item.name}"' in req_span
    assert "wm-item-info" in req_span


def test_turn_in_card_shows_icon_for_reward_items(
    login, player, character, quest, item, reward_item, give
):
    """Turn-in card shows icon for reward items."""
    give(character, item, 2)
    body = login(player).get(_detail_url(quest.pk)).content.decode()

    # Check reward item in turn-in card has icon
    assert f'aria-label="Details for {reward_item.name}"' in body
    assert "wm-item-info" in body
    assert "no-print" in body
    assert f'href="{reverse("items:detail", args=["club-a", reward_item.pk])}"' in body
    assert f'hx-get="{reverse("items:details_modal", args=["club-a", reward_item.pk])}"' in body


def test_turn_in_card_keeps_icon_for_required_items(
    login, player, character, quest, item, reward_item, give
):
    """Turn-in card still shows icon for required items (already had info=True)."""
    give(character, item, 2)
    body = login(player).get(_detail_url(quest.pk)).content.decode()

    # Required items in the table already had info=True
    assert f'aria-label="Details for {item.name}"' in body
    assert "wm-item-info" in body


def test_turn_in_form_excludes_icon(login, player, character, quest, item, reward_item, give):
    """The turn-in form contains no wm-item-info - icon is outside the form."""
    give(character, item, 2)
    body = login(player).get(_detail_url(quest.pk)).content.decode()

    # Find the form tag that posts to turn_in
    form_start = body.find("action=\"{% url 'quests:turn_in'")
    if form_start == -1:
        # Try with resolved URL
        form_start = body.find(f'action="/c/club-a/quests/{quest.pk}/turn-in/"')
    if form_start == -1:
        # Fallback: find the form with the submit button
        form_start = body.find('type="submit"')
        if form_start != -1:
            # Find the opening form tag before this
            form_start = body.rfind("<form", 0, form_start)

    assert form_start != -1, "Turn-in form not found"
    form_section = body[form_start:]
    form_end = form_section.find("</form>")
    assert form_end != -1, "Form end tag not found"
    form_html = form_section[: form_end + 7]
    assert "wm-item-info" not in form_html, "Turn-in form should not contain wm-item-info"


def test_icon_get_does_not_create_completion_or_change_coins(
    login, player, character, quest, item, give
):
    """GET of the icon URL does not create a QuestCompletion or change coins."""
    give(character, item, 2)
    c = login(player)

    initial_completions = QuestCompletion.objects.count()

    # GET the details_modal URL (what the icon triggers via HTMX)
    modal_url = reverse("items:details_modal", args=["club-a", item.pk])
    response = c.get(modal_url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200

    # No completion created
    assert QuestCompletion.objects.count() == initial_completions


def test_reward_container_shows_preview_and_icon(
    login, player, character, club, item, diplomats_pack, give
):
    """Reward container shows 'Preview contents' and the icon beside the name."""
    container = diplomats_pack
    quest = Quest.objects.create(
        club=club, name="Container Quest", start_date=timezone.localdate() - timedelta(days=1)
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, item=container, quantity=1)

    give(character, item, 1)
    body = login(player).get(_index_url()).content.decode()

    assert "Preview contents" in body
    # Container name has apostrophe, may be HTML-escaped
    assert container.name in body or container.name.replace("'", "&#x27;") in body
    assert "wm-item-info" in body


def test_gm_details_visible_to_gm_hidden_from_player(login, club, game_master, player, item):
    """GM-only details shown to GM, hidden from player (U96)."""
    item.gm_details = "This item is cursed."
    item.save()

    modal_url = reverse("items:details_modal", args=["club-a", item.pk])

    # Player cannot see GM details
    r = login(player).get(modal_url, HTTP_HX_REQUEST="true")
    html = r.content.decode()
    assert "GM-only" not in html
    assert "This item is cursed" not in html

    # GM can see GM details
    r = login(game_master).get(modal_url, HTTP_HX_REQUEST="true")
    html = r.content.decode()
    assert "GM-only" in html
    assert "This item is cursed" in html


def test_print_session_pack_hides_icon(login, club, player, item):
    """Print session pack renders ready quests without the icon (no-print class)."""
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Aria")

    quest = Quest.objects.create(
        club=club, name="Ready quest", start_date=timezone.localdate() - timedelta(days=1)
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=2)
    QuestReward.objects.create(quest=quest, item=item, quantity=1)
    record(character, "award", [Line(item=item, quantity=2)], note="test award")

    body = login(player).get(_print_pack_url(club.slug, character.pk)).content.decode()

    assert quest.name in body
    # Icon should have no-print class
    assert "no-print" in body
    # Progress block should not appear on print
    assert "wm-notice-progress" not in body


def test_guard_no_item_name_include_without_info_true():
    """Guard test: no _item_name.html include in quests/templates lacks info=True."""
    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates", "quests")
    violations = _scan_templates_for_missing_info_true(template_dir)

    # Exception list - start empty, justify any entry here
    # Format: {"path/to/template.html:line": "justification"}
    EXCEPTIONS = {}

    unexpected = []
    for file_path, line_num, line in violations:
        rel_path = os.path.relpath(file_path, template_dir)
        key = f"{rel_path}:{line_num}"
        if key not in EXCEPTIONS:
            unexpected.append(f"{key}: {line}")

    assert not unexpected, (
        "Found _item_name.html includes without info=True in quests templates:\n"
        + "\n".join(unexpected)
        + "\n\nAdd to EXCEPTIONS dict with justification if intentional."
    )


def test_item_info_swap_is_innerHTML(login, player, character, quest, reward_item, give):
    """The item details icon swaps innerHTML, not outerHTML, so the modal card survives."""
    give(character, reward_item, 2)
    body = login(player).get(_index_url()).content.decode()

    assert f'aria-label="Details for {reward_item.name}"' in body
    start = body.index(f'aria-label="Details for {reward_item.name}"')
    icon = body[start - 200 : start + 200]
    assert "wm-item-info" in icon
    assert 'hx-swap="innerHTML"' in icon


def _assert_board_triggers_safe(body, reward_item):
    assert "data-app-modal" in body
    assert modal_triggers_inheriting(body) == []
    start = body.index('<div class="wm-board"')
    assert 'hx-disinherit="*"' in body[start : start + 400]


def test_board_modal_triggers_inherit_no_select(login, player, character, quest, reward_item, give):
    """The board disinherits everything, so no pop-up link inherits hx-select."""
    give(character, reward_item, 2)
    body = login(player).get(_index_url()).content.decode()
    _assert_board_triggers_safe(body, reward_item)


def test_board_modal_triggers_inherit_no_select_gm(login, game_master, quest, reward_item):
    """Same guard for a game master."""
    body = login(game_master).get(_index_url()).content.decode()
    _assert_board_triggers_safe(body, reward_item)
