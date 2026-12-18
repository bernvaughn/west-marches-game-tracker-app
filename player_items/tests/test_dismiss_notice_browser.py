"""Browser tests for dismissing player notices (U163).

- Dismiss button removes the notice row from DOM (outerHTML swap).
- Empty state "No new notices." shows after last notice is dismissed.
- Works at 1280px and 390px viewports.
- Also tests character sheet notices strip.

The demo seed now leaves Alice with more than one notice (the locket notice plus
the achievements notice), so the tests pick the locket notice by its id and count
rows before and after instead of assuming exactly one notice.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from player_characters.models import Character
from player_items.models import PlayerNotice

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


def _locket_notice(user):
    """Alice's undismissed locket notice, located by its stable demo text."""
    return PlayerNotice.objects.get(
        membership__user=user,
        club__slug=DEMO_CLUB_SLUG,
        dismissed_at__isnull=True,
        text__contains="Grandmother's locket",
    )


def _notice_selector(pk):
    return f"#notice-{pk}"


def _dismiss(page, notice_pk):
    """Dismiss the notice row with the given primary key and wait until it leaves the DOM."""
    selector = _notice_selector(notice_pk)
    dismiss_btn = page.locator(f'{selector} button[aria-label="Dismiss notice"]')
    dismiss_btn.wait_for(timeout=5000)
    dismiss_btn.click()
    _wait_for(page, f'document.querySelector("{selector}") === null')


def _notice_ids(page):
    """Ids of every notice row currently on the page (never a strict-mode locator)."""
    return page.locator('[id^="notice-"]').evaluate_all("els => els.map(el => el.id)")


def _dismiss_all(page):
    """Dismiss every notice row on the page, one at a time by id."""
    for row_id in _notice_ids(page):
        # row_id is "notice-<pk>"; the pk is everything after the first dash.
        _dismiss(page, row_id.split("-", 1)[1])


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

    locket = _locket_notice(user)
    locket_selector = _notice_selector(locket.pk)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + dashboard_url)
            page.wait_for_load_state("networkidle")

            # Wait for the locket notice row by its exact id.
            page.locator(locket_selector).wait_for(timeout=5000)

            # Count every notice row (there may be more than one).
            before = page.locator('[id^="notice-"]').count()
            assert before >= 1, f"Expected at least one notice, found {before}"

            # Dismiss the locket notice by its id.
            _dismiss(page, locket.pk)

            # One fewer row, and the locket row is gone.
            assert page.locator('[id^="notice-"]').count() == before - 1
            assert page.locator(locket_selector).count() == 0

            # Dismiss every remaining notice, one at a time by id.
            _dismiss_all(page)

            # No rows left and the empty state shows.
            assert page.locator('[id^="notice-"]').count() == 0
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

    locket = _locket_notice(user)
    locket_selector = _notice_selector(locket.pk)

    detail_url = reverse("characters:detail", args=[DEMO_CLUB_SLUG, character.pk])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")

            # Wait for the locket notice row by its exact id.
            page.locator(locket_selector).wait_for(timeout=5000)

            # Count every notice row (there may be more than one).
            before = page.locator('[id^="notice-"]').count()
            assert before >= 1, f"Expected at least one notice, found {before}"

            # Dismiss the locket notice by its id.
            _dismiss(page, locket.pk)
            assert page.locator('[id^="notice-"]').count() == before - 1
            assert page.locator(locket_selector).count() == 0

            # Dismiss every remaining notice, one at a time by id.
            _dismiss_all(page)

            # The strip remains but the list is empty.
            notice_list = page.locator(".wm-sheet-notices ul.list-group-flush")
            assert notice_list.locator('[id^="notice-"]').count() == 0

        finally:
            browser.close()


@pytest.mark.browser
def test_dismiss_notice_returns_200_not_204(transactional_db, live_server):
    """Dismiss endpoint returns HTTP 200 with empty body for HTMX requests."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="alice@example.com")
    session_id = _session_id(user)

    locket = _locket_notice(user)
    locket_selector = _notice_selector(locket.pk)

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

            # Wait for the locket notice row by its exact id.
            page.locator(locket_selector).wait_for(timeout=5000)

            # Click the dismiss button on the locket row.
            dismiss_btn = page.locator(f'{locket_selector} button[aria-label="Dismiss notice"]')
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
