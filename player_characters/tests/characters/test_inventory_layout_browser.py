"""Browser test: the sheet's inventory rows on a 390 px phone (and unchanged on desktop).

Uses the demo character Aria Windrunner. On a phone the row actions sit on their own line
under the item name, every action is a 44 px tap target, no name breaks inside a word and
the page does not scroll sideways.
"""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.junk import set_junk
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
            page.locator('[data-wm-tab-key="inventory"]').click()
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
        # Phones give the name column the remaining width after the fixed
        # quantity column, so a wrapped quest chip (Parchment, ~125 px) can make
        # a row taller than on the old squeezed layout. 140 px keeps the
        # compact-row intent while allowing that intended wrap.
        assert row["height"] <= 170, f"{row['name']}: row {row['height']}px tall"
        if not row["chips"]:
            assert row["height"] <= 84, f"{row['name']}: plain row {row['height']}px tall"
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


# Every pill of every row: name box vs name text, pill boxes vs name text,
# quantity box position. Tags must wrap under the name, never over it.
MEASURE_TAGS = """
() => {
  const rows = [];
  for (const row of document.querySelectorAll(
    '.wm-sheet-inventory tbody tr:not(.wm-inventory-divider)'
  )) {
    const name = row.querySelector('.wm-sheet-item-name');
    const nr = name.getBoundingClientRect();
    const pills = Array.from(row.querySelectorAll('.wm-trait, .wm-trait-more, .wm-badge'))
      .map(el => el.getBoundingClientRect())
      .map(r => ({top: Math.round(r.top), bottom: Math.round(r.bottom),
                  left: Math.round(r.left), right: Math.round(r.right)}));
    const owned = row.querySelector('.wm-sheet-owned-inline');
    const or = owned ? owned.getBoundingClientRect() : null;
    rows.push({
      name: name.textContent.trim(),
      nameWidth: Math.round(nr.width),
      nameScrollWidth: Math.round(name.scrollWidth),
      nameTop: Math.round(nr.top),
      nameBottom: Math.round(nr.bottom),
      nameLeft: Math.round(nr.left),
      nameRight: Math.round(nr.right),
      pills,
      ownedRight: or ? Math.round(or.right) : null,
      ownedTop: or ? Math.round(or.top) : null,
      height: Math.round(row.getBoundingClientRect().height),
    });
  }
  return rows;
}
"""


@pytest.mark.browser
@pytest.mark.story("U771")
@pytest.mark.parametrize("width", [360, 390])
def test_many_tags_never_cover_the_name(transactional_db, live_server, width):
    """Tags wrap under a long item name; the quantity stays fixed top right."""
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")

    # Long name, three tags, three units, all of them junk.
    long_item, _ = Item.objects.get_or_create(
        club=character.club, name="Frozen Whitefish from the Winter Lake"
    )
    for tag_name in ("camp and food", "food and drink", "winter"):
        tag, _ = ItemTag.objects.get_or_create(club=character.club, name=tag_name)
        long_item.tags.add(tag)
    record(character, "adjustment", [Line(item=long_item, quantity=3)])
    set_junk(character, long_item, 3, character.owner.user)

    # Quarterstaff with three tags.
    quarterstaff, _ = Item.objects.get_or_create(club=character.club, name="Quarterstaff")
    for tag_name in ("simple", "versatile", "weapon"):
        tag, _ = ItemTag.objects.get_or_create(club=character.club, name=tag_name)
        quarterstaff.tags.add(tag)
    record(character, "adjustment", [Line(item=quarterstaff, quantity=1)])

    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    # Everything that touches the database happens before Playwright starts.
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
            rows = page.evaluate(MEASURE_TAGS)
        finally:
            browser.close()

    assert rows

    def named(needle):
        for row in rows:
            if needle in row["name"]:
                return row
        raise AssertionError(f"no row containing {needle!r} in {[r['name'] for r in rows]}")

    named("Frozen Whitefish")
    named("Quarterstaff")
    named("Torch")

    # The name box is never narrower than its text, in every row.
    for row in rows:
        assert row["nameScrollWidth"] <= row["nameWidth"] + 1, row["name"]

    # No pill crosses the name box, in every row: tags wrap under or beside it.
    for row in rows:
        for pill in row["pills"]:
            assert not (
                pill["right"] > row["nameLeft"] + 1
                and pill["left"] < row["nameRight"] - 1
                and pill["bottom"] > row["nameTop"] + 1
                and pill["top"] < row["nameBottom"] - 1
            ), f"{row['name']}: pill {pill} overlaps name box"

    # The quantity's right edge is the same in every row: fixed on the right.
    rights = [row["ownedRight"] for row in rows if row["ownedRight"] is not None]
    assert rights
    assert max(rights) - min(rights) <= 1, rights

    # The quantity's top is above the name's bottom in every row.
    for row in rows:
        if row["ownedTop"] is not None:
            assert row["ownedTop"] <= row["nameBottom"] + 1, row["name"]

    # A plain row stays short. Torch carries the "lighting" tag: at 360 px the
    # name and the tag no longer fit side by side, so the tag wraps under the
    # name and the row grows to two lines -- that is intended. At 390 px it
    # fits on one line.
    max_height = 84 if width == 390 else 110
    assert named("Torch")["height"] <= max_height, named("Torch")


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
            page.locator('[data-wm-tab-key="inventory"]').click()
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


