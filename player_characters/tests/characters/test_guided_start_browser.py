"""Check the two guided start pages on a phone and a desktop."""

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.story("U804"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_guided_pages_layout(width, transactional_db, live_server, club, player, login):
    from playwright.sync_api import expect, sync_playwright

    kwargs = {"club_slug": club.slug}
    paths = [
        reverse("characters:guided", kwargs=kwargs),
        reverse("characters:guided_details", kwargs=kwargs) + "?name=Aria",
    ]
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            for path in paths:
                response = page.goto(live_server.url + path)
                assert response.ok
                page.evaluate("document.fonts.ready")
                expect(page.get_by_role("heading", level=1)).to_have_count(1)
                expect(page.locator('nav[aria-label="Setup progress"]')).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                if width == 390:
                    for locator in (
                        page.get_by_role("link", name="Use the full form"),
                        page.locator("button.btn-primary"),
                    ):
                        assert locator.bounding_box()["height"] >= 44
        finally:
            browser.close()


@pytest.mark.story("U923")
@pytest.mark.parametrize("width", [390, 1280])
def test_guided_step2_plain_line(width, transactional_db, live_server, club, player, login):
    from playwright.sync_api import expect, sync_playwright

    from character_options.models import CharacterClass

    CharacterClass.objects.create(
        club=club, name="Fighter", summary="tough, good with any weapon.", is_active=True
    )
    path = reverse("characters:guided_details", kwargs={"club_slug": club.slug}) + "?name=Aria"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + path)
            select = page.locator("#id_char_class")
            line = page.locator("#id_char_class_summary")
            select.focus()
            select.select_option("Fighter")
            expect(line).to_have_text("Fighter: tough, good with any weapon.")
            select.select_option("Other")
            expect(line).to_have_text("")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
