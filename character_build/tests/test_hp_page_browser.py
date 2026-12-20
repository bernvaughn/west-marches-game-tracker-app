"""Browser check of the Hit points page in setup at phone and desktop widths."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from character_build.tests import hp_factories as factories

pytestmark = pytest.mark.story("U809")


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_hit_points_in_setup(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    owner = Membership.objects.get(user=player, club=club)
    character = factories.new_fighter(club, owner, level=5)
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    client = Client()
    client.force_login(player)
    url = reverse("character_build:hit_points", kwargs={"club_slug": club.slug, "pk": character.pk})
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        try:
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")
            assert page.locator("h1").count() == 1
            assert page.locator(".wm-setup-progress").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                for control in page.locator(".wm-setup-actions a, .wm-setup-actions button").all():
                    assert control.bounding_box()["height"] >= 44
        finally:
            browser.close()
