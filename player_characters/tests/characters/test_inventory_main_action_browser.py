"""Browser test: Wear and Use buttons on an inventory row never cover AC or value on phone.

Uses demo data at 320, 375 and 414 px. Covers Pip Quickfoot's Leather Armor (Wear) as gm@example.com
and Aria Windrunner's Healing potion (Use) as Aria's owner. Asserts the main action box never
intersects the AC preview, phone-only summary or "more" toggle, is at least 43.5 px wide/tall,
and the page never scrolls sideways.
"""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from player_characters.models import Character
from player_items.models import PlayerItem

# Measure boxes inside the page so assertions run on real layout rectangles.
MEASURE = """
(itemName) => {
  const rows = Array.from(document.querySelectorAll(
    '.wm-sheet-inventory tbody tr[id^="inventory-row-"]'
  ));
  const row = rows.find(r => r.textContent.includes(itemName));
  if (!row) return {found: false};
  const action = row.querySelector('.wm-inv-main-action');
  const acPreview = row.querySelector('.wm-ac-preview--up, .wm-ac-preview--down');
  const summary = row.querySelector('.wm-inv-summary.wm-inv-phone-only');
  const moreToggle = row.querySelector('.wm-row-menu-toggle');
  const intersect = (a, b) => {
    if (!a || !b) return false;
    const ra = a.getBoundingClientRect();
    const rb = b.getBoundingClientRect();
    return !(
      ra.right <= rb.left
      || ra.left >= rb.right
      || ra.bottom <= rb.top
      || ra.top >= rb.bottom
    );
  };
  const ar = action ? action.getBoundingClientRect() : null;
  return {
    found: true,
    actionOverlapsAc: action && acPreview ? intersect(action, acPreview) : false,
    actionOverlapsSummary: action && summary ? intersect(action, summary) : false,
    actionOverlapsMore: action && moreToggle ? intersect(action, moreToggle) : false,
    actionWidth: ar ? ar.width : 0,
    actionHeight: ar ? ar.height : 0,
    scrollWidth: document.documentElement.scrollWidth,
  };
}
"""

WIDTHS = [320, 375, 414]


def _open_and_measure(live_server, width, character_name, item_name, login_email):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name=character_name)
    PlayerItem.objects.get_or_create(
        club=character.club,
        character=character,
        name=item_name,
        defaults={"quantity": 1},
    )
    client = Client()
    User = get_user_model()
    user = User.objects.get(email=login_email)
    client.force_login(user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            page.locator("#sheet-inventory").wait_for()
            page.evaluate("document.querySelector('[data-wm-inv-fold]')?.click()")
            result = page.evaluate(MEASURE, item_name)
        finally:
            browser.close()
    return result


@pytest.mark.browser
@pytest.mark.story("U1660")
@pytest.mark.parametrize("width", WIDTHS)
def test_inventory_main_action_no_overlap(transactional_db, live_server, width):
    """Wear on Pip's Leather Armor and Use on Aria's Healing potion never cover row text."""
    # Wear case: Pip Quickfoot's Leather Armor as gm@example.com.
    wear = _open_and_measure(live_server, width, "Pip Quickfoot", "Leather Armor", "gm@example.com")
    assert wear["found"], f"{width}: Pip's Leather Armor row not found"
    assert not wear["actionOverlapsAc"], f"{width}: Wear action overlaps AC preview"
    assert not wear["actionOverlapsSummary"], f"{width}: Wear action overlaps summary"
    assert not wear["actionOverlapsMore"], f"{width}: Wear action overlaps more toggle"
    assert wear["actionWidth"] >= 43.5, (
        f"{width}: Wear action width {wear['actionWidth']}px < 43.5px"
    )
    assert wear["actionHeight"] >= 43.5, (
        f"{width}: Wear action height {wear['actionHeight']}px < 43.5px"
    )
    assert wear["scrollWidth"] <= width, (
        f"{width}: scroll width {wear['scrollWidth']}px > viewport {width}px"
    )

    # Use case: Aria Windrunner's Healing potion as Aria's owner.
    use = _open_and_measure(
        live_server, width, "Aria Windrunner", "Healing potion", "alice@example.com"
    )
    assert use["found"], f"{width}: Aria's Healing potion row not found"
    assert not use["actionOverlapsSummary"], f"{width}: Use action overlaps summary"
    assert not use["actionOverlapsMore"], f"{width}: Use action overlaps more toggle"
    assert use["actionWidth"] >= 43.5, f"{width}: Use action width {use['actionWidth']}px < 43.5px"
    assert use["actionHeight"] >= 43.5, (
        f"{width}: Use action height {use['actionHeight']}px < 43.5px"
    )
    assert use["scrollWidth"] <= width, (
        f"{width}: scroll width {use['scrollWidth']}px > viewport {width}px"
    )
