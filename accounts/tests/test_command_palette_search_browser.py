"""Browser test for Ctrl+K search of club records.

Covers:
- Ctrl+K opens the palette listing the side-menu entries first.
- Typing fetches club records (characters, items, shops, quests, people)
  from accounts:search and appends them after the menu links, grouped by kind.
- ArrowDown to a record row and Enter opens it.

Run with: uv run pytest -m browser accounts/tests/test_command_palette_search_browser.py
"""

import pytest
from playwright.sync_api import expect, sync_playwright

from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"


_SESSION = {}


def _seed_demo(email=DEMO_PLAYER_EMAIL):
    """Seed the demo club and log the demo user in server-side."""
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.test import Client

    call_command("seed_demo", verbosity=0)
    client = Client()
    client.force_login(get_user_model().objects.get(email=email))
    _SESSION["id"] = client.cookies["sessionid"].value


def _login(page, live_server):
    page.context.add_cookies(
        [{"name": "sessionid", "value": _SESSION["id"], "url": live_server.url}]
    )


def _blur(page):
    page.evaluate("() => { document.activeElement.blur(); }")


def _press_ctrl(page, key):
    page.keyboard.down("Control")
    page.keyboard.press(key)
    page.keyboard.up("Control")


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize(
    "viewport", [{"width": 390, "height": 800}, {"width": 1280, "height": 800}]
)
def test_command_palette_search_lists_menu_links_then_records(live_server, viewport):
    """Ctrl+K shows menu links first, then search results; Enter opens a record."""
    _seed_demo()
    aria_pk = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Aria Windrunner").pk

    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            _login(page, live_server)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            palette = page.locator(".wm-command-palette")

            _blur(page)
            _press_ctrl(page, "KeyK")
            palette.wait_for(state="visible", timeout=5000)
            assert palette.is_visible()

            menu_labels = [t.strip() for t in page.locator(".wm-menu-link").all_text_contents()]

            page.locator(".wm-command-input").press_sequentially("Aria")
            # Results load 200 ms after typing stops.
            expect(page.locator(".wm-command-heading").filter(has_text="Characters")).to_be_visible(
                timeout=5000
            )

            expect(page.locator(".wm-command-heading").filter(has_text="Actions")).to_have_count(0)

            # Every menu row comes before the first result row.
            row_labels = [
                t.strip() for t in page.locator(".wm-command-item-label").all_text_contents()
            ]
            menu_label_set = set(menu_labels)
            first_result = next(
                (i for i, label in enumerate(row_labels) if label not in menu_label_set),
                len(row_labels),
            )
            assert all(label in menu_label_set for label in row_labels[:first_result])
            assert "Aria Windrunner" in row_labels[first_result:]

            # ArrowDown to the Aria Windrunner row, then Enter opens it.
            target_index = row_labels.index("Aria Windrunner")
            for _ in range(target_index):
                page.keyboard.press("ArrowDown")
            with page.expect_navigation():
                page.keyboard.press("Enter")
            assert page.url.rstrip(
                "/"
            ) == f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{aria_pk}".rstrip("/")
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


@pytest.mark.story("U571")
@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize(
    "viewport", [{"width": 390, "height": 800}, {"width": 1280, "height": 800}]
)
def test_command_palette_gm_action_opens_adjust(live_server, viewport):
    """A GM types "award aria", arrows to the loot action and Enter opens adjust."""
    _seed_demo("gm@example.com")
    aria_pk = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Aria Windrunner").pk

    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            _login(page, live_server)
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            _blur(page)
            _press_ctrl(page, "KeyK")
            page.locator(".wm-command-palette").wait_for(state="visible", timeout=5000)
            page.locator(".wm-command-input").press_sequentially("award aria")
            expect(page.locator(".wm-command-heading").filter(has_text="Actions")).to_be_visible(
                timeout=5000
            )

            row_labels = [
                t.strip() for t in page.locator(".wm-command-item-label").all_text_contents()
            ]
            for _ in range(row_labels.index("Award loot to Aria Windrunner")):
                page.keyboard.press("ArrowDown")
            with page.expect_navigation():
                page.keyboard.press("Enter")
            assert page.url.rstrip("/") == (
                f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{aria_pk}/adjust"
            )
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"
