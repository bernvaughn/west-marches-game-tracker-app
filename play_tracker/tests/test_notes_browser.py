"""Browser test: notes autosave without a reload, under the real CSP."""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright

from conftest import csp_violations
from play_tracker.tests import factories

pytestmark = [pytest.mark.story("U767")]


@pytest.mark.browser
def test_notes_autosave_and_conditions(
    transactional_db, _csp_guard, live_server, club, player, character
):
    copy = factories.make_play_copy(character)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    url += "?tab=notes"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            page.evaluate("window.__marker = 1")
            status = page.locator("[data-notes-status]")
            page.locator("#pc-notes-text").fill("Found a key")
            status.get_by_text("Saved").wait_for(timeout=5000)
            assert page.evaluate("window.__marker") == 1
            assert not page.locator("[data-notes-save]").is_visible()
            field = page.locator("#pc-new-condition")
            field.fill("Prone")
            field.press("Enter")
            page.locator("[data-notes-conditions] li").get_by_text("Prone").wait_for()
            field.fill("Dazed")
            field.press("Enter")
            page.locator("[data-notes-conditions] li").get_by_text("Dazed").wait_for()
            assert page.locator("[data-notes-conditions] li").count() == 2
            page.get_by_role("button", name="Remove condition Dazed").click()
            page.locator("[data-notes-conditions] li").nth(1).wait_for(state="detached")
            assert page.evaluate("window.__marker") == 1
            for button in page.locator("#pc-notes button:visible:not([data-notes-default])").all():
                assert button.bounding_box()["height"] >= 44
            page.get_by_role("button", name="Remove condition Prone").click()
            page.locator("[data-notes-conditions] li").first.wait_for(state="detached")
            page.reload()
            page.wait_for_load_state("networkidle")
            assert page.locator("#pc-notes-text").input_value() == "Found a key"
            assert page.locator("[data-notes-conditions] li").count() == 0
        finally:
            browser.close()
    violations = csp_violations(_csp_guard)
    assert violations == [], "CSP violations:\n  " + "\n  ".join(violations)
