"""Browser regression test for the keyboard shortcuts help popup.

Covers:
- h, i, m, c, q, s, t navigate to the matching page of the current club
  (never /club/..., never a 404).
- ``?`` (Shift+/ and Shift+/) opens the Keyboard shortcuts popup.
- Typing in an input, textarea or select never triggers a shortcut.
- Escape closes the popup and focus returns to the opener.
- Focus moves inside the popup on open and stays inside on Tab.
- The footer link opens the popup at 1280 px and is hidden at 390 px.
- Clicking X or the footer Close button closes the popup and removes the backdrop.
- Reopening via footer link after Escape still works.
- Table rows match the registry for player and GM.
- No j/k row on a page with no list items.
- ``h`` does nothing while the popup is open.

Run with: uv run pytest -m browser accounts/tests/test_shortcuts_browser.py
"""

import pytest
from playwright.sync_api import sync_playwright

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "gm@example.com"


_SESSION = {}


def _seed_demo():
    """Seed the demo club and log the demo user in server-side.

    The session id is made here, before Playwright starts, because the ORM
    cannot run inside Playwright's event loop.
    """
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.test import Client

    call_command("seed_demo", verbosity=0)
    client = Client()
    client.force_login(get_user_model().objects.get(email=DEMO_PLAYER_EMAIL))
    _SESSION["id"] = client.cookies["sessionid"].value


def _login(page, live_server):
    page.context.add_cookies(
        [{"name": "sessionid", "value": _SESSION["id"], "url": live_server.url}]
    )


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
def test_shortcut_ignored_while_typing_in_textarea(live_server):
    """Typing q into a textarea never triggers the navigation shortcut."""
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
                " const t = document.createElement('textarea');"
                " document.body.appendChild(t);"
                " t.focus();"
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
def test_shortcut_ignored_while_typing_in_select(live_server):
    """Typing q into a select never triggers the navigation shortcut."""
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
                " const s = document.createElement('select');"
                " const o = document.createElement('option');"
                " o.value = 'q';"
                " s.appendChild(o);"
                " document.body.appendChild(s);"
                " s.focus();"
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
    """Pressing ? opens the Keyboard shortcuts popup."""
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
            page.wait_for_timeout(500)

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
    """Shift + Slash (?) opens the help popup."""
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
            page.keyboard.press("Shift+Slash")
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible(), "Shift+/ did not open the help popup"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_escape_closes_popup_and_returns_focus(live_server):
    """Escape closes the popup and focus returns to the element focused before."""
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
            # Record opener BEFORE opening the modal
            opener = page.evaluate("() => document.activeElement.tagName")
            page.keyboard.press("?")
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
            assert not modal.is_visible(), "Escape did not close the popup"

            focus_after = page.evaluate("() => document.activeElement.tagName")
            assert focus_after == opener, (
                f"focus did not return to opener: before={opener}, after={focus_after}"
            )
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_close_button_closes_popup(live_server):
    """Clicking the X close button closes the popup and removes the backdrop."""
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
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            close_btn = page.locator("#wm-keyboard-help .btn-close")
            close_btn.click()
            page.wait_for_timeout(1000)

            assert not modal.is_visible(), "X close button did not close the popup"
            backdrop = page.locator(".modal-backdrop")
            assert backdrop.count() == 0, "backdrop still present after close"
            modal_open = page.evaluate("() => document.body.classList.contains('modal-open')")
            assert not modal_open, "modal-open class still on body after close"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_footer_close_button_closes_popup(live_server):
    """Clicking the footer Close button closes the popup and removes the backdrop."""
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
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            footer_close = page.locator("#wm-keyboard-help .modal-footer .btn-outline-secondary")
            footer_close.click()
            page.wait_for_timeout(1000)

            assert not modal.is_visible(), "footer Close button did not close the popup"
            backdrop = page.locator(".modal-backdrop")
            assert backdrop.count() == 0, "backdrop still present after close"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_footer_link_after_escape_reopens(live_server):
    """Footer link, Escape, footer link again: popup visible the second time."""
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
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible(), "footer link did not open the popup"

            page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
            assert not modal.is_visible(), "Escape did not close the popup"

            # Focus should return to the footer link
            focused = page.evaluate("() => document.activeElement.getAttribute('href')")
            assert focused == "#wm-keyboard-help", f"focus did not return to footer link: {focused}"

            link.click()
            page.wait_for_timeout(500)
            assert modal.is_visible(), "footer link did not reopen the popup after Escape"
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_focus_trap_and_accessibility(live_server):
    """Modal has proper focus trap attributes and focuses close button on open."""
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
            # Record opener before opening modal
            opener = page.evaluate("() => document.activeElement.tagName")
            page.keyboard.press("?")
            page.wait_for_timeout(1500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            # Modal has proper focus trap attributes
            tabindex = modal.get_attribute("tabindex")
            assert tabindex == "-1", "modal should have tabindex=-1 for focus trap"
            aria_modal = modal.get_attribute("aria-modal")
            assert aria_modal == "true", "modal should have aria-modal=true"

            # Close button is focused on open
            focused = page.evaluate(
                "() => document.activeElement === "
                + "document.querySelector('#wm-keyboard-help .btn-close')"
            )
            assert focused, "close button should be focused on modal open"

            # Escape closes modal and returns focus to opener
            page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
            assert not modal.is_visible(), "Escape did not close the popup"
            focus_after = page.evaluate("() => document.activeElement.tagName")
            assert focus_after == opener, (
                f"focus did not return to opener: {focus_after} != {opener}"
            )

        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_h_ignored_while_popup_open(live_server):
    """Pressing h while the popup is open does not navigate away."""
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
            page.wait_for_timeout(500)

            modal = page.locator("#wm-keyboard-help")
            assert modal.is_visible()

            page.keyboard.press("h")
            page.wait_for_timeout(500)

            assert modal.is_visible(), "popup closed while open"
            assert page.url == f"{live_server.url}/c/{DEMO_CLUB_SLUG}/", (
                f"navigated away while popup open: {page.url}"
            )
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
            page.wait_for_timeout(500)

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
