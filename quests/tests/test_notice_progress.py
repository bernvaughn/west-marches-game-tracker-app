"""Tests for U136: quest notice progress on the board."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character
from quests.models import Quest, QuestCompletion, QuestRequirement

pytestmark = pytest.mark.story("U136")


def _index(client):
    return client.get(reverse("quests:index", args=["club-a"])).content.decode()


def _pack_url(club, character):
    return reverse("characters:print_session_pack", args=[club.slug, character.pk])


@pytest.fixture
def parchment(club):
    """Stacked item: 100 cp per 10 sheets."""
    return Item.objects.create(
        club=club,
        name="Parchment",
        is_stacked=True,
        unit_name="sheet",
        value_cp=100,
        value_units=10,
    )


def _make_quest(club, name, item, qty, **fields):
    quest = Quest.objects.create(club=club, name=name, start_date=timezone.localdate(), **fields)
    QuestRequirement.objects.create(quest=quest, item=item, quantity=qty)
    return quest


def test_short_quest_shows_have_of_need_and_more(login, player, character, quest, item, give):
    """Have 1 of 2 -> "1 of 2", "1 more", bar present, no Ready stamp."""
    give(character, item, 1)
    body = _index(login(player))
    assert "1 of 2" in body
    assert 'class="wm-notice-short"' in body
    assert "1 more" in body
    assert 'role="progressbar"' in body
    assert "Ready to turn in" not in body


def test_ready_quest_shows_full_rows_and_stamp(login, player, character, quest, item, give):
    """Have 2 of 2 -> "2 of 2", Ready stamp, no "more" paragraph."""
    give(character, item, 2)
    body = _index(login(player))
    assert "2 of 2" in body
    assert "Ready to turn in" in body
    assert 'class="wm-notice-short"' not in body


def test_done_quest_shows_done_stamp_no_progress(
    login, player, character, limited_quest, item, give
):
    """Completed limited quest -> Done stamp, no progress list."""
    QuestCompletion.objects.create(
        quest=limited_quest, character=character, date=timezone.localdate()
    )
    body = _index(login(player))
    assert "Done" in body
    assert "wm-notice-progress" not in body


def test_no_character_no_progress(login, player, quest):
    """Player without a selected character: no progress on any notice."""
    body = _index(login(player))
    assert "wm-notice-progress" not in body


def test_stacked_item_shows_unit_name(login, player, club, character, parchment, give):
    """Stacked requirement shows "have of need unit_name item"."""
    _make_quest(club, "Scribe's Task", parchment, 40)
    give(character, parchment, 20)
    body = _index(login(player))
    assert "20 of 40 sheet" in body and "Parchment" in body
    assert "wm-notice-progress" in body


def test_detail_notice_has_no_progress(login, player, character, quest, item, give):
    """Detail page notice keeps its own 'Has' table; no progress block."""
    give(character, item, 2)
    url = reverse("quests:detail", args=["club-a", quest.pk])
    body = login(player).get(url).content.decode()
    assert "wm-notice--large" in body
    assert "wm-notice-progress" not in body


def test_board_carries_questcompleted_trigger(login, player, quest):
    """The board partial still triggers a refresh after a turn-in."""
    body = _index(login(player))
    assert 'hx-trigger="questCompleted from:body"' in body


def test_index_adds_no_per_quest_query(login, player, club):
    """The index runs the same quest-related queries for 1 quest as for 3 (no N+1)."""

    def prefetch_counts():
        with CaptureQueriesContext(connection) as ctx:
            login(player).get(reverse("quests:index", args=["club-a"]))
        queries = [q["sql"] for q in ctx.captured_queries]
        return (
            sum(1 for q in queries if "quests_questrequirement" in q),
            sum(1 for q in queries if "quests_questreward" in q),
        )

    Quest.objects.create(club=club, name="First quest", start_date=timezone.localdate())
    one = prefetch_counts()
    Quest.objects.create(club=club, name="Second quest", start_date=timezone.localdate())
    Quest.objects.create(club=club, name="Third quest", start_date=timezone.localdate())
    three = prefetch_counts()
    assert one == three == (1, 1)


@pytest.mark.django_db
def test_print_pack_hides_progress(login, club, player, item):
    """Print session pack renders ready quests without a progress block."""
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Aria")
    quest = _make_quest(club, "Ready quest", item, 2)
    record(character, "award", [Line(item=item, quantity=2)], note="test award")
    body = login(player).get(_pack_url(club, character)).content.decode()
    assert quest.name in body
    assert "wm-notice-progress" not in body


def test_index_page_shows_item_names_in_notices(
    login, player, club, character, item, reward_item, give
):
    """Plain GET test asserting item names from items/_item_name.html appear in quest notices."""
    from quests.models import QuestReward

    # Create a quest with both requirements and rewards
    quest = Quest.objects.create(
        club=club, name="Test Quest", start_date=timezone.localdate() - timezone.timedelta(days=1)
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=2)
    QuestReward.objects.create(quest=quest, item=reward_item, quantity=1)
    QuestReward.objects.create(quest=quest, coins=500)

    give(character, item, 1)

    body = _index(login(player))

    # Assert requirement item name appears (rendered via items/_item_name.html in _notice.html)
    assert item.name in body
    # Assert reward item name appears (rendered via items/_item_name.html in _notice.html)
    assert reward_item.name in body
    # Assert the wm-item-symbol class appears if items have symbols
    if item.symbol:
        assert 'class="wm-item-symbol"' in body
    if reward_item.symbol:
        assert 'class="wm-item-symbol"' in body


def test_over_count_shows_capped_value_with_note(login, player, club, character, parchment, give):
    """Have 25 of 10 -> shows "10 of 10" and "(you have 25)", never "25 of 10"."""
    _make_quest(club, "Cartographer's Task", parchment, 10)
    give(character, parchment, 25)
    body = _index(login(player))
    assert "10 of 10" in body
    assert "you have 25" in body
    assert "25 of 10" not in body
    # Should show Ready stamp since requirements are met
    assert "Ready to turn in" in body


def test_met_row_has_success_class_and_check_icon(login, player, club, character, item, give):
    """Met requirement row gets wm-notice-row--met, check icon, and 'Enough' text."""
    _make_quest(club, "Wolf Hunt", item, 3)
    give(character, item, 3)
    body = _index(login(player))
    # Row has met class
    assert "wm-notice-row--met" in body
    # Check icon present (check-circle-fill from Bootstrap Icons)
    assert "check-circle-fill" in body
    # Visually-hidden "Enough" text
    assert "Enough" in body
    # Short row should NOT have met class or check icon
    assert body.count("wm-notice-row--met") == 1
    assert body.count("check-circle-fill") == 1


def test_short_row_has_no_met_class_or_check_icon(login, player, club, character, item, give):
    """Short requirement row keeps accent colour, no check icon, no 'Enough'."""
    _make_quest(club, "Wolf Hunt", item, 5)
    give(character, item, 2)
    body = _index(login(player))
    # No met class
    assert "wm-notice-row--met" not in body
    # No check icon
    assert "check-circle-fill" not in body
    # No 'Enough' text
    assert "Enough" not in body
    # Shows short count
    assert "2 of 5" in body
    # Shows "N more" paragraph
    assert "wm-notice-short" in body
    assert "3 more" in body


def test_requirement_name_appears_once_with_progress(login, player, club, character, item, give):
    """With progress, each requirement item name appears once (no duplicate Bring line)."""
    _make_quest(club, "Wolf Hunt", item, 3)
    give(character, item, 3)
    body = _index(login(player))
    # Item name should appear exactly once as visible text in the notice (in the progress row)
    # Count occurrences in the notice article only
    notice_start = body.find('class="wm-notice')
    notice_end = body.find("</article>", notice_start)
    notice_html = body[notice_start:notice_end]
    # Item name appears once as visible text (in wm-notice-req span)
    # It also appears in aria-labels (accessibility), which is correct
    # Check that there's only one wm-notice-req containing the item name
    assert notice_html.count('class="wm-notice-req"') == 1
    assert item.name in notice_html
    # No separate "Bring" dd with the item name (only the progress dd)
    assert notice_html.count("<dt>Bring</dt>") == 1
    # Two dd elements: one for Reward (empty), one for Bring (progress)
    assert notice_html.count("<dd>") == 2


def test_no_progress_notice_shows_bring_line(login, player, quest, item):
    """Notice without progress (no character) shows plain Bring line with "x"."""
    body = _index(login(player))
    # Find the notice for this quest
    notice_start = body.find(f">{quest.name}</a>")
    if notice_start == -1:
        notice_start = body.find(f">{quest.name}</h2>")
    if notice_start == -1:
        notice_start = body.find(quest.name)
    # Look for the article containing this quest
    article_start = body.rfind('class="wm-notice', 0, notice_start)
    article_end = body.find("</article>", article_start)
    notice_html = body[article_start:article_end]
    # Should have plain Bring line
    assert "<dt>Bring</dt>" in notice_html
    # Should show "x" for non-stacked item (quest fixture has qty=2)
    # The item name is wrapped in a span, so check for the pattern
    assert "2 x" in notice_html and item.name in notice_html
    # No progress list
    assert "wm-notice-progress" not in notice_html
