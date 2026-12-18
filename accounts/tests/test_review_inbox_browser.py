"""Browser test for the review inbox keys (U575).

Run with: uv run pytest -m browser accounts/tests/test_review_inbox_browser.py
"""

import time
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from accounts import review_inbox as registry
from accounts.tests._inbox_fake import FakeSource

pytestmark = pytest.mark.story("U575")


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _ready(key):
    """JS: the preview for this item is loaded and htmx has bound its forms."""
    return (
        f"document.querySelector('[data-preview-key=\"{key}\"]') !== null"
        f" && document.getElementById('inbox-preview').dataset.settledKey === '{key}'"
    )


@pytest.fixture
def source():
    fake = FakeSource(key="fake", label="Fake queue")
    now = timezone.now()
    fake.add("one", now - timedelta(days=3), title="First")
    fake.add("two", now - timedelta(days=2), title="Second")
    fake.add("three", now - timedelta(days=1), title="Third", quick_approve=False)
    registry.register(fake)
    yield fake
    registry.unregister("fake")


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_keys_move_decide_and_ignore_text_fields(
    transactional_db, live_server, club, game_master, source, width
):
    client = Client()
    client.force_login(game_master)
    session_id = client.cookies["sessionid"].value

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/review/")
            page.wait_for_load_state("networkidle")

            page.keyboard.press("j")
            _wait_for(page, _ready("one"))
            assert page.locator("[data-inbox-row].active").inner_text().startswith("First")

            page.keyboard.press("j")
            _wait_for(page, _ready("two"))
            page.keyboard.press("k")
            _wait_for(page, _ready("one"))

            # Keys do nothing inside the reason box.
            page.keyboard.press("r")
            assert page.evaluate("document.activeElement.id") == "inbox-reason"
            page.keyboard.type("jao")
            assert page.input_value("#inbox-reason") == "jao"
            assert page.locator("[data-inbox-row].active").inner_text().startswith("First")
            page.keyboard.press("Escape")
            assert page.evaluate("document.activeElement.id") != "inbox-reason"

            # a approves the first item. The next one is selected.
            page.keyboard.press("a")
            _wait_for(page, _ready("two"))
            assert [c["action"] for c in source.calls] == ["approve"]
            assert page.locator("[data-inbox-row]").count() == 2

            # The third item does not allow a keyboard approve.
            page.keyboard.press("j")
            _wait_for(page, _ready("three"))
            page.keyboard.press("a")
            assert "Press o" in page.inner_text("#inbox-hint")
            assert len(source.calls) == 1

            # r then Enter rejects.
            page.keyboard.press("k")
            _wait_for(page, _ready("two"))
            page.keyboard.press("r")
            page.keyboard.press("Enter")
            _wait_for(page, "document.querySelectorAll('[data-inbox-row]').length === 1")
            assert [c["action"] for c in source.calls] == ["approve", "reject"]

            _wait_for(page, _ready("three"))
            # o opens the item page.
            page.keyboard.press("o")
            page.wait_for_url("**/open/three/")
        finally:
            browser.close()


@pytest.mark.browser
def test_touch_buttons_decide_and_hint_is_hidden(
    transactional_db, live_server, club, game_master, source
):
    client = Client()
    client.force_login(game_master)
    session_id = client.cookies["sessionid"].value

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/review/")
            page.wait_for_load_state("networkidle")
            assert not page.locator(".wm-key-hint").is_visible()
            buttons = page.locator("[data-inbox-row] .btn")
            for i in range(buttons.count()):
                box = buttons.nth(i).bounding_box()
                assert box["height"] >= 44 and box["width"] >= 44

            page.locator("[data-inbox-row]").nth(1).locator("[data-inbox-reject]").tap()
            _wait_for(page, _ready("two"))
            _wait_for(page, "document.activeElement.id === 'inbox-reason'")

            page.locator("[data-inbox-row]").nth(0).locator("[data-inbox-approve]").tap()
            _wait_for(page, "document.querySelectorAll('[data-inbox-row]').length === 2")
            assert [c["action"] for c in source.calls] == ["approve"]
        finally:
            browser.close()


@pytest.mark.browser
def test_list_uses_the_page_width_on_desktop(
    transactional_db, live_server, club, game_master, source
):
    client = Client()
    client.force_login(game_master)
    session_id = client.cookies["sessionid"].value

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/review/")
            page.wait_for_load_state("networkidle")
            assert page.locator("#inbox-list").bounding_box()["width"] > 900
        finally:
            browser.close()
