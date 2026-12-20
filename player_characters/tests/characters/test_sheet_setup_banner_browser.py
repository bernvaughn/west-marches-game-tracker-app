"""Check the sheet setup banner on a phone and a desktop."""

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.story("U812"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_sheet_banner_layout(width, transactional_db, live_server, club, character, player, login):
    from playwright.sync_api import expect, sync_playwright

    character.setup_open = True
    character.save(update_fields=["setup_open"])
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + url).ok
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            banner = page.locator(".wm-setup-banner")
            expect(banner).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                heights = banner.locator("a.btn").evaluate_all(
                    "(els) => els.map((el) => el.getBoundingClientRect().height)"
                )
                assert min(heights) >= 44
        finally:
            browser.close()
