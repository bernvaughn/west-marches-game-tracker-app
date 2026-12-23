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


@pytest.mark.story("U901")
@pytest.mark.usefixtures("two_skills")
def test_save_bar_stays_small_on_a_phone(
    transactional_db, live_server, club, character, player, login
):
    from playwright.sync_api import sync_playwright

    session_id = login(player).cookies["sessionid"].value
    heights = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width, height in [(320, 568), (844, 390), (1280, 800)]:
                context = browser.new_context(viewport={"width": width, "height": height})
                context.add_cookies(
                    [{"name": "sessionid", "value": session_id, "url": live_server.url}]
                )
                page = context.new_page()
                page.goto(live_server.url + _url(club, character))
                page.evaluate("document.fonts.ready")
                bar = page.locator(".wm-save-bar")
                bar.scroll_into_view_if_needed()
                heights[width] = bar.bounding_box()["height"]
                if width == 320:
                    controls = [
                        page.get_by_role("button", name="Save and continue"),
                        page.get_by_role("link", name="Skip for now"),
                        page.get_by_role("link", name="Finish later"),
                    ]
                    boxes = [c.bounding_box() for c in controls]
                    assert all(c.is_visible() for c in controls)
                    assert all(b["height"] >= 44 for b in boxes)
                    assert len({round(b["y"]) for b in boxes}) == 1
                    assert page.evaluate(
                        "document.documentElement.scrollWidth"
                        " <= document.documentElement.clientWidth"
                    )
                context.close()
        finally:
            browser.close()
    assert heights[320] <= 72
    assert heights[844] < 87
    assert heights[1280] >= 87
