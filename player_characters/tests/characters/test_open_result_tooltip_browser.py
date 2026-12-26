"""Browser test: no tooltip is left on the page after the pack result pop-up closes (U1556)."""

import pytest
from django.urls import reverse

from accounts.models import User
from items.models import Item
from items.tests.factories import add_slot, make_container
from ledger.services import Line, record
from player_characters.models import Character
from player_characters.tests.characters.test_container_fanfare_browser import (
    DEMO_CLUB_SLUG,
    MODAL_CONTENT,
    _seed_demo,
    _session_id,
)

# A phone keeps hover and focus on the tapped button. Headless Chromium sends a fake mouse
# move that hides the tooltip, so do mouseover, focus and click in one tick instead.
HOLD_AND_CLICK = """
(sel) => {
  var b = document.querySelector(sel);
  b.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  b.focus();
  b.click();
}
"""


@pytest.mark.browser
@pytest.mark.story("U1556")
@pytest.mark.parametrize("selector", ["[data-wm-open-done]", "#app-modal .modal-header .btn-close"])
def test_no_tooltip_left_after_popup_closes(selector, transactional_db, live_server):
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)
    container = make_container(character.club, "Test Pack")
    sword = Item.objects.create(club=character.club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)
    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, bypass_csp=True
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            row = page.locator('tr:has-text("Test Pack")')
            row.wait_for()
            row.locator(".wm-row-menu-toggle").click()
            row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)
            page.wait_for_selector(selector, state="visible", timeout=5000)

            # Bootstrap ignores hide() while the fade-in runs.
            page.wait_for_timeout(800)
            page.evaluate(HOLD_AND_CLICK, selector)
            page.wait_for_function(
                "!document.querySelector('#app-modal').classList.contains('show')", timeout=5000
            )
            page.wait_for_timeout(500)
            assert page.evaluate("document.querySelectorAll('.tooltip').length") == 0

            page.locator('[data-wm-tab-key="overview"]').click()
            page.wait_for_timeout(300)
            assert page.evaluate("document.querySelectorAll('.tooltip').length") == 0
        finally:
            browser.close()
