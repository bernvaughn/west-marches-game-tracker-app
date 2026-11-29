"""Browser tests for dismissing player notices (U163).

- Dismiss button removes the notice row from DOM (outerHTML swap).
- Empty state "No new notices." shows after last notice is dismissed.
- Works at 1280px and 390px viewports.
- Also tests character sheet notices strip.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_dismiss_notice_removes_row_from_dashboard(viewport, transactional_db, live_server):
    """Dismiss button removes notice row and shows empty state on dashboard."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="alice@example.com")
    session_id = _session_id(user)

    dashboard_url = reverse("accounts:player_dashboard", args=[DEMO_CLUB_SLUG])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + dashboard_url)
            page.wait_for_load_state("networkidle")

            # Find the notice row
            notice_row = page.locator('[id^="notice-"]')
            notice_row.wait_for(timeout=5000)
            initial_count = notice_row.count()
            assert initial_count == 1, f"Expected 1 notice, found {initial_count}"

            notice_id = notice_row.get_attribute("id")
            assert notice_id is not None

            # Click the dismiss button
            dismiss_btn = page.locator(f'#{notice_id} button[aria-label="Dismiss notice"]')
            dismiss_btn.wait_for(timeout=5000)
            dismiss_btn.click()

            # Wait for the notice row to be removed from DOM
            _wait_for(page, f'document.querySelector("#{notice_id}") === null')

            # Verify notice row is gone
            remaining = page.locator('[id^="notice-"]')
            assert remaining.count() == 0

            # Verify empty state is visible
            empty_state = page.locator(".wm-notices-empty")
            _wait_for(page, 'document.querySelector(".wm-notices-empty").offsetParent !== null')
            assert empty_state.is_visible()
            assert "No new notices" in empty_state.text_content()

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_dismiss_notice_removes_row_from_character_sheet(viewport, transactional_db, live_server):
    """Dismiss button removes notice row from character sheet strip."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="alice@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Aria Windrunner")
    session_id = _session_id(user)

    detail_url = reverse("characters:detail", args=[DEMO_CLUB_SLUG, character.pk])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")

            # Find the notice strip on character sheet
            notice_strip = page.locator(".wm-sheet-notices")
            notice_strip.wait_for(timeout=5000)

            notice_row = page.locator('[id^="notice-"]')
            notice_row.wait_for(timeout=5000)
            initial_count = notice_row.count()
            assert initial_count == 1, f"Expected 1 notice, found {initial_count}"

            notice_id = notice_row.get_attribute("id")
            assert notice_id is not None

            # Click the dismiss button
            dismiss_btn = page.locator(f'#{notice_id} button[aria-label="Dismiss notice"]')
            dismiss_btn.wait_for(timeout=5000)
            dismiss_btn.click()

            # Wait for the notice row to be removed from DOM
            _wait_for(page, f'document.querySelector("#{notice_id}") === null')

            # Verify notice row is gone
            remaining = page.locator('[id^="notice-"]')
            assert remaining.count() == 0

            # The notice strip remains in DOM (rendered on initial load) but the list is now empty.
            # Verify the ul inside has no notice rows.
            notice_list = page.locator(".wm-sheet-notices ul.list-group-flush")
            remaining = notice_list.locator('[id^="notice-"]')
            assert remaining.count() == 0

        finally:
            browser.close()


@pytest.mark.browser
def test_dismiss_notice_returns_200_not_204(transactional_db, live_server):
    """Dismiss endpoint returns HTTP 200 with empty body for HTMX requests."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="alice@example.com")
    session_id = _session_id(user)

    dashboard_url = reverse("accounts:player_dashboard", args=[DEMO_CLUB_SLUG])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        # Track network responses
        responses = []
        page.on(
            "response", lambda resp: responses.append(resp) if "/dismiss/" in resp.url else None
        )

        try:
            page.goto(live_server.url + dashboard_url)
            page.wait_for_load_state("networkidle")

            # Find the notice row
            notice_row = page.locator('[id^="notice-"]')
            notice_row.wait_for(timeout=5000)
            notice_id = notice_row.get_attribute("id")

            # Click the dismiss button
            dismiss_btn = page.locator(f'#{notice_id} button[aria-label="Dismiss notice"]')
            dismiss_btn.wait_for(timeout=5000)
            dismiss_btn.click()

            # Wait for response
            page.wait_for_timeout(500)

            # Find the dismiss response
            dismiss_responses = [
                r for r in responses if "/dismiss/" in r.url and r.request.method == "POST"
            ]
            assert len(dismiss_responses) == 1
            resp = dismiss_responses[0]
            assert resp.status == 200, f"Expected 200, got {resp.status}"

        finally:
            browser.close()
