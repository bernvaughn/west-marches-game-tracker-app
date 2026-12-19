"""Browser checks for tap to track at 390 and 1280 wide. Run with ``-m browser``."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories


@pytest.mark.browser
@pytest.mark.story("U764")
@pytest.mark.parametrize("width", [390, 1280])
def test_tap_spends_without_reload(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(live_server.url + reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))
        page.wait_for_load_state("networkidle")
        try:
            circle = page.locator('[aria-label="1st-level slot 1 of 4, ready"]')
            box = circle.bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44
            circle.click()
            spent = page.locator('[aria-label="1st-level slot 1 of 4, spent"]')
            spent.wait_for()
            assert spent.get_attribute("aria-pressed") == "true"
            assert page.url.split("#")[0].endswith(f"/copies/{copy.pk}/")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
