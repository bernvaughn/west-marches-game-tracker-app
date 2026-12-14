"""Browser test: the Sessions page "Add session" button works at 390 and 1280 px (P3)."""

import pytest

from accounts.models import User

pytestmark = [pytest.mark.story("P3")]

DEMO_CLUB_SLUG = "demo"
DEMO_GM_EMAIL = "gm@example.com"


def _session_id(user):
    from django.test import Client

    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_add_session_button_works(transactional_db, live_server, width):
    from django.core.management import call_command
    from playwright.sync_api import sync_playwright

    call_command("seed_demo", verbosity=0)
    session_id = _session_id(User.objects.get(email=DEMO_GM_EMAIL))

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/sessions/")
            page.wait_for_load_state("networkidle")
            button = page.get_by_role("link", name="Add session", exact=True)
            assert button.count() == 1
            assert button.is_visible()
            box = button.bounding_box()
            assert box["y"] >= 0 and box["y"] + box["height"] <= 800
            if width == 390:
                assert box["height"] >= 44
            button.click()
            page.wait_for_url("**/sessions/new/")
            assert page.locator("input[name=date]").count() == 1

            if width == 1280:
                page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/sessions/")
                day = page.locator("a.sessions-daynum-link").last
                label = day.get_attribute("aria-label")
                assert label.startswith("Add session on ")
                href = day.get_attribute("href")
                day.click()
                page.wait_for_url("**/sessions/new/?date=*")
                assert page.input_value("input[name=date]") == href.split("date=")[1]
        finally:
            browser.close()
