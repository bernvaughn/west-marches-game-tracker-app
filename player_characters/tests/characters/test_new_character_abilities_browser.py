"""Use point buy on the new-character form by keyboard at desktop and mobile widths."""

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.story("U787"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_point_buy_updates_in_place_by_keyboard(
    width, transactional_db, live_server, club, player, login
):
    from playwright.sync_api import expect, sync_playwright

    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(
                live_server.url + reverse("characters:create", kwargs={"club_slug": club.slug})
            )
            page.wait_for_function("window.htmx !== undefined")
            status = page.locator("#new-abilities-status")
            expect(status).to_have_attribute("aria-live", "polite")

            page.get_by_label("Point buy").focus()
            page.keyboard.press("Space")
            strength = page.get_by_label("Strength", exact=True)
            expect(strength).to_be_visible()
            strength.focus()
            strength.fill("15")
            strength.press("Tab")
            expect(status).to_contain_text("18 of 27 points left")
            expect(page.locator("#new-abilities")).to_contain_text("18 of 27 points left")
            expect(page.get_by_label("Dexterity", exact=True)).to_be_focused()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
        finally:
            browser.close()
