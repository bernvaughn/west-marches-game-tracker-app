"""Browser checks for the play copy tabs at 390 and 1280 wide. Run with ``-m browser``."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories

CLIPPED = """els => els.filter(e => e.scrollWidth > e.clientWidth + 1
  || e.getBoundingClientRect().right > window.innerWidth + 1).map(e => e.textContent.trim())"""


def _session_id(player):
    client = Client()
    client.force_login(player)
    return client.cookies["sessionid"].value


def _open(pw, live_server, club, session_id, copy, width, query=""):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    path = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    page.goto(live_server.url + path + query)
    page.wait_for_load_state("networkidle")
    return browser, page


@pytest.mark.browser
@pytest.mark.story("U844")
@pytest.mark.parametrize("width", [390, 1280])
def test_tabs_and_strip_are_not_clipped(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            assert page.eval_on_selector_all(".wm-pc-ref-cell", CLIPPED) == []
            for name in ("Track", "Stats", "Spells", "Features", "Items", "Notes"):
                tab = page.get_by_role("tab", name=name)
                tab.scroll_into_view_if_needed()
                assert tab.evaluate(
                    """tab => {
                      const bounds = tab.getBoundingClientRect();
                      const rail = tab.closest('[role="tablist"]').getBoundingClientRect();
                      return bounds.left >= rail.left - 1
                        && bounds.right <= rail.right + 1
                        && tab.scrollWidth <= tab.clientWidth + 1;
                    }"""
                )
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U844")
def test_arrow_keys_move_tabs_and_reload_keeps_the_tab(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 390)
        try:
            page.get_by_role("tab", name="Track").focus()
            page.keyboard.press("ArrowRight")
            assert page.get_by_role("tab", name="Stats").get_attribute("aria-selected") == "true"
            page.get_by_role("tab", name="Stats").click()
            page.reload()
            page.wait_for_load_state("networkidle")
            assert "tab=stats" in page.url
            assert page.get_by_role("tab", name="Stats").get_attribute("aria-selected") == "true"
            assert page.get_by_role("heading", name="Saving throws").is_visible()
            page.get_by_role("tab", name="Features").focus()
            page.keyboard.press("ArrowRight")
            assert page.get_by_role("tab", name="Items").get_attribute("aria-selected") == "true"
            assert page.get_by_role("heading", name="Inventory").is_visible()
        finally:
            browser.close()
