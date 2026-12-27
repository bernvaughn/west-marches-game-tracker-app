"""Browser test: marking junk updates the sheet in place."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from player_characters.models import Character
from tests.browser import new_page, session_cookie


@pytest.mark.browser
@pytest.mark.story("U868")
@pytest.mark.parametrize("width", [390, 1280])
def test_junk_saves_without_navigation(transactional_db, live_server, width):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    session = session_cookie(character.owner.user)
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=width, height=844)
        try:
            page.goto(url + "?tab=inventory")
            page.wait_for_load_state("networkidle")
            page.evaluate("window.__noNav = 1")
            # The Junk group starts folded, so its rows are not clickable. Use a row outside it.
            link = page.locator(
                '#sheet-inventory tbody:not(.wm-inv-junk-body) a[href*="/junk/"]'
            ).first
            row_id = link.locator("xpath=ancestor::tr[1]").get_attribute("id")
            for qty, expect_pill in (("1", True), ("0", False)):
                link.locator("xpath=ancestor::div[contains(@class,'wm-row-actions')][1]").locator(
                    '[data-bs-toggle="dropdown"]'
                ).click()
                link.click()
                page.wait_for_selector("#app-modal.show input[name=quantity]")
                page.fill("#app-modal input[name=quantity]", qty)
                page.click("#app-modal button[type=submit]")
                page.wait_for_selector("#app-modal.show", state="hidden")
                page.wait_for_load_state("networkidle")
                assert page.evaluate("window.__noNav") == 1
                assert "tab=inventory" in page.url
                link = page.locator(f'#{row_id} a[href*="/junk/"]').first
                pill = page.locator(f'#{row_id} .wm-badge:has-text("Junk")')
                pill.first.wait_for(state="attached" if expect_pill else "detached")
                page.evaluate(
                    "document.querySelector('[data-wm-inv-fold][aria-expanded=false]')?.click()"
                )
                link = page.locator(f'#{row_id} a[href*="/junk/"]').first
            assert page.evaluate("document.documentElement.scrollWidth") <= width
        finally:
            browser.close()
