"""Check the setup hub layout on a phone and a desktop."""

import pytest

from player_characters.setup import hub_url

pytestmark = [pytest.mark.story("U802"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_setup_hub_layout(width, transactional_db, live_server, character, player, login):
    from playwright.sync_api import expect, sync_playwright

    character.setup_open = True
    character.save(update_fields=["setup_open"])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            response = page.goto(live_server.url + hub_url(character))
            assert response.ok
            page.evaluate("document.fonts.ready")
            heading = page.get_by_role("heading", level=1)
            expect(heading).to_have_count(1)
            expect(heading).to_have_text(f"Set up {character.name}")
            expect(page.get_by_role("button", name="Stop the guide")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                heights = page.locator(".wm-setup-hub a, .wm-setup-hub button").evaluate_all(
                    "(elements) => elements.map((el) => el.getBoundingClientRect().height)"
                )
                assert min(heights) >= 44
        finally:
            browser.close()


@pytest.mark.story("U922")
@pytest.mark.parametrize("width", [390, 1280])
def test_setup_hub_class_hint(width, transactional_db, live_server, character, player, login):
    from playwright.sync_api import expect, sync_playwright

    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=character.club, name="T", is_active=True)
    character.setup_open = True
    character.char_class = ""
    character.class_option = None
    character.save(update_fields=["setup_open", "char_class", "class_option"])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + hub_url(character)).ok
            page.evaluate("document.fonts.ready")
            hint = page.get_by_text("Pick a class to get starting gear.")
            expect(hint).to_be_visible()
            assert page.evaluate(
                "document.querySelector('.wm-setup-hint').compareDocumentPosition("
                "document.querySelector('.wm-setup-steps')) & Node.DOCUMENT_POSITION_FOLLOWING"
            )
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.keyboard.press("Tab")
            first = page.locator(".wm-setup-steps a").first
            for _ in range(40):
                if page.evaluate("document.activeElement.closest('.wm-setup-steps') !== null"):
                    break
                page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement.closest('.wm-setup-steps') !== null")
            expect(first).to_be_visible()
            for _ in range(40):
                if page.evaluate("document.activeElement.textContent.includes('Stop the guide')"):
                    break
                page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement.textContent.includes('Stop the guide')")
        finally:
            browser.close()
