"""Browser test: to-do card modals keep `.modal-content` when the ready refresh fails."""

import pytest
from playwright.sync_api import expect, sync_playwright

from accounts.tests.test_sell_junk_browser import _seed, _session_id


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U835")
def test_todo_modals_keep_modal_content_without_refresh(live_server, club, monkeypatch):
    monkeypatch.setattr("accounts.dashboard_ready.has_healing_potions", lambda *a: True)
    user, shop, character, item = _seed(club)
    session_id = _session_id(user)
    content = "#app-modal .modal-dialog > .modal-content"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.route("**/dashboard/partial/ready/**", lambda route: route.abort())
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.wait_for_load_state("networkidle")

            page.locator("#dashboard-card-ready a:has-text('junk item')").first.click()
            expect(page.locator(content)).to_be_visible(timeout=5000)
            page.keyboard.press("Escape")
            expect(page.locator("#app-modal.show")).to_have_count(0, timeout=5000)

            page.locator("#dashboard-card-ready a:has-text('Buy healing potions')").click()
            expect(page.locator(content)).to_be_visible(timeout=5000)
        finally:
            browser.close()
