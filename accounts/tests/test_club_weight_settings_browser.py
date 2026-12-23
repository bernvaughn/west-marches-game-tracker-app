"""Browser test: an unchecked 'Count coin weight' box stays off after save.

Regression test for accounts/views/club_settings.py: when the box is
unchecked, the POST sends no count_coin_weight field, which used to make
the view raise UnboundLocalError and answer 500 instead of saving.
"""

import time

import pytest
from django.core.management import call_command

from tests.browser import new_page, session_cookie

DEMO_CLUB_SLUG = "demo"
DEMO_ADMIN_EMAIL = "gm@example.com"


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _wait_for_url(page, url, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.url == url:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for URL: {url}")


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_weight_settings_unchecked_stays_off(transactional_db, live_server, width):
    """Unchecking 'Count coin weight' and saving keeps it off after reload."""
    _seed_demo()

    from accounts.models import Club, User
    from items.models import ClubWeightSettings

    club = Club.objects.get(slug=DEMO_CLUB_SLUG)
    weight, _ = ClubWeightSettings.objects.get_or_create(club=club)
    weight.count_coin_weight = True
    weight.save()

    session_id = session_cookie(User.objects.get(email=DEMO_ADMIN_EMAIL))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            settings_url = f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/settings/"
            page.goto(settings_url, wait_until="networkidle")

            toggle = page.locator("[data-wm-phone-fold-toggle]", has_text="Weight tracking")
            if toggle.count():
                toggle.click()
            checkbox = page.locator('input[name="count_coin_weight"]')
            if checkbox.is_checked():
                checkbox.click()
            assert not checkbox.is_checked()

            # Click Save in the Weight tracking card.
            page.locator('form:has(input[name="count_coin_weight"]) button[type="submit"]').click()
            _wait_for_url(page, settings_url)

            # Reload and check the box stays unchecked.
            page.reload()
            page.wait_for_load_state("networkidle")
            assert not page.locator('input[name="count_coin_weight"]').is_checked()
        finally:
            browser.close()
