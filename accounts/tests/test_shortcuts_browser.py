"""Browser regression test for the single-key navigation shortcuts.

Covers:
- h, i, m, c, q, s, t navigate to the matching page of the current club
  (never /club/..., never a 404).
- Typing in an input never triggers a shortcut.

Run with: uv run pytest -m browser accounts/tests/test_shortcuts_browser.py
"""

import pytest
from playwright.sync_api import sync_playwright

DEMO_CLUB_SLUG = "demo"
# A game master sees club_home directly at /c/demo/ (players are redirected to
# the dashboard), which keeps the expected URLs deterministic.
DEMO_PLAYER_EMAIL = "gm@example.com"
DEMO_PASSWORD = "demo-password"


def _seed_demo():
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)


def _login(page, live_server):
    page.goto(f"{live_server.url}/accounts/login/")
    page.wait_for_load_state("networkidle")
    page.fill('input[name="username"]', DEMO_PLAYER_EMAIL)
    page.fill('input[name="password"]', DEMO_PASSWORD)
    page.click("form button[type=submit], form input[type=submit]")
    page.wait_for_load_state("networkidle")


def _blur(page):
    """Move focus off any input so bare-key shortcuts are not suppressed."""
    page.evaluate("() => { document.activeElement.blur(); }")


# key -> expected path on the demo club
SHORTCUTS = {
    "h": "/c/demo/",
    "i": "/c/demo/characters/",
    "m": "/c/demo/map/",
    "c": "/c/demo/characters/",
    "q": "/c/demo/quests/",
    "s": "/c/demo/shops/",
    "t": "/c/demo/downtime/",
}


@pytest.mark.browser
@pytest.mark.django_db
def test_shortcuts_navigate_to_club_pages(live_server):
    """Each shortcut key opens the matching page for the current club, never a 404."""
    _seed_demo()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        responses = {}
        page.on("response", lambda r: responses.setdefault(r.url, r.status))
        try:
            _login(page, live_server)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            for key, path in SHORTCUTS.items():
                _blur(page)
                expected_url = f"{live_server.url}{path}"
                responses.pop(expected_url, None)
                with page.expect_navigation():
                    page.keyboard.press(key)
                assert page.url == expected_url, f"key {key}: {page.url}"
                # The page that loaded must not be a 404.
                status = responses.get(expected_url)
                assert status is not None, f"no response recorded for {expected_url} (key {key})"
                assert status != 404, f"key {key} -> {expected_url} returned {status}"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_shortcut_ignored_while_typing_in_input(live_server):
    """Typing q into an input never triggers the navigation shortcut."""
    _seed_demo()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            _login(page, live_server)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            # Focus an input on the page (injected so the test does not depend on
            # which inputs a particular club page happens to render).
            page.evaluate(
                "() => {"
                " const i = document.createElement('input');"
                " document.body.appendChild(i);"
                " i.focus();"
                " }"
            )
            page.keyboard.type("q")
            page.wait_for_timeout(200)
            assert page.url == f"{live_server.url}/c/{DEMO_CLUB_SLUG}/"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"
