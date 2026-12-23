"""Browser test: Use up and Add note update the Inventory row in place."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from player_characters.models import Character
from tests.browser import new_page, session_cookie


@pytest.mark.browser
@pytest.mark.story("U965")
@pytest.mark.parametrize("width", [390, 1280])
def test_note_and_use_up_update_row_in_place(transactional_db, live_server, width):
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
            link = page.locator('#sheet-inventory a[href*="/note/"].dropdown-item').first
            row_id = link.locator("xpath=ancestor::tr[1]").get_attribute("id")
            pk = row_id.rsplit("-", 1)[1]
            toggle = f'#{row_id} .wm-row-menu-toggle[data-wm-focus-key="inventory-actions-{pk}"]'
            for kind, field in (("note", "text"), ("consume", "quantity")):
                page.locator(toggle).click()
                page.locator(f'#{row_id} a[href*="/{kind}/"].dropdown-item').first.click()
                page.wait_for_selector(f"#app-modal.show [name={field}]")
                if kind == "note":
                    page.fill("#app-modal [name=text]", "A note.")
                else:
                    page.fill("#app-modal [name=quantity]", "1")
                scroll = page.evaluate("window.scrollY")
                page.click("#app-modal button[type=submit]")
                page.wait_for_selector("#app-modal.show", state="hidden")
                page.wait_for_load_state("networkidle")
                assert page.evaluate("window.__noNav") == 1
                assert "tab=inventory" in page.url
                assert page.evaluate("window.scrollY") == scroll
                page.wait_for_selector(".wm-toast")
                row = page.locator(f"#{row_id}")
                if row.count():
                    page.wait_for_selector(f"#{row_id}[data-wm-flash]")
                    page.wait_for_function(
                        "key => document.activeElement.dataset.wmFocusKey === key",
                        arg=f"inventory-actions-{pk}",
                        timeout=5000,
                    )
            assert page.evaluate("document.documentElement.scrollWidth") <= width
        finally:
            browser.close()