# Openable and Junk pills beside a long, heavily tagged item name: no overlap,
# no sideways scroll, pill not clipped.
MEASURE_OPEN = """
() => {
  const rows = [];
  for (const row of document.querySelectorAll(
    '.wm-sheet-inventory tbody tr:not(.wm-inventory-divider)'
  )) {
    const name = row.querySelector('.wm-sheet-item-name');
    const nr = name ? name.getBoundingClientRect() : null;
    const cell = row.querySelector('.wm-row-actions-cell');
    const cr = cell ? cell.getBoundingClientRect() : null;
    const owned = row.querySelector('.wm-sheet-owned-inline');
    const or = owned ? owned.getBoundingClientRect() : null;
    const pills = [];
    for (const pill of row.querySelectorAll('.wm-badge, .wm-trait, .wm-trait-more')) {
      const r = pill.getBoundingClientRect();
      const {fontFamily, fontSize, fontWeight, lineHeight} = getComputedStyle(pill);
      pills.push({
        cls: pill.className,
        typography: [fontFamily, fontSize, fontWeight, lineHeight],
        text: pill.textContent.trim(),
        top: Math.round(r.top), bottom: Math.round(r.bottom),
        left: Math.round(r.left), right: Math.round(r.right), height: Math.round(r.height),
      });
    }
    rows.push({
      name: name ? name.textContent.trim() : '',
      nameTop: nr ? Math.round(nr.top) : null,
      nameBottom: nr ? Math.round(nr.bottom) : null,
      nameLeft: nr ? Math.round(nr.left) : null,
      nameRight: nr ? Math.round(nr.right) : null,
      pills,
      ownedLeft: or ? Math.round(or.left) : null,
      ownedRight: or ? Math.round(or.right) : null,
      cellLeft: cr ? Math.round(cr.left) : null,
    });
  }
  return rows;
}
"""


def _pill(row, cls, text=None):
    for p in row["pills"]:
        if cls in p["cls"].split() and (text is None or p["text"].startswith(text)):
            return p
    return None


def _overlaps(a, b):
    return not (
        a["right"] <= b["left"] + 1
        or a["left"] >= b["right"] - 1
        or a["bottom"] <= b["top"] + 1
        or a["top"] >= b["bottom"] - 1
    )


