"""Check the choices page as a setup step at phone and desktop widths."""

import pytest

from character_build.tests.test_choices_setup import _url, two_skills  # noqa: F401

pytestmark = [pytest.mark.story("U808"), pytest.mark.browser]


@pytest.mark.usefixtures("two_skills")
@pytest.mark.parametrize("width", [390, 1280])
def test_choices_setup_layout(
    width,
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
):
    from playwright.sync_api import sync_playwright

    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + _url(club, character))
            assert page.locator("h1").count() == 1
            assert page.locator(".wm-setup-progress").is_visible()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
            bar = page.locator(".wm-save-bar")
            bar.scroll_into_view_if_needed()
            for control in bar.locator(".btn").all() if width < 576 else []:
                assert control.bounding_box()["height"] >= 44
            bottom = page.locator(".wm-bottom-bar")
            if width < 768 and bottom.count() and bottom.is_visible():
                assert bar.bounding_box()["y"] + bar.bounding_box()["height"] <= (
                    bottom.bounding_box()["y"] + 1
                )
        finally:
            browser.close()
