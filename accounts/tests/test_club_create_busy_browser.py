"""Browser test: the Create club button says it is working and cannot be pressed twice."""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright


def _session_id(user):
    """Log in before Playwright starts: its event loop blocks sync ORM calls."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U1391")
def test_create_club_button_is_busy_after_click(live_server, site_admin):
    session_id = _session_id(site_admin)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        posts = []

        def hold(route):
            # A 204 keeps the browser on the form, so the check is stable.
            posts.append(route.request.url)
            route.fulfill(status=204)

        try:
            page.route(
                "**/site/clubs/new/",
                lambda route: hold(route) if route.request.method == "POST" else route.continue_(),
            )
            page.goto(live_server.url + reverse("site_club_new"))
            page.wait_for_load_state("networkidle")
            page.locator("form.wm-form").evaluate("f => f.noValidate = true")
            button = page.get_by_role("button", name="Create club")
            button.click(no_wait_after=True)
            busy = page.get_by_role("button", name="Creating the club…")
            expect(busy).to_be_disabled()
            assert len(posts) == 1
        finally:
            browser.close()
