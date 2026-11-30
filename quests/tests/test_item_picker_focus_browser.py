"""Browser regression test for the item picker focus fix and shortcut fix.

Covers:
- Typing "wolf shop" quickly into the picker keeps focus in the search box
  and never leaves the page (at 1280 and 390 px).
- Arrow keys move aria-activedescendant; Enter picks the highlighted result.
- Space inserts a space (does not press a result button).
- Shortcuts do not fire while focus is in the search box.
- Shortcuts navigate to correct /c/<slug>/... URLs from the page body.

Run with: pytest -n0 -m browser quests/tests/test_item_picker_focus_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from items.models import Item

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def quest_create_page(club, club_admin, live_server):
    """Yield (page, club, server_url) for the new quest page as a logged-in club admin."""
    Item.objects.create(club=club, name="Wolf Pelt", value_cp=100)
    Item.objects.create(club=club, name="Wolf Shop Sign", value_cp=50)

    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(f"{live_server.url}/c/{club.slug}/quests/manage/new/")
        page.wait_for_load_state("networkidle")
        try:
            yield page, club, live_server.url
        finally:
            context.close()
            browser.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_picker_keeps_focus_while_typing(quest_create_page, width):
    """Typing "wolf shop" quickly keeps focus in the search box and never leaves the page."""
    page, club, server_url = quest_create_page
    page.set_viewport_size({"width": width, "height": 800})

    # Find the first search input (for the requirement item picker).
    search = page.locator('input[type="search"][name="q"]').first
    expect(search).to_be_visible()
    search.click()
    expect(search).to_be_focused()

    # Type quickly without pausing.
    search.press_sequentially("wolf shop", delay=10)

    # Focus must remain in the search box.
    expect(search).to_be_focused()
    expect(search).to_have_value("wolf shop")

    # URL must not change (no shortcut navigation).
    expect(page).to_have_url(f"{server_url}/c/{club.slug}/quests/manage/new/")

    # Results should show and aria-activedescendant should point at a visible option.
    results = page.locator(".wm-item-picker-result")
    expect(results.first).to_be_visible()
    active_desc = search.get_attribute("aria-activedescendant")
    assert active_desc is not None, "aria-activedescendant should be set on the search input"
    active_option = page.locator(f"#{active_desc}")
    expect(active_option).to_be_visible()


@pytest.mark.parametrize("width", [1280, 390])
def test_arrow_keys_and_enter_pick_result(quest_create_page, width):
    """ArrowDown/ArrowUp move aria-activedescendant; Enter picks the highlighted result."""
    page, club, server_url = quest_create_page
    page.set_viewport_size({"width": width, "height": 800})

    search = page.locator('input[type="search"][name="q"]').first
    expect(search).to_be_visible()
    search.click()
    search.press_sequentially("wolf", delay=10)

    # Scope to the first picker's results container.
    search_id = search.get_attribute("id")
    results_container = page.locator(f"#{search_id.replace('_search', '_results')}")
    results = results_container.locator(".wm-item-picker-result")
    expect(results.first).to_be_visible()
    expect(results).to_have_count(2)

    # First option should be highlighted by default after results arrive.
    active_desc = search.get_attribute("aria-activedescendant")
    assert active_desc is not None, "aria-activedescendant should be set after results arrive"
    first_id = active_desc

    # ArrowDown moves to the next option.
    search.press("ArrowDown")
    page.wait_for_timeout(50)
    active_desc = search.get_attribute("aria-activedescendant")
    assert active_desc is not None
    assert active_desc != first_id, "ArrowDown should move aria-activedescendant"

    # Enter picks the highlighted result.
    # The hidden input for the first picker is the first input[name$="-item"] on the page.
    hidden_input = page.locator('input[type="hidden"][name$="-item"]').first
    before_value = hidden_input.input_value()
    search.press("Enter")
    page.wait_for_timeout(50)

    # Hidden input should now hold the selected item id.
    after_value = hidden_input.input_value()
    assert after_value != before_value, "Enter should set the hidden item input"
    assert after_value != "", "Hidden item input should not be empty after pick"

    # Results should be hidden.
    assert "show" not in results_container.get_attribute("class")

    # Focus should go to the quantity field or back to the search box.
    focused = page.evaluate("document.activeElement && document.activeElement.tagName")
    assert focused in ("INPUT",), f"Focus should be on an input, got {focused}"


def test_space_types_space_in_search(quest_create_page):
    """Space inserts a space in the search box, does not press a result button."""
    page, club, server_url = quest_create_page

    search = page.locator('input[type="search"][name="q"]').first
    expect(search).to_be_visible()
    search.click()
    search.press_sequentially("wolf", delay=10)

    # Scope to the first picker's results container.
    search_id = search.get_attribute("id")
    results_container = page.locator(f"#{search_id.replace('_search', '_results')}")
    results = results_container.locator(".wm-item-picker-result")
    expect(results.first).to_be_visible()

    # Press space - it should insert a space, not activate a button.
    search.press(" ")
    page.wait_for_timeout(50)

    expect(search).to_have_value("wolf ")
    # Focus must remain in the search box.
    expect(search).to_be_focused()
    # Results list should still be open.
    assert "show" in results_container.get_attribute("class")


def test_shortcuts_do_not_fire_in_search_box(quest_create_page):
    """Pressing "s" in the search box does not navigate away."""
    page, club, server_url = quest_create_page

    search = page.locator('input[type="search"][name="q"]').first
    expect(search).to_be_visible()
    search.click()
    search.press_sequentially("wolf", delay=10)

    # Press "s" while focus is in the search box.
    search.press("s")
    page.wait_for_timeout(50)

    # URL must not change.
    expect(page).to_have_url(f"{server_url}/c/{club.slug}/quests/manage/new/")
    expect(search).to_have_value("wolfs")
    expect(search).to_be_focused()


def test_shortcut_s_from_body_navigates_to_shops(quest_create_page):
    """Pressing "s" with focus on the body navigates to /c/<slug>/shops/."""
    page, club, server_url = quest_create_page

    # Focus the search input, then blur it to move focus to body.
    search = page.locator('input[type="search"][name="q"]').first
    expect(search).to_be_visible()
    search.click()
    search_id = search.get_attribute("id")
    page.evaluate("(id) => document.getElementById(id)?.blur()", search_id)
    page.wait_for_timeout(50)

    # Verify focus is not in an input.
    focused_tag = page.evaluate("document.activeElement && document.activeElement.tagName")
    assert focused_tag != "INPUT", f"Focus should not be on an input, got {focused_tag}"

    # Press "s" - should navigate to shops.
    page.keyboard.press("s")
    page.wait_for_timeout(500)

    expect(page).to_have_url(f"{server_url}/c/{club.slug}/shops/")


def test_wmShortcuts_getClubSlug_and_buildUrl(quest_create_page):
    """Unit-style check of wmShortcuts.getClubSlug/buildUrl through page.evaluate."""
    page, club, server_url = quest_create_page

    slug = page.evaluate("window.wmShortcuts.getClubSlug()")
    assert slug == club.slug, f"getClubSlug should return {club.slug}, got {slug}"

    url = page.evaluate("window.wmShortcuts.buildUrl('/shops/')")
    assert url == f"/c/{club.slug}/shops/", (
        f"buildUrl('/shops/') should return /c/{club.slug}/shops/, got {url}"
    )


def test_no_slug_page_does_not_navigate_on_shortcut(club_admin, live_server):
    """On a page without /c/<slug>/ (e.g. site home), pressing "s" must not navigate."""
    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(f"{live_server.url}/")
        page.wait_for_load_state("networkidle")
        try:
            before_url = page.url
            page.click("body")
            page.wait_for_timeout(50)

            page.keyboard.press("s")
            page.wait_for_timeout(500)

            expect(page).to_have_url(before_url)
        finally:
            context.close()
            browser.close()
