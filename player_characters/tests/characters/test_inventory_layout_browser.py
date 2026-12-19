"""Browser test: the sheet's inventory rows on a 390 px phone (and unchanged on desktop).

Uses the demo character Aria Windrunner. On a phone the row actions sit on their own line
under the item name, every action is a 44 px tap target, no name breaks inside a word and
the page does not scroll sideways.
"""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from player_characters.models import Character
from player_items.models import PlayerItem

# For every inventory row: name box, actions box, action sizes and whether a word is split.
MEASURE = """
() => Array.from(document.querySelectorAll(
  '.wm-sheet-inventory tbody tr:not(.wm-inventory-divider)'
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
    owned: (() => { const o = row.querySelector('.wm-sheet-owned-inline');
      const c = row.querySelector('.wm-row-actions-cell').getBoundingClientRect();
      if (!o) return null; const r = o.getBoundingClientRect();
      return {left: r.left, right: r.right, cellLeft: c.left, width: r.width}; })(),
    overChips: Array.from(row.querySelectorAll('.wm-inv-main > *')).filter(e =>
      e.getBoundingClientRect().right > row.querySelector('.wm-row-actions-cell')
        .getBoundingClientRect().left + 0.5).length,
    chips: row.querySelectorAll('.wm-badge, .wm-trait, .wm-note-pill').length,
    actionsTop: cell.getBoundingClientRect().top,
    split, actions,
  };
})
"""


DIVIDER = """
() => {
  const d = document.querySelector('.wm-inventory-divider');
  const t = document.querySelector('.wm-sheet-inventory table');
  if (!d) return null;
  const b = d.getBoundingClientRect();
  return {width: b.width, table: t.getBoundingClientRect().width,
          border: getComputedStyle(d.querySelector('td')).borderTopWidth};
}
"""


def _open_sheet(live_server, width, shot=None):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    PlayerItem.objects.get_or_create(
        club=character.club,
        character=character,
        name="Grandmother's embroidered handkerchief",
        defaults={"quantity": 1},
    )
    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    # Everything that touches the database happens before Playwright starts its event loop.
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            if shot:
                page.locator(".wm-sheet-inventory").screenshot(path=shot)
            rows = page.evaluate(MEASURE)
            divider = page.evaluate(DIVIDER)
            scroll_width = page.evaluate("document.documentElement.scrollWidth")
            _open_sheet.box = page.evaluate(
                "(() => { const b = document.querySelector('.wm-sheet-inventory');"
                " return b.scrollWidth - b.clientWidth; })()"
            )
        finally:
            browser.close()
    _open_sheet.divider = divider
    return rows, scroll_width


@pytest.mark.browser
def test_phone_rows_are_compact_with_actions_on_the_row(transactional_db, live_server):
    rows, scroll_width = _open_sheet(live_server, 390)
    assert rows
    assert scroll_width <= 390
    assert _open_sheet.box <= 1, "inventory box scrolls sideways"
    for row in rows:
        assert row["owned"] and row["owned"]["width"] > 0, f"{row['name']}: no quantity"
        assert row["owned"]["right"] <= row["owned"]["cellLeft"] + 0.5, f"{row['name']}: qty hidden"
        assert row["overChips"] == 0, f"{row['name']}: chip under the menu cell"
        assert row["split"] == [], f"{row['name']}: word broken inside {row['split']}"
        assert row["actionsTop"] < row["nameBottom"], f"{row['name']}: actions below name"
        assert row["height"] <= 100, f"{row['name']}: row {row['height']}px tall"
        if not row["chips"]:
            assert row["height"] <= 60, f"{row['name']}: plain row {row['height']}px tall"
        assert row["actions"], f"{row['name']}: no actions"
        for box in row["actions"]:
            assert box["width"] >= 43.5 and box["height"] >= 43.5, f"{row['name']}: {box}"
            assert box["left"] >= 0 and box["right"] <= 390, f"{row['name']}: off screen {box}"


@pytest.mark.browser
def test_desktop_rows_keep_actions_beside_the_name(transactional_db, live_server):
    rows, scroll_width = _open_sheet(live_server, 1280)
    assert rows
    assert scroll_width <= 1280
    for row in rows:
        assert row["actionsTop"] < row["nameBottom"], f"{row['name']}: actions moved below"


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_divider_shows_across_the_table(transactional_db, live_server, width):
    _open_sheet(live_server, width)
    divider = _open_sheet.divider
    assert divider is not None
    assert divider["width"] >= divider["table"] - 1
    assert divider["border"] == "2px"


@pytest.mark.browser
@pytest.mark.story("U771")
def test_menu_works_by_keyboard(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            toggle = page.locator(".wm-sheet-inventory .wm-row-menu-toggle").first
            toggle.focus()
            page.keyboard.press("Enter")
            menu = page.locator(".wm-sheet-inventory .wm-row-menu.show").first
            menu.wait_for(state="visible")
            page.keyboard.press("ArrowDown")
            assert page.evaluate("document.activeElement.classList.contains('dropdown-item')")
            page.keyboard.press("Escape")
            menu.wait_for(state="hidden")
            assert page.evaluate("document.activeElement.classList.contains('wm-row-menu-toggle')")
        finally:
            browser.close()
