"""Browser test: Cancel on the Confirm feature changes card does a fresh GET."""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from accounts.features import set_feature


def _session_id(user):
    """Log in before Playwright starts: its event loop blocks sync ORM calls."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U227")
def test_cancel_link_navigates_fresh_get_and_restores_pets_setting(live_server, club, club_admin):
    """Turn Pets off, save, click Cancel; the confirm card closes and Pets is back on."""
    set_feature(club, "pets", True)

    session_id = _session_id(club_admin)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + reverse("accounts:club_settings", args=[club.slug]))
            page.wait_for_load_state("networkidle")

            # Turn off Pets and save.
            page.locator("#id_feature_pets").uncheck()
            page.locator("#club-settings-form").get_by_role("button", name="Save").click()

            # The Confirm feature changes card shows (POST answer).
            expect(page.locator("#features-confirm")).to_be_visible()

            # Click Cancel -> fresh GET (the Cancel href no longer carries #features).
            page.locator("#features-confirm").get_by_role("link", name="Cancel").click()
            page.wait_for_load_state("networkidle")

            # The confirm card is gone and the Pets switch is back on.
            expect(page.locator("#features-confirm")).not_to_be_visible()
            expect(page.locator("#id_feature_pets")).to_be_checked()
        finally:
            browser.close()
