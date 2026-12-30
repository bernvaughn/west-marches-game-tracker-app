"""Browser checks for the explain control on the play copy. Run with ``-m browser``."""

import pytest

from accounts.models import Membership
from core.stat_help import STAT_HELP
from play_tracker.tests import factories
from play_tracker.tests.test_play_tabs_browser import CLIPPED, _open, _session_id


@pytest.mark.browser
@pytest.mark.story("U987")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_control_opens_without_moving_cells(
    transactional_db, live_server, club, player, width, scheme
):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            page.emulate_media(color_scheme=scheme)
            toggle = page.locator("[data-pc-ref-toggle]")
            if toggle.is_visible():
                toggle.click()
            boxes = "els => els.map(e => JSON.stringify(e.getBoundingClientRect()))"
            before = page.eval_on_selector_all(".wm-pc-ref-cell", boxes)
            assert page.eval_on_selector_all(".wm-pc-ref-cell", CLIPPED) == []
            page.get_by_role("button", name="What is AC?").click()
            bubble = page.locator(".wm-explain-bubble:visible")
            assert bubble.inner_text().strip() == STAT_HELP["ac"][1]
            box = bubble.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= width
            assert page.eval_on_selector_all(".wm-pc-ref-cell", boxes) == before
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U987")
def test_control_works_after_a_tracker_action(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 390)
        try:
            page.fill("#pc-amount", "1")
            page.get_by_role("button", name="Damage").click()
            page.wait_for_load_state("networkidle")
            page.get_by_role("tab", name="Stats").click()
            page.get_by_role("button", name="What is Skill?").click()
            assert page.locator(".wm-explain-bubble:visible").count() == 1
            page.mouse.click(5, 5)
            assert page.locator(".wm-explain-bubble:visible").count() == 0
        finally:
            browser.close()
