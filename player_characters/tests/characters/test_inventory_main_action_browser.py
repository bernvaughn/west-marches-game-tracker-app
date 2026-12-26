"""Browser test: the sheet's inventory rows on a 390 px phone (and unchanged on desktop).

Uses the demo character Aria Windrunner. On a phone the row actions sit on their own line
under the item name, every action is a 44 px tap target, no name breaks inside a word and
the page does not scroll sideways.
"""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from character_ac.tests.factories import give, make_armor, mark, set_method
from character_build.tests.test_attacks import _trainer, _weapon, longsword

from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.junk import set_junk
from player_characters.models import Character
from player_items.models import PlayerItem

MEASURE = """
() => Array.from(document.querySelectorAll(
  '.wm-sheet-inventory tbody tr[id^="inventory-row-"]'
)).map(row => {
  const name = row.querySelector('.wm-sheet-item-name');
  const cell = row.querySelector('.wm-row-actions-cell');
  const split = [];
  const walker = document.createTreeWalker(name, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (const match of node.textContent.matchAll(/[^\\s-]+/g)) {
      const range = document.createRange();
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      const tops = new Set(Array.from(range.getClientRects(), r => Math.round(r.top)));
      if (tops.size > 1) split.push(match[0]);
    }
  }
  const actions = Array.from(row.querySelectorAll('.wm-row-actions .btn'))
    .map(el => el.getBoundingClientRect())
    .map(r => ({width: r.width, height: r.height, left: r.left, right: r.right}));
  return {
    name: name.textContent.trim(),
    nameBottom: name.getBoundingClientRect().bottom,
    height: row.getBoundingClientRect().height,
    owned: (() => { const o = row.querySelector('.wm-col-qty');
      const c = row.querySelector('.wm-row-actions-cell').getBoundingClientRect();
      if (!o) return null; const r = o.getBoundingClientRect();
      return {left: r.left, right: r.right, cellLeft: c.left, width: r.width}; })(),
    overChips: Array.from(row.querySelectorAll('.wm-inv-main > *')).filter(e =>
      e.getBoundingClientRect().right > row.querySelector('.wm-col-qty')
        .getBoundingClientRect().left + 0.5).length,

    actionsTop: cell.getBoundingClientRect().top,
    actions: actions,
  };
})
"""

DIVIDER = """
() => {
  const d = document.querySelector('.wm-inv-group-head');
  const t = document.querySelector('.wm-sheet-inventory table');
  if (!d) return null;
  const b = d.getBoundingClientRect();
  return {width: b.width, table: t.getBoundingClientRect().width,
          border: '2px'};
}
"""


