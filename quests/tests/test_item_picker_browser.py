"""Browser regression test for the item picker selected state on quest forms.

Covers the shared picker widget's JavaScript behaviour, which Django tests
cannot exercise:
- On page load, a saved requirement row shows the picked item (symbol, name,
  value) instead of an empty search box.
- Picking an item from the search results shows the item in the row.
- Change shows the search box again; Remove clears the choice.
- Change then picking a new item replaces the old chip instead of leaving both.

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
    """Yield (page, bear_item, wolf_item, lion_item) on the edit page of a seeded quest."""
    bear_item = Item.objects.create(club=club, name="Bear Pelt", symbol="🐻", value_cp=100)
    wolf_item = Item.objects.create(club=club, name="Wolf Pelt", symbol="🐺", value_cp=100)
    lion_item = Item.objects.create(club=club, name="Lion Pelt", symbol="🦁", value_cp=200)
    quest = Quest.objects.create(club=club, name="Pelts for the Tanner")
    QuestRequirement.objects.create(quest=quest, item=bear_item, quantity=3)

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
            yield page, bear_item, wolf_item, lion_item
        finally:
            context.close()
            browser.close()


def pick_item(page, picker, item_name):
    """Pick an item from a picker's search results by typing its name and clicking."""
    search = picker.locator(".wm-item-picker-search input")
    search.fill(item_name)
    result = page.locator(".wm-item-picker-result").filter(has_text=item_name).first
    expect(result).to_be_visible()
    result.click()


def test_edit_page_shows_saved_item_on_load(edit_page):
    """A saved requirement row shows the chosen item on page load."""
    page, bear_item, _wolf_item, _lion_item = edit_page

    # The first picker is the saved requirement row: it shows the item chip.
    first_picker = page.locator(".wm-item-picker").first
    expect(first_picker.locator(".wm-item-picker-chip")).to_be_visible()
    expect(first_picker.locator(".wm-item-picker-chip")).to_contain_text("Bear Pelt")
    expect(first_picker.locator(".wm-item-picker-chip")).to_contain_text("1 gp")
    # The hidden input still holds the item id so Save keeps working
    expect(first_picker.locator('input[type="hidden"]')).to_have_value(str(bear_item.pk))
    # The search box is hidden for the picked row
    expect(first_picker.locator(".wm-item-picker-search")).to_be_hidden()


def test_pick_change_remove_cycle(edit_page):
    """Picking an item shows it; Change brings the search back; Remove clears it."""
    page, _bear_item, wolf_item, _lion_item = edit_page

    # The second picker is the first empty requirement row.
    empty_picker = page.locator(".wm-item-picker").nth(1)

    pick_item(page, empty_picker, "Wolf Pelt")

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


def test_change_then_pick_replaces_chip_on_saved_row(edit_page):
    """Change on a saved row, then pick a new item: exactly one chip, the new item."""
    page, bear_item, wolf_item, _lion_item = edit_page

    # The first picker is the saved requirement row showing Bear Pelt.
    saved_picker = page.locator(".wm-item-picker").first

    # Change brings the search box back and keeps the old choice.
    saved_picker.locator(".wm-item-picker-change").click()
    expect(saved_picker.locator(".wm-item-picker-search")).to_be_visible()
    expect(saved_picker.locator('input[type="hidden"]')).to_have_value(str(bear_item.pk))

    # Pick a different item.
    pick_item(page, saved_picker, "Wolf Pelt")

    # Exactly one chip: Wolf Pelt replaces Bear Pelt.
    expect(saved_picker.locator(".wm-item-picker-chip")).to_have_count(1)
    expect(saved_picker.locator(".wm-item-picker-chip")).to_contain_text("Wolf Pelt")
    expect(saved_picker.locator(".wm-item-picker-chip")).not_to_contain_text("Bear Pelt")
    expect(saved_picker.locator('input[type="hidden"]')).to_have_value(str(wolf_item.pk))
    expect(saved_picker.locator(".wm-item-picker-search")).to_be_hidden()

    # Remove on the replaced chip clears the field.
    saved_picker.locator(".wm-item-picker-remove").click()
    expect(saved_picker.locator(".wm-item-picker-chip")).to_have_count(0)
    expect(saved_picker.locator('input[type="hidden"]')).to_have_value("")
    expect(saved_picker.locator(".wm-item-picker-search")).to_be_visible()


def test_pick_then_change_then_pick_replaces_chip(edit_page):
    """Pick an item in-session, Change, then pick a different item: one chip, new item."""
    page, _bear_item, wolf_item, lion_item = edit_page

    # The second picker is the first empty requirement row.
    empty_picker = page.locator(".wm-item-picker").nth(1)

    # Pick Wolf Pelt.
    pick_item(page, empty_picker, "Wolf Pelt")
    expect(empty_picker.locator(".wm-item-picker-chip")).to_have_count(1)
    expect(empty_picker.locator(".wm-item-picker-chip")).to_contain_text("Wolf Pelt")
    expect(empty_picker.locator('input[type="hidden"]')).to_have_value(str(wolf_item.pk))

    # Change brings the search back; pick Lion Pelt instead.
    empty_picker.locator(".wm-item-picker-change").click()
    expect(empty_picker.locator(".wm-item-picker-search")).to_be_visible()
    pick_item(page, empty_picker, "Lion Pelt")

    # Exactly one chip: Lion Pelt replaces Wolf Pelt.
    expect(empty_picker.locator(".wm-item-picker-chip")).to_have_count(1)
    expect(empty_picker.locator(".wm-item-picker-chip")).to_contain_text("Lion Pelt")
    expect(empty_picker.locator(".wm-item-picker-chip")).not_to_contain_text("Wolf Pelt")
    expect(empty_picker.locator('input[type="hidden"]')).to_have_value(str(lion_item.pk))
    expect(empty_picker.locator(".wm-item-picker-search")).to_be_hidden()
