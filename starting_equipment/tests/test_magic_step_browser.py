"""Browser check of the magic step in setup at phone and desktop widths."""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from player_characters.models import Character

pytestmark = pytest.mark.story("U806")


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_magic_step_in_setup(transactional_db, live_server, width):
    call_command("seed_demo", verbosity=0)
    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug="demo", name="Borin Stonefist")
    character.starting_equipment_claimed = True
    character.setup_open = True
    character.save(update_fields=["starting_equipment_claimed", "setup_open"])
    client = Client()
    client.force_login(user)
    url = reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": "demo", "character_pk": character.pk},
    )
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
                for link in page.locator(".wm-setup-actions a").all():
                    assert link.bounding_box()["height"] >= 44
            page.locator('button:has-text("Pick item")').first.click()
            page.wait_for_selector("#app-modal .modal-content", state="visible", timeout=5000)
        finally:
            browser.close()