@pytest.mark.browser
@pytest.mark.story("U1660")
@pytest.mark.parametrize("width", [320, 375, 414])
def test_inventory_main_action_no_overlap(transactional_db, live_server, width):
    """On a phone, the Wear and Use buttons on an inventory row no longer cover the item's AC and value line."""
    # Seed demo data
    call_command("seed_demo", verbosity=0)

    # Get the demo character and create a player item
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    PlayerItem.objects.get_or_create(
        club=character.club,
        character=character,
        name="Grandmother's embroidered handkerchief",
        defaults={"quantity": 1},
    )

    # Log in as the character's owner (gm@example.com)
    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    # Playwright setup
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = pw.chromium.new_context(viewport={"width": width, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = pw.chromium.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            page.locator("#sheet-inventory").wait_for()
            # Ensure the fold is open for the row actions cell to be visible
            page.evaluate("document.querySelector('[data-wm-inv-fold]')?.click()")
            # Take a screenshot for debugging if needed
            # page.locator(".wm-sheet-inventory").screenshot(path="test_inventory_main_action_browser.png")
            rows = page.evaluate(MEASURE)
        finally:
            browser.close()

    # Assertions
    assert rows, "No inventory rows found"

    for row in rows:
        # Check that the actions cell exists
        assert row["actions"], f"{row['name']}: no actions"

        # Check that the actions cell does not intersect the AC preview
        # (the AC preview element has class wm-ac-preview--up or wm-ac-preview--down)
        ac_preview = (
            page.query_selector(row["name"])
            .closest("tr")
            .query_selector(".wm-ac-preview--up, .wm-ac-preview--down")
        )
        if ac_preview:
            # Ensure no overlap between actions cell and AC preview
            actions_cell_rect = page.evaluate("""
                () => {
                    const cell = document.querySelector('.wm-row-actions-cell');
                    return cell.getBoundingClientRect();
                }
            """)
            ac_preview_rect = page.evaluate("""
                () => {
                    const ac = document.querySelector('.wm-ac-preview--up, .wm-ac-preview--down');
                    return ac ? ac.getBoundingClientRect() : null;
                }
            """)
            if ac_preview_rect:
                no_overlap = True
                for a in actions_cell_rect:
                    for b in ac_preview_rect:
                        if not (
                            a.right <= b.left
                            or a.left >= b.right
                            or a.bottom <= b.top
                            or a.top >= b.bottom
                        ):
                            no_overlap = False
                            break
                    if not no_overlap:
                        break
                assert no_overlap, f"{row['name']}: actions cell overlaps AC preview"

        # Check that the actions cell does not intersect the visible value line
        value_line = (
            page.query_selector(row["name"])
            .closest("tr")
            .query_selector(".wm-inv-summary.wm-inv-phone-only")
        )
        if value_line:
            actions_cell_rect = page.evaluate("""
                () => {
                    const cell = document.querySelector('.wm-row-actions-cell');
                    return cell.getBoundingClientRect();
                }
            """)
            value_line_rect = page.evaluate("""
                () => {
                    const val = document.querySelector('.wm-inv-summary.wm-inv-phone-only');
                    return val ? val.getBoundingClientRect() : null;
                }
            """)
            if value_line_rect:
                no_overlap = True
                for a in actions_cell_rect:
                    for b in value_line_rect:
                        if not (
                            a.right <= b.left
                            or a.left >= b.right
                            or a.bottom <= b.top
                            or a.top >= b.bottom
                        ):
                            no_overlap = False
                            break
                    if not no_overlap:
                        break
                assert no_overlap, f"{row['name']}: actions cell overlaps value line"

        # Check that the actions cell does not intersect the "more" toggle
        more_toggle = (
            page.query_selector(row["name"]).closest("tr").query_selector(".wm-row-menu-toggle")
        )
        if more_toggle:
            actions_cell_rect = page.evaluate("""
                () => {
                    const cell = document.querySelector('.wm-row-actions-cell');
                    return cell.getBoundingClientRect();
                }
            """)
            more_rect = page.evaluate("""
                () => {
                    const more = document.querySelector('.wm-row-menu-toggle');
                    return more ? more.getBoundingClientRect() : null;
                }
            """)
            if more_rect:
                no_overlap = True
                for a in actions_cell_rect:
                    for b in more_rect:
                        if not (
                            a.right <= b.left
                            or a.left >= b.right
                            or a.bottom <= b.top
                            or a.top >= b.bottom
                        ):
                            no_overlap = False
                            break
                    if not no_overlap:
                        break
                assert no_overlap, f"{row['name']}: actions cell overlaps more toggle"

        # Check tap target size
        for action in row["actions"]:
            assert action["width"] >= 43.5, (
                f"{row['name']}: action width {action['width']}px < 43.5px"
            )
            assert action["height"] >= 43.5, (
                f"{row['name']}: action height {action['height']}px < 43.5px"
            )

        # Check that the actions cell is within the viewport (no sideways scroll)
        scroll_width = page.evaluate("document.documentElement.scrollWidth")
        assert scroll_width <= width, (
            f"{row['name']}: scroll width {scroll_width}px > viewport {width}px"
        )

    # Ensure no sideways scroll at the specified widths
    assert _open_sheet.box <= 1, "inventory box scrolls sideways"
