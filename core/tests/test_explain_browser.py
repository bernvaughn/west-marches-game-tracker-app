"""Keyboard, touch and layout checks for the explain control (U987)."""

import pytest

from tests.browser import session_cookie

pytestmark = [pytest.mark.story("U987"), pytest.mark.browser]

BTN = '[data-testid="explain-sample"] [data-wm-explain]'


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_explain_keyboard_touch_and_layout(
    width, scheme, transactional_db, live_server, site_admin
):
    from playwright.sync_api import sync_playwright

    session = session_cookie(site_admin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": width, "height": 844}, color_scheme=scheme, has_touch=True
            )
            context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
            page = context.new_page()
            page.goto(live_server.url + "/site/design/#component-explain")
            page.wait_for_load_state("networkidle")
            page.evaluate("document.fonts.ready")
            page.locator('[data-testid="explain-sample"]').scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            first, second = page.locator(BTN).nth(0), page.locator(BTN).nth(1)
            bubbles = page.locator('[data-testid="explain-sample"] [role="note"]')
            box = first.bounding_box()
            assert box["width"] >= 24 and box["height"] >= 24
            nxt = page.locator("#component-definition-list")
            sample = page.locator('[data-testid="explain-sample"]')

            def layout():
                s, n, b = sample.bounding_box(), nxt.bounding_box(), second.bounding_box()
                return (s["height"], n["y"] - s["y"], b["x"] - s["x"], b["y"] - s["y"])

            before = layout()

            first.focus()
            page.keyboard.press("Enter")
            assert bubbles.nth(0).is_visible()
            assert first.get_attribute("aria-expanded") == "true"
            rect = bubbles.nth(0).bounding_box()
            assert rect["x"] >= 0 and rect["x"] + rect["width"] <= width
            after = layout()
            assert before == after
            page.keyboard.press("Escape")
            assert not bubbles.nth(0).is_visible()
            assert first.evaluate("el => el === document.activeElement")
            page.keyboard.press("Space")
            assert bubbles.nth(0).is_visible()
            page.keyboard.press("Space")
            assert not bubbles.nth(0).is_visible()

            first.tap()
            assert bubbles.nth(0).is_visible()
            second.tap()
            assert not bubbles.nth(0).is_visible()
            assert bubbles.nth(1).is_visible()
            rect = bubbles.nth(1).bounding_box()
            assert rect["x"] >= 0 and rect["x"] + rect["width"] <= width
            page.locator("h3", has_text="explain").first.tap()
            assert not bubbles.nth(1).is_visible()
        finally:
            browser.close()
