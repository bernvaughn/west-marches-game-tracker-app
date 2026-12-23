"""Check that the session pack's quest notices follow the item cards on one printed page."""

import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from play_tracker.tests import factories
from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = [pytest.mark.browser, pytest.mark.story("U1043")]


def _pages(page, paper):
    return len(re.findall(rb"/Type\s*/Page\b", page.pdf(format=paper)))


def _quests(club, item, count):
    for i in range(count):
        quest = Quest.objects.create(
            club=club,
            name=f"Quest {i}",
            start_date=timezone.localdate() - timedelta(days=1),
        )
        QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
        QuestReward.objects.create(quest=quest, coins=50)


def _pack_url(live_server, club, character):
    url = live_server.url + reverse("characters:print_session_pack", args=[club.slug, character.pk])
    return url + "?sheet=0&map=0"


def _open_pack(pw, url, session_id):
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
    page.route("**/todo-badges/**", lambda route: route.abort())
    assert page.goto(url).status == 200
    page.wait_for_load_state("networkidle")
    page.emulate_media(media="print")
    page.evaluate("document.fonts.ready")
    return browser, page


@pytest.mark.parametrize("extra_items, expected", [(1, 1), (8, 2)])
def test_quests_follow_cards(live_server, login, club, player, character, extra_items, expected):
    from playwright.sync_api import sync_playwright

    first = factories.potion(club, character, name="Potion 00")
    for i in range(extra_items):
        factories.potion(club, character, name=f"Potion {i + 1:02d}")
    _quests(club, first, 2)
    url = _pack_url(live_server, club, character)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open_pack(pw, url, session_id)
        try:
            assert page.get_by_role("heading", name="Quests ready to turn in").is_visible()
            for paper in ("A4", "Letter"):
                assert _pages(page, paper) == expected
        finally:
            browser.close()


def test_no_quests_prints_no_heading(live_server, login, club, player, character):
    from playwright.sync_api import sync_playwright

    factories.potion(club, character)
    url = _pack_url(live_server, club, character)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open_pack(pw, url, session_id)
        try:
            assert not page.get_by_role("heading", name="Quests ready to turn in").is_visible()
        finally:
            browser.close()