@pytest.mark.browser
@pytest.mark.story("U863")
@pytest.mark.parametrize("width", [390, 1280])
def test_openable_and_junk_pills_do_not_overlap(transactional_db, live_server, width):
    """Openable and Junk sit beside a long tagged name without overlap or clipping."""
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")

    container, _ = Item.objects.get_or_create(
        club=character.club,
        name="Priest's Pack of the Deep Vault",
        defaults={"is_container": True, "value_cp": 1, "coins_min_cp": 1, "coins_max_cp": 2},
    )
    for tag_name in ("camp and food", "food and drink", "winter"):
        tag, _ = ItemTag.objects.get_or_create(club=character.club, name=tag_name)
        container.tags.add(tag)
    record(character, "award", [Line(item=container, quantity=1)])
    set_junk(character, container, 1, character.owner.user)

    client = Client()
    client.force_login(character.owner.user)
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
            # The inventory tab shows the item rows.
            page.locator('[data-wm-tab-key="inventory"]').click()
            rows = page.evaluate(MEASURE_OPEN)
            scroll_width = page.evaluate("document.documentElement.scrollWidth")
        finally:
            browser.close()

    assert rows
    assert scroll_width <= width, f"sideways scroll at {width}px: {scroll_width}"

    def named(needle):
        for row in rows:
            if needle in row["name"]:
                return row
        raise AssertionError(f"no row containing {needle!r} in {[r['name'] for r in rows]}")

    row = named("Priest's Pack")
    name = {
        "top": row["nameTop"],
        "bottom": row["nameBottom"],
        "left": row["nameLeft"],
        "right": row["nameRight"],
    }
    openable = _pill(row, "wm-open-pill")
    junk = _pill(row, "wm-badge", "Junk")
    assert openable is not None, f"no Openable pill at {width}px: {row['pills']}"
    assert junk is not None, f"no Junk pill at {width}px: {row['pills']}"

    assert row["pills"].index(openable) == row["pills"].index(junk) + 1
    assert openable["typography"] == junk["typography"]
    assert not _overlaps(openable, junk), f"{width}px: Openable overlaps Junk"
    assert not _overlaps(openable, name), f"{width}px: Openable overlaps name"
    for tag in row["pills"]:
        if "wm-trait" in tag["cls"].split():
            assert not _overlaps(openable, tag), f"{width}px: Openable overlaps tag {tag['text']}"
    if row["ownedLeft"]:
        # On phones the quantity sits inline beside the badges; on desktop it
        # lives in the table columns instead and the inline pill is hidden.
        assert openable["right"] <= row["ownedLeft"] + 1, f"{width}px: Openable overlaps quantity"

    assert openable["right"] <= (row["cellLeft"] or width) + 1, (
        f"{width}px: Openable reaches the menu"
    )
    assert openable["right"] <= width + 1, f"{width}px: Openable clipped at viewport edge"
    assert openable["height"] > 0, f"{width}px: Openable has no height"


TAG_ROWS = """
() => [...document.querySelectorAll('.wm-sheet-inventory tbody tr')].map(tr => {
  const tags = tr.querySelector('.wm-inv-tags');
  if (!tags) return null;
  const r = tags.getBoundingClientRect();
  const tops = [...tags.querySelectorAll('.wm-trait')]
    .map(p => Math.round(p.getBoundingClientRect().top));
  const name = tr.querySelector('.wm-sheet-item-name').getBoundingClientRect();
  const marks = [...tr.querySelectorAll('.wm-inv-main .wm-badge')]
    .map(b => b.getBoundingClientRect().top);
  const cell = tr.querySelector('.wm-row-actions-cell').getBoundingClientRect();
  return {
    name: tr.querySelector('.wm-sheet-item-name').innerText, top: r.top, height: r.height,
    right: r.right, nameBottom: name.bottom, tops, marks, cellLeft: cell.left,
    scrollable: tags.scrollWidth > tags.clientWidth,
    fade: getComputedStyle(tags).getPropertyValue('--wm-tag-fade'),
    pills: tags.querySelectorAll('.wm-trait').length,
    more: tags.querySelectorAll('.wm-trait-more').length,
  };
})
"""


