"""Check the abilities page in setup on a phone and a desktop."""

import pytest
from django.urls import reverse

from character_build.tests.ability_factories import KEYS

pytestmark = [pytest.mark.story("U807"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_abilities_setup_layout(
    width, transactional_db, live_server, club, player, character, login
):
    from playwright.sync_api import expect, sync_playwright

    for key in KEYS:
        setattr(character, key, None)
    character.setup_open = True
    character.save(update_fields=[*KEYS, "setup_open"])
    path = reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=array"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            expect(page.locator('nav[aria-label="Setup progress"]')).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                assert page.locator("button.btn-primary").bounding_box()["height"] >= 44
        finally:
            browser.close()
