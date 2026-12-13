"""Browser test: newsletter archive stacks and stays focusable at phone width (U312)."""

import time
from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from newsletter.access import get_or_create_draft
from newsletter.document import freeze
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.browser, pytest.mark.story("U312")]


def _session_id(user):
    """Log in before Playwright starts: its event loop blocks sync ORM calls."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=5.0):
    """Poll instead of wait_for_function (blocked by CSP no unsafe-eval)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
def test_archive_mobile_width(transactional_db, live_server, club, club_admin):
    """Archive cards stack in one column and stay keyboard-focusable at 360px."""
    # Seed a couple of published issues before the browser takes over.
    now = timezone.now()
    for n in range(2):
        session = PlaySession.objects.create(
            club=club,
            title=f"Session {n}",
            starts_at=now - timedelta(days=2),
            cancelled=False,
        )
        issue, _ = get_or_create_draft(session, "post" if n else "pre")
        freeze(issue, club_admin)

    session_id = _session_id(club_admin)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 360, "height": 720})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        errors = []

        def on_console(message):
            if message.type == "error":
                errors.append(message.text)

        page.on("console", on_console)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(live_server.url + reverse("newsletter:archive", kwargs={"club_slug": club.slug}))
        page.wait_for_load_state("networkidle")

        try:
            # Heading and list roles.
            heading = page.locator("h2", has_text="Published issues")
            heading.wait_for(state="visible")
            card_list = page.locator("#issue-cards")
            card_list.wait_for(state="visible")
            assert card_list.get_attribute("role") == "list"

            # Cards stack in a single column at phone width.
            cards = card_list.locator("li > a.wm-card")
            assert cards.count() == 2
            first_box = cards.first.bounding_box()
            second_box = cards.nth(1).bounding_box()
            assert first_box is not None and second_box is not None
            assert second_box["y"] > first_box["y"]
            assert first_box["x"] >= 0
            assert first_box["width"] <= 360

            # Each card shows its kind label and links to the issue page.
            assert cards.first.locator(".wm-badge").is_visible()
            assert "/newsletter/" in cards.first.get_attribute("href")

            # Keyboard focus: the first issue link can take focus.
            cards.first.focus()
            assert page.evaluate(
                "(el) => el === document.activeElement", cards.first.element_handle()
            )

            # No console errors.
            assert errors == []
        finally:
            browser.close()
