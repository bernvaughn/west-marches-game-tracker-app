"""Browser regression test for the item picker selected state on quest forms.

Covers the shared picker widget's JavaScript behaviour, which Django tests
cannot exercise:
- On page load, a saved requirement row shows the picked item (symbol, name,
  value) instead of an empty search box.
- Picking an item from the search results shows the item in the row.
- Change shows the search box again; Remove clears the choice.

Login uses a server-side session cookie. Waits use Playwright ``expect``
assertions, which work under the app CSP (no unsafe-eval).

Run with: pytest -n0 -m browser quests/tests/test_item_picker_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from items.models import Item
from quests.models import Quest, QuestRequirement

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def edit_page(club, club_admin, live_server):
    """Yield (page, quest_item, wolf_item) on the edit page of a seeded quest."""
    quest_item = Item.objects.create(club=club, name="Bear Pelt", symbol="🐻", value_cp=100)
    wolf_item = Item.objects.create(club=club, name="Wolf Pelt", symbol="🐺", value_cp=100)
    quest = Quest.objects.create(club=club, name="Pelts for the Tanner")
    QuestRequirement.objects.create(quest=quest, item=quest_item, quantity=3)

    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(f"{live_server.url}/c/{club.slug}/quests/manage/{quest.pk}/edit/")
        page.wait_for_load_state("networkidle")
        try:
            yield page, quest_item, wolf_item
        finally:
            context.close()
            browser.close()


def test_edit_page_shows_saved_item_on_load(edit_page):
    """A saved requirement row shows the chosen item on page load."""
    page, quest_item, _wolf_item = edit_page

    # The first picker is the saved requirement row: it shows the item chip.
    first_picker = page.locator(".wm-item-picker").first
    expect(first_picker.locator(".wm-item-picker-chip")).to_be_visible()
    expect(first_picker.locator(".wm-item-picker-chip")).to_contain_text("Bear Pelt")
    expect(first_picker.locator(".wm-item-picker-chip")).to_contain_text("1 gp")
    # The hidden input still holds the item id so Save keeps working
    expect(first_picker.locator('input[type="hidden"]')).to_have_value(str(quest_item.pk))
    # The search box is hidden for the picked row
    expect(first_picker.locator(".wm-item-picker-search")).to_be_hidden()


def test_pick_change_remove_cycle(edit_page):
    """Picking an item shows it; Change brings the search back; Remove clears it."""
    page, _quest_item, wolf_item = edit_page

    # The second picker is the first empty requirement row.
    empty_picker = page.locator(".wm-item-picker").nth(1)
    search = empty_picker.locator(".wm-item-picker-search input")

    # Start typing: results arrive via htmx.
    search.fill("wolf")
    result = page.locator(".wm-item-picker-result").filter(has_text="Wolf Pelt").first
    expect(result).to_be_visible()
    result.click()

    # The row now shows the chosen item and hides the search box.
    expect(empty_picker.locator(".wm-item-picker-chip")).to_contain_text("Wolf Pelt")
    expect(empty_picker.locator(".wm-item-picker-chip")).to_contain_text("1 gp")
    expect(empty_picker.locator('input[type="hidden"]')).to_have_value(str(wolf_item.pk))
    expect(empty_picker.locator(".wm-item-picker-search")).to_be_hidden()

    # Change shows the search box again and keeps the old choice until a new pick.
    empty_picker.locator(".wm-item-picker-change").click()
    expect(empty_picker.locator(".wm-item-picker-search")).to_be_visible()
    expect(empty_picker.locator('input[type="hidden"]')).to_have_value(str(wolf_item.pk))

    # Remove clears the choice and shows the search box.
    empty_picker.locator(".wm-item-picker-remove").click()
    expect(empty_picker.locator(".wm-item-picker-chip")).to_have_count(0)
    expect(empty_picker.locator('input[type="hidden"]')).to_have_value("")
    expect(empty_picker.locator(".wm-item-picker-search")).to_be_visible()