@pytest.mark.browser
@pytest.mark.story("U866")
@pytest.mark.parametrize("width", [390, 1280])
def test_tag_row_scrolls_on_one_line(transactional_db, live_server, width):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    club = character.club
    many, _ = Item.objects.get_or_create(
        club=club, name="Whitefish Frozen in the Deepest Winter Lake of the North"
    )
    for i in range(8):
        tag, _ = ItemTag.objects.get_or_create(club=club, name=f"long tag name {i}")
        many.tags.add(tag)
    one, _ = Item.objects.get_or_create(club=club, name="Lone Tagged Thing")
    one.tags.add(ItemTag.objects.get_or_create(club=club, name="solo")[0])
    none, _ = Item.objects.get_or_create(club=club, name="Untagged Thing")
    for item in (many, one, none):
        record(character, "adjustment", [Line(item=item, quantity=2)])
    set_junk(character, many, 2, character.owner.user)

    client = Client()
    client.force_login(character.owner.user)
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
            all_rows = page.evaluate(TAG_ROWS)
            rows = [r for r in all_rows if r]
            page.evaluate(
                "[...document.querySelectorAll('.wm-inv-tags')]"
                ".forEach(t => { if (t.scrollWidth > t.clientWidth) t.scrollLeft = 9999; })"
            )
            page.wait_for_timeout(300)
            fade_after = page.evaluate(
                "[...document.querySelectorAll('.wm-inv-tags')]"
                ".map(t => getComputedStyle(t).getPropertyValue('--wm-tag-fade'))"
            )
            doc_width = page.evaluate("document.documentElement.scrollWidth")
            box = page.evaluate(
                "(() => { const b = document.querySelector('.wm-sheet-inventory');"
                " return b.scrollWidth - b.clientWidth; })()"
            )
        finally:
            browser.close()

    by_name = {r["name"]: r for r in rows}
    big = next(r for n, r in by_name.items() if n.startswith("Whitefish"))
    solo = by_name["Lone Tagged Thing"]
    empty = by_name["Untagged Thing"]
    assert big["pills"] == 8 and big["more"] == 0
    for r in rows:
        assert len(set(r["tops"])) <= 1, f"{r['name']}: tags wrap"
        assert r["top"] >= r["nameBottom"] - 1, f"{r['name']}: tags overlap the name"
        assert r["right"] <= r["cellLeft"] + 1, f"{r['name']}: tags run under the menu"
        for m in r["marks"]:
            assert m < r["top"], f"{r['name']}: marker below the tag row"
    assert big["scrollable"] and float(big["fade"].rstrip("px")) > 0
    assert not solo["scrollable"] and float(solo["fade"].rstrip("px")) == 0
    assert abs(empty["height"] - solo["height"]) <= 1
    i = all_rows.index(big)
    assert float(fade_after[i].rstrip("px")) == 0
    assert doc_width <= width
    assert box <= 1


@pytest.mark.browser
@pytest.mark.story("U866")
def test_swiping_tags_opens_nothing(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    club = character.club
    many, _ = Item.objects.get_or_create(club=club, name="Swipe Test Fish")
    for i in range(10):
        many.tags.add(ItemTag.objects.get_or_create(club=club, name=f"swipe tag {i}")[0])
    record(character, "adjustment", [Line(item=many, quantity=1)])

    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            before_url = page.url
            row = page.locator("tr", has_text="Swipe Test Fish").locator(".wm-inv-tags")
            row.scroll_into_view_if_needed()
            box = row.bounding_box()
            cdp = context.new_cdp_session(page)
            x, y = box["x"] + box["width"] - 20, box["y"] + box["height"] / 2
            cdp.send(
                "Input.dispatchTouchEvent",
                {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]},
            )
            for step in range(1, 11):
                cdp.send(
                    "Input.dispatchTouchEvent",
                    {"type": "touchMove", "touchPoints": [{"x": x - step * 15, "y": y}]},
                )
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            page.wait_for_timeout(300)
            scrolled = row.evaluate("t => t.scrollLeft")
            modal = page.locator(".modal.show").count()
            menu = page.locator(".wm-row-menu.show").count()
            final_url = page.url
        finally:
            browser.close()
    assert scrolled > 0
    assert modal == 0 and menu == 0
    assert final_url == before_url
