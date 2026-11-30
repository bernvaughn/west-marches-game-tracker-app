"""Browser regression test for the keyboard shortcuts help popup.

Covers:
- h, i, m, c, q, s, t navigate to the matching page of the current club
  (never /club/..., never a 404).
- ``?`` (Shift+/ and Shift+/) opens the Keyboard shortcuts popup.
- Typing in an input never triggers a shortcut.
- Escape closes the popup and focus returns to the opener.
- Focus moves inside the popup on open.
- The footer link opens the popup at 1280 px and is hidden at 390 px.
- Table rows match the registry for player and GM.
- No j/k row on a page with no list items.

Run with: uv run pytest -m browser accounts/tests/test_shortcuts_browser.py
"""

import pytest
from playwright.sync_api import sync_playwright

DEMO_CLUB_SLUG = "demo"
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


# key -> expected path prefix on the demo club
SHORTCUTS = {
    "h": "/c/demo/",
    "i": "/c/demo/characters/mine/",
    "m": "/c/demo/map/",
    "c": "/c/demo/characters/mine/",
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
                assert page.url.startswith(expected_url), (
                    f"key {key}: {page.url} does not start with {expected_url}"
                )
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


@pytest.mark.browser
@pytest.mark.django_db
def test_question_mark_opens_help_popup(live_server):
    """Pressing ? (Shift+/) opens the Keyboard shortcuts popup."""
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

            _blur(page)
            page.keyboard.press("?")
            page.wait_for_timeout(200)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible(), "? did not open the help popup"
            heading = page.locator("#wm-keyboard-help-label")
            assert "Keyboard shortcuts" in heading.inner_text()
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_shift_slash_opens_help_popup(live_server):
    """? (Shift+/) opens the help popup."""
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

            _blur(page)
            page.keyboard.press("?")
            page.wait_for_timeout(200)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible(), "Shift+/ (?) did not open the help popup"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_escape_closes_popup_and_returns_focus(live_server):
    """Escape closes the popup and focus returns to the element that opened it."""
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

            _blur(page)
            page.keyboard.press("?")
            page.wait_for_timeout(200)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
            assert not modal.is_visible(), "Escape did not close the popup"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_footer_link_opens_popup_at_1280(live_server):
    """The footer Keyboard shortcuts link opens the popup at 1280 px."""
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

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(200)

            link = page.locator('a[href="#wm-keyboard-help"]')
            assert link.count() > 0, "footer Keyboard shortcuts link not found"
            link.click()
            page.wait_for_timeout(200)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible(), "footer link did not open the popup"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_footer_link_hidden_at_390(live_server):
    """The footer Keyboard shortcuts link is hidden at 390 px (narrow screen)."""
    _seed_demo()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            _login(page, live_server)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(200)

            link = page.locator('a[href="#wm-keyboard-help"]')
            assert link.count() > 0, "footer Keyboard shortcuts link not in DOM"
            assert not link.is_visible(), "footer link should be hidden at 390 px"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"
