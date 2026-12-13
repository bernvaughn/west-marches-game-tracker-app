"""Browser test: newsletter issue page and print at phone width (U305, U312)."""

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

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U305"),
    pytest.mark.story("U312"),
]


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
def test_issue_mobile_width_and_print(transactional_db, live_server, club, club_admin):
    """Issue page renders at 360px with no sideways scroll and print styles apply."""
    now = timezone.now()
    session = PlaySession.objects.create(
        club=club,
        title="Long session title that should wrap on a narrow phone screen",
        starts_at=now - timedelta(days=2),
        cancelled=False,
    )
    issue, _ = get_or_create_draft(session, "post")
    freeze(issue, club_admin)
    issue.frozen = {
        "version": 1,
        "kind": "post",
        "session": {
            "id": session.pk,
            "title": session.title,
            "starts_at": session.starts_at.isoformat(),
            "location": "The hall",
            "notes": "Bring torches.",
        },
        "recap": "We cleared the goblin cave. It was a long fight.",
        "sections": [
            {
                "key": "deaths",
                "heading": "The fallen",
                "items": [
                    {
                        "key": "death:1",
                        "title": "Thorn the fighter",
                        "detail": "Level 3 fighter. Fell to a troll.",
                    },
                    {
                        "key": "death:2",
                        "title": (
                            "A very long unbroken item title that should wrap "
                            "without causing sideways scroll"
                        ),
                        "detail": "Detail text that also wraps at the phone width.",
                    },
                ],
            },
            {
                "key": "awards",
                "heading": "Awards",
                "items": [],
            },
        ],
    }
    issue.save()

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

        page.goto(
            live_server.url
            + reverse(
                "newsletter:issue",
                kwargs={"club_slug": club.slug, "pk": issue.pk},
            )
        )
        page.wait_for_load_state("networkidle")

        try:
            # Masthead: one h1 with the four parts.
            masthead = page.locator(".newsletter-masthead")
            masthead.wait_for(state="visible")
            assert masthead.locator("h1").count() == 1

            # Heading and list roles.
            page.locator("h2", has_text="The fallen").wait_for(state="visible")
            item_list = page.locator(".newsletter-section ul")
            assert item_list.get_attribute("role") == "list"

            # No sideways scroll at phone width: content fits the viewport.
            _wait_for(page, "document.documentElement.scrollWidth <= 360")
            assert page.evaluate("document.documentElement.scrollWidth") <= 360

            # Print button present (print_page.js wires it to window.print()).
            print_btn = page.locator("[data-wm-print]")
            assert print_btn.count() == 1
            assert print_btn.get_attribute("type") == "button"

            # Print styles: masthead and sections avoid breaks.
            page.emulate_media(media="print")
            assert masthead.evaluate("el => getComputedStyle(el).breakInside") == "avoid"
            sections = page.locator(".newsletter-section")
            assert sections.count() == 2
            assert sections.first.evaluate("el => getComputedStyle(el).breakInside") == "avoid"
        finally:
            browser.close()
