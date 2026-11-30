"""Browser regression test for the command palette hint visibility.

Covers:
- Palette hint 'Press ? for all keyboard shortcuts' is hidden at 390 px.
- Palette hint is visible at 1280 px.

Run with: uv run pytest -m browser accounts/tests/test_palette_hint_browser.py
"""

import pytest
from playwright.sync_api import sync_playwright

from accounts.tests.test_shortcuts_browser import (
    DEMO_CLUB_SLUG,
    _login,
    _seed_demo,
)


@pytest.mark.browser
@pytest.mark.django_db
def test_palette_hint_hidden_at_390(live_server):
    """The palette hint 'Press ? for all keyboard shortcuts' is hidden at 390 px."""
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

            # Open command palette with Ctrl+K
            page.keyboard.press("Control+KeyK")
            page.wait_for_timeout(200)

            palette = page.locator(".wm-command-palette")
            assert palette.is_visible(), "command palette did not open"

            # Hint should be hidden at 390px (d-none d-sm-inline)
            hint = page.locator(".wm-command-hint")
            assert hint.count() > 0, "hint not in DOM"
            assert not hint.is_visible(), "palette hint should be hidden at 390 px"

            # Verify hint is not clipped (bounding box inside palette)
            hint_box = hint.bounding_box()
            assert hint_box is None or hint_box.width == 0, (
                "hint should have zero width when hidden"
            )
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.browser
@pytest.mark.django_db
def test_palette_hint_visible_at_1280(live_server):
    """The palette hint 'Press ? for all keyboard shortcuts' is visible at 1280 px."""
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

            # Open command palette with Ctrl+K
            page.keyboard.press("Control+KeyK")
            page.wait_for_timeout(200)

            palette = page.locator(".wm-command-palette")
            assert palette.is_visible(), "command palette did not open"

            # Hint should be visible at 1280px
            hint = page.locator(".wm-command-hint")
            assert hint.count() > 0, "hint not in DOM"
            assert hint.is_visible(), "palette hint should be visible at 1280 px"

            # Hint text should be present
            hint_text = hint.inner_text()
            assert (
                "Press" in hint_text
                and "?" in hint_text
                and "keyboard shortcuts" in hint_text.lower()
            )
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"
