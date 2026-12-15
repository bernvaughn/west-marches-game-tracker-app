"""Browser test for the Paint terrain page (run with -m browser)."""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

pytestmark = [
    pytest.mark.browser,
    pytest.mark.django_db(transaction=True),
    pytest.mark.story("M22"),
]


@pytest.fixture
def paint_page(club, hex_map, game_master, live_server):
    client = Client()
    client.force_login(game_master)
    session_id = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(f"{live_server.url}/c/{club.slug}/map/{hex_map.pk}/terrain/?q=0&r=0&radius=2")
        page.wait_for_load_state("networkidle")
        try:
            yield page
        finally:
            context.close()
            browser.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_click_three_hexes_and_apply(paint_page, width):
    page = paint_page
    page.set_viewport_size({"width": width, "height": 800})
    for tile in ["0,0", "1,0", "0,1"]:
        page.locator(f'[data-tile="{tile}"]').dispatch_event("click")
    expect(page.locator('input[name="tile"]:checked')).to_have_count(3)
    expect(page.locator("[data-paint-count]")).to_have_text("3 tiles selected")
    page.locator("#paint-terrain").select_option("forest")
    page.get_by_role("button", name="Apply to selected tiles").click()
    expect(page.get_by_text("Set Forest on 3 tiles.")).to_be_visible()
    expect(page.locator('label:has-text("Forest")')).to_have_count(3)
    if width == 390:
        assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_enter_key_toggles(paint_page):
    hex_ = paint_page.locator('[data-tile="-1,0"]')
    hex_.focus()
    paint_page.keyboard.press("Enter")
    expect(paint_page.locator("#paint-tile--1-0")).to_be_checked()
