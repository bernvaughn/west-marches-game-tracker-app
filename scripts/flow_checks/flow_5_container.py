"""Flow 5: container pack flow check.

As a player (alice): find a container pack in Aria's inventory, open it, and
check the items received and the inventory after the modal closes and after a
reload. Include the reveal UI and every control on it.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because opening changes state. Firefox is used if it launches,
else Chromium; the browser name is printed.

Seed extras (run with ``manage.py shell -c``): award Aria 5x Explorer's Pack
via ``ledger.services.record`` so every close control (X, Esc, backdrop, Done)
can be exercised on its own open, leaving one pack for the stale-open check.
It also adds "Flow 5 Weapon Cache", a container whose one slot holds the
enchanted "Longsword +1" (#1015), and awards Aria one.

Sections after the basic walk: favourite star on the pack row, fanfare row
geometry below the container icon (#1113), the stale second open at both
widths, no leave-behind after the last pack (the open path leaves nothing,
#1012) and the enchanted cache reveal.

Run: ``python scripts/flow_checks/flow_5_container.py`` (exit 0 clean, 1 on problems).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

import scripts.flow_check_lib as lib  # noqa: E402
from scripts.flow_check_lib import first_int, parse_coins, wait_until  # noqa: E402

FLOW = "flow_5_container"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")
CLUB_HOME = "/c/demo/"
INVENTORY_TAB = '[data-wm-tab-key="inventory"]'

INVENTORY_JS = """() => {
  const rows = [...document.querySelectorAll('tr[data-inv-group]')]
    .filter(tr => tr.querySelector('.wm-sheet-item-name'))
    .map(tr => {
      const name = tr.querySelector('.wm-sheet-item-name').cloneNode(true);
      name.querySelectorAll('.wm-item-symbol, .wm-item-info, .wm-sheet-note, .wm-fav-mark')
        .forEach(e => e.remove());
      const qty = tr.querySelector('td.wm-col-qty');
      return {name: name.textContent.trim(), qty: qty ? qty.textContent.trim() : null,
              group: tr.dataset.invGroup};
    });
  const coins = [...document.querySelectorAll('.wm-sheet-coins-total .coin')]
    .map(e => e.textContent.trim());
  return {rows, coins};
}"""


def parse_inv_qty(text: str | None) -> int | None:
    """Owned count from a Qty cell: "5 sheets", "×2 (1 available)", "3 of 10 sheets" -> 10."""
    text = re.sub(r"\(.*?\)", "", text or "")
    of = re.search(r"\bof\s*\D*?(\d[\d,]*)", text)
    return first_int(of.group(1)) if of else first_int(text)


# Explorer's Pack contents (pack_seeding.PACKS): 8 fixed slots, chance 100.
PACK_CONTENTS = [
    ("Backpack", 1),
    ("Bedroll", 1),
    ("Oil (flask)", 2),
    ("Ration", 10),
    ("Rope", 1),
    ("Tinderbox", 1),
    ("Torch", 10),
    ("Waterskin", 1),
]

# Extra rows added to the fresh demo database: 5 Explorer's Packs and the cache for Aria.
SEED_EXTRAS = """
from accounts.models import Club, User
from items.enchanting import get_or_create_generated_item
from items.models import ContainerSlot, ContainerSlotOption, Enchantment, Item
from ledger.services import Line, record
from player_characters.models import Character

club = Club.objects.get(slug="demo")
aria = Character.objects.get(club=club, name="Aria Windrunner")
gm = User.objects.get(email="gm@example.com")
pack = Item.objects.get(club=club, name="Explorer's Pack")
sword = Item.objects.get(club=club, name="Longsword")
plus_one = Enchantment.objects.get(club=club, name_pattern="{base} +1")
generated = get_or_create_generated_item(sword, plus_one)
cache = Item.objects.create(club=club, name="Flow 5 Weapon Cache", is_container=True)
slot = ContainerSlot.objects.create(container=cache, chance_pct=100, position=0)
ContainerSlotOption.objects.create(slot=slot, item=generated, qty_min=1, qty_max=1)
lines = [Line(pack, 5), Line(cache, 1)]
record(aria, "award", lines, note="Flow 5 seed: award packs and cache", actor=gm)
print("Awarded 5 Explorer's Packs and 1 Weapon Cache to Aria")
"""


CACHE_NAME = "Flow 5 Weapon Cache"
ENCHANTED_LABEL = "Longsword +1"


def below_and_on_screen(item_box: dict, icon_box: dict, viewport_width: int) -> bool:
    """True if a reveal item box sits below the icon box and inside the viewport width."""
    return (
        item_box["y"] >= icon_box["y"] + icon_box["height"] - 1
        and item_box["x"] >= -1
        and item_box["x"] + item_box["width"] <= viewport_width + 1
    )


def contents_text(qty, name):
    return f"{name} x{qty}" if qty > 1 else name


def expected_reveal_labels():
    return [contents_text(qty, name) for name, qty in PACK_CONTENTS]


def parse_reveal_row(text: str):
    """Read a card announcement, preserving bonuses in names like Longsword +1."""
    match = re.fullmatch(r"([1-9]\d*)\s+(.+)", text.strip())
    if not match:
        return None
    return int(match.group(1)), match.group(2)


def inventory_delta(before: dict, after: dict) -> dict:
    """Delta of item quantities between two sheet snapshots.

    Maps item name -> (change, before_qty, after_qty) for changed items only.
    """
    delta = {}
    for name in set(before) | set(after):
        b = before.get(name) or 0
        a = after.get(name) or 0
        if a != b:
            delta[name] = (a - b, b, a)
    return delta


def seed_snippet_compiles() -> bool:
    """True if the SEED_EXTRAS snippet compiles as Python."""
    try:
        compile(SEED_EXTRAS, "flow_5 seed extras", "exec")
        return True
    except SyntaxError:
        return False


class Walker:
    """One browser context at one width, logging every control through a Recorder."""

    def __init__(self, browser, base_url: str, width: int, height: int) -> None:
        self.base_url = base_url
        self.width = width
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(8000)
        self.rec = lib.Recorder()
        self.rec.attach(self.page)
        self.sheet_url = None
        self.open_url = None
        self.seen_max: dict[str, int] = {}

    # -- logging ---------------------------------------------------------

    def ck(self, control: str, expected, actual, ok) -> bool:
        self.rec.check(FLOW, self.page.url, f"{control} @{self.width}", expected, actual, bool(ok))
        return bool(ok)

    def section(self, name: str, fn) -> None:
        """Run one section. A crash is recorded as a failed check, not hidden."""
        try:
            fn()
        except Exception as exc:
            self.ck(f"section {name}", "completes", f"{type(exc).__name__}: {exc}"[:300], False)

    # -- navigation ------------------------------------------------------

    def goto(self, path: str, control: str) -> bool:
        resp = self.page.goto(f"{self.base_url}{path}", wait_until="networkidle")
        status = resp.status if resp else None
        return self.ck(control, "2xx/3xx", status, status is not None and 200 <= status < 400)

    def open_character_sheet(self) -> None:
        page = self.page
        link = page.locator('a.wm-shortcut[aria-label="Character"]')
        if link.count() and link.first.is_visible():
            link.first.click()
        else:
            page.locator("a.wm-hamburger").click()
            wait_until(lambda: page.locator("#site-menu.show").is_visible(), 10)
            page.locator('#site-menu a:text-is("My character")').first.click()
        page.wait_for_load_state("networkidle")
        self.sheet_url = page.evaluate("location.pathname")
        open_inventory_tab(page)

    def wait_for_modal(self, timeout: float = 15.0) -> bool:
        modal = self.page.locator("#app-modal.show")
        return bool(wait_until(lambda: modal.count() > 0, timeout, 0.2))

    def wait_for_modal_closed(self, timeout: float = 10.0) -> bool:
        modal = self.page.locator("#app-modal.show")
        return bool(wait_until(lambda: modal.count() == 0, timeout, 0.2))

    # -- reading ---------------------------------------------------------

    def read_sheet(self) -> dict:
        data = self.page.evaluate(INVENTORY_JS)
        items: dict[str, int | None] = {}
        for row in data["rows"]:
            if row["group"] == "junk" and row["name"] in items:
                continue  # Junk repeats items already counted in their main group.
            qty = parse_inv_qty(row["qty"])
            if row["name"] in items and items[row["name"]] is not None and qty is not None:
                items[row["name"]] += qty
            else:
                items[row["name"]] = qty
        for name, qty in items.items():
            if qty is not None:
                self.seen_max[name] = max(self.seen_max.get(name, 0), qty)
        return {"cp": parse_coins(data["coins"]), "coins_text": data["coins"], "items": items}

    def pack_qty(self) -> int | None:
        return self.read_sheet()["items"].get("Explorer's Pack")

    def wait_for_pack(self, expected: int, control: str) -> bool:
        """Poll until the Explorer's Pack quantity on the sheet equals expected."""

        def got() -> bool:
            try:
                return self.pack_qty() == expected
            except Exception:
                return False

        ok = bool(wait_until(got, 10, 0.2))
        actual = self.pack_qty()
        self.ck(control, f"pack {expected}", f"pack {actual}", ok)
        return ok

    def reveal_items(self):
        return self.page.locator("#app-modal [data-wm-reveal-item]")

    def reveal_labels(self) -> list[str]:
        return self.reveal_items().evaluate_all(
            """cards => cards.map(card =>
              [...card.querySelectorAll('.wm-reward-card__name, .wm-reward-card__qty')]
                .map(el => el.innerText.trim()).join(' '))"""
        )


def open_inventory_tab(page):
    page.locator(INVENTORY_TAB).click()
    page.locator(
        "#sheet-tab-inventory-panel:not([hidden]):not([aria-busy]) #sheet-inventory"
    ).wait_for()


def reload_inventory(page):
    response = page.reload(wait_until="networkidle")
    open_inventory_tab(page)
    return response


def open_row_menu(item):
    """Open the Actions menu of the inventory row that holds `item`, so the item can be clicked."""
    item.locator("xpath=ancestor::tr[1]").locator(".wm-row-menu-toggle").click()
    item.wait_for(state="visible")


def open_form(row):
    """The Open form on a row. The favourite star form is a second form on the same row."""
    return row.locator(".wm-row-menu form:has(button:text-is('Open'))")


def pack_row(page):
    return page.locator('tr[data-inv-group]:not([data-inv-group="junk"])').filter(
        has=page.locator(".wm-sheet-item-name").filter(has_text="Explorer's Pack")
    )


def check_inventory_groups(w: Walker) -> None:
    page = w.page
    groups = page.locator("#sheet-inventory tbody[data-inv-group-body]")
    headings = {}
    for body in groups.all():
        key = body.get_attribute("data-inv-group-body")
        if key != "junk":
            head = body.locator(".wm-inv-group-head th:visible")
            headings[key] = head.inner_text().split(" (")[0].strip() if head.count() else None
    # The demo has no worn items. The sheet omits empty groups.
    expected = {"favorites": "Favorites", "pack": "Pack"}
    if "worn" in headings:
        expected["worn"] = "Worn"
    w.ck("inventory group headings", expected, headings, headings == expected)
    row = pack_row(page)
    group = row.get_attribute("data-inv-group")
    w.ck("pack starts in Pack", "pack", group, group == "pack" and row.is_visible())

    toggle = page.locator("button[data-wm-inv-fold]")
    junk = page.locator("#inventory-junk-body")
    for action, expanded in (("open", "true"), ("close", "false")):
        toggle.click()
        state = toggle.get_attribute("aria-expanded")
        visible = junk.is_visible()
        w.ck(
            f"Junk {action}",
            expanded,
            (state, visible),
            state == expanded and visible == (expanded == "true"),
        )

    for chip in page.locator("#sheet-inventory [data-inv-filter]").all():
        key = chip.get_attribute("data-inv-filter")
        chip.click()
        visible = row.is_visible()
        w.ck(
            f"inventory filter {key}",
            "pack visible only for All and Pack",
            visible,
            chip.get_attribute("aria-pressed") == "true" and visible == (key in ("all", "pack")),
        )
    page.locator('#sheet-inventory [data-inv-filter="all"]').click()
    w.ck("All restores pack", "visible", row.is_visible(), row.is_visible())
    row.locator(".wm-item-info").click()
    opened = w.wait_for_modal()
    title = page.locator("#app-modal").inner_text()
    w.ck("pack details", "Explorer's Pack", title[:80], opened and "Explorer's Pack" in title)
    page.locator("#app-modal .btn-close").first.click()
    closed = w.wait_for_modal_closed()
    w.ck("close pack details", "closed", closed, closed)


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def check_sheet_baseline(w: Walker) -> dict:
    page = w.page
    ok = w.goto(CLUB_HOME, "club home")
    w.open_character_sheet()
    w.ck(
        "landed on Aria's sheet",
        SHEET_PATH_RE.pattern,
        w.sheet_url,
        bool(SHEET_PATH_RE.search(w.sheet_url))
        and "Aria Windrunner" in page.locator("h1").first.inner_text(),
    )
    sheet = w.read_sheet()
    items = sheet["items"]
    pack_available = items.get("Explorer's Pack")
    w.ck(
        "baseline: Aria's coins and Explorer's Pack on the sheet",
        "coins>0, Explorer's Pack=5",
        f"{sheet['coins_text']} pack={pack_available}",
        ok and sheet["cp"] is not None and sheet["cp"] > 0 and pack_available == 5,
    )
    # Open button on the pack row: aria-label.
    row = pack_row(page)
    open_btn = row.locator(".wm-row-menu button:text-is('Open')")
    w.open_url = open_form(row).get_attribute("action")
    w.ck(
        "Open button present on the pack row",
        "1 button with aria-label",
        f"count={open_btn.count()} "
        f"aria-label={open_btn.first.get_attribute('aria-label') if open_btn.count() else None!r}",
        open_btn.count() == 1
        and open_btn.first.get_attribute("aria-label") == "Open Explorer's Pack",
    )
    return sheet


def check_favourite_star(w: Walker) -> None:
    """Toggle the favourite star on the pack row; check it after a reload each way."""
    page = w.page

    def star():
        return pack_row(page).locator("button.wm-row-menu-favorite")

    w.ck("favourite star present on the pack row", "1", star().count(), star().count() == 1)
    if star().count() != 1:
        return
    start = star().get_attribute("aria-pressed")
    flipped = "false" if start == "true" else "true"
    for step, want in (("on", flipped), ("off", start)):
        open_row_menu(star())
        w.ck(
            f"pack Actions menu {step}",
            "Favorite visible",
            star().is_visible(),
            star().is_visible(),
        )
        star().click()
        page.wait_for_load_state("networkidle")
        wait_until(lambda want=want: star().get_attribute("aria-pressed") == want, 10, 0.2)
        w.ck(
            f"favourite star {step}: aria-pressed flips",
            want,
            star().get_attribute("aria-pressed"),
            star().get_attribute("aria-pressed") == want,
        )
        group = "favorites" if want == "true" else "pack"
        actual = pack_row(page).get_attribute("data-inv-group")
        w.ck(f"pack moves to {group}", group, actual, actual == group)
        reload_inventory(page)
        body = page.locator(f'tbody[data-inv-group-body="{group}"]')
        moved = body.locator(".wm-sheet-item-name").filter(has_text="Explorer's Pack").is_visible()
        w.ck(f"pack moves to {group} after reload", group, moved, moved and w.pack_qty() == 5)
        w.ck(
            f"favourite star {step}: state after reload",
            want,
            star().get_attribute("aria-pressed"),
            star().get_attribute("aria-pressed") == want,
        )


def wait_for_reveal_visible(w: Walker, timeout: float = 10.0) -> bool:
    def got() -> bool:
        try:
            items = w.reveal_items().all()
            return all(el.is_visible() for el in items) and len(items) == len(
                expected_reveal_labels()
            )
        except Exception:
            return False

    return bool(wait_until(got, timeout, 0.2))


def check_open_and_reveal(w: Walker) -> int | None:
    """Open Explorer's Pack, check the result modal + reveal controls, close via X.

    Returns the Explorer's Pack quantity after the close.
    """
    page = w.page
    row = pack_row(page)
    pill = row.locator(".wm-open-pill-form button")
    w.ck(
        "Openable pill enabled",
        "visible and enabled",
        pill.is_visible(),
        pill.is_visible() and pill.is_enabled(),
    )
    pill.click()
    opened = w.wait_for_modal()
    w.ck(
        "Openable pill opens the result modal",
        "modal shows",
        "open" if opened else "modal missing",
        opened,
    )
    if not opened:
        return w.pack_qty()
    if not wait_for_reveal_visible(w):
        w.ck("reveal rows visible", "all reveal rows visible", "not all visible", False)
    replay = page.locator("#app-modal [data-wm-fanfare-replay]")
    settled = page.locator('#app-modal [data-wm-fanfare-state="done"]')
    settled.wait_for()

    # Fanfare row (#1113): reveal items sit below the container icon, inside the viewport.
    icon = page.locator("#app-modal .wm-fanfare-container-icon")
    icon_box = icon.first.bounding_box() if icon.count() else None
    boxes = [el.bounding_box() for el in w.reveal_items().all()]
    w.ck(
        "fanfare row: every reveal item below the icon and on screen",
        "icon present, all items below it, inside the width",
        f"icon={icon_box} items={len(boxes)}",
        icon_box is not None
        and bool(boxes)
        and all(b and below_and_on_screen(b, icon_box, w.width) for b in boxes),
    )

    # Check each visible label and its accessible announcement.
    modal = page.locator("#app-modal .modal-content")
    body_text = modal.inner_text()
    w.ck(
        "result heading",
        "mentions You opened Explorer's Pack",
        "You opened Explorer's Pack" in body_text,
        "You opened Explorer's Pack" in body_text,
    )
    labels = w.reveal_labels()
    expected = expected_reveal_labels()
    w.ck(
        "reveal rows: exact items received",
        expected,
        labels,
        labels == expected,
    )
    announced = [
        parse_reveal_row(el.get_attribute("data-wm-announce") or "")
        for el in w.reveal_items().all()
    ]
    amounts = [(qty, name) for name, qty in PACK_CONTENTS]
    w.ck("reward card announcements", amounts, announced, announced == amounts)
    live = page.locator("#app-modal [data-wm-live]").inner_text().strip()
    w.ck(
        "live region announces pack contents",
        amounts,
        live,
        all(f"{qty} {name}" in live for name, qty in PACK_CONTENTS),
    )

    replay.click()
    running = replay.inner_text().strip()
    w.ck("Replay starts the reveal", "Skip", running, running == "Skip")
    replay.click()
    settled.wait_for()
    replayed = w.reveal_labels()
    w.ck("Skip restores the same cards", expected, replayed, replayed == labels == expected)

    sound = page.locator("#app-modal [data-wm-fanfare-sound]")
    before = sound.get_attribute("aria-checked")
    sound.click()
    after = sound.get_attribute("aria-checked")
    stored = page.evaluate("localStorage.getItem('rewardSound')")
    w.ck(
        "sound switch turns on",
        "false -> true (stored on)",
        (before, after, stored),
        (before, after, stored) == ("false", "true", "on"),
    )

    # Close via X: modal closes and the sheet inventory refreshes in place.
    page.locator("#app-modal .btn-close").first.click()
    closed = w.wait_for_modal_closed()
    w.ck("modal close: X", "modal closed", "closed" if closed else "still open", closed)
    if closed:
        page.wait_for_load_state("networkidle")
        w.wait_for_pack(4, "inventory after X close: pack 4")
        reload_inventory(page)
    return w.pack_qty()


def check_close_controls(w: Walker, pack: int) -> tuple[int, int]:
    """Open the pack once per remaining close control (Esc, backdrop, Done).

    ``pack`` is the quantity on the sheet before this section. Returns
    (quantity after the last close, number of packs opened here).

    Backdrop close is skipped when the modal renders fullscreen
    (``modal-fullscreen-sm-down`` at narrow viewports) because there is no
    clickable backdrop area; the control is logged as skipped instead.
    """
    opens = 0
    for close_control in ("Esc", "backdrop", "Done"):
        row = pack_row(w.page)
        open_btn = row.locator(".wm-row-menu button:text-is('Open')")
        if open_btn.count() == 0 or not open_btn.is_enabled():
            w.ck(f"open for {close_control}", "Open button available", "missing or disabled", False)
            continue
        if close_control == "backdrop" and w.width < 576:
            # Narrow viewports render the modal fullscreen
            # (modal-fullscreen-sm-down): there is no clickable backdrop
            # area, so backdrop close cannot be exercised here.
            w.ck(
                "open for backdrop",
                "backdrop not available (fullscreen modal)",
                "skipped",
                True,
            )
            continue
        open_row_menu(open_btn.first)
        w.ck(
            f"Actions menu for {close_control}",
            "Open visible",
            open_btn.is_visible(),
            open_btn.is_visible() and open_btn.is_enabled(),
        )
        open_btn.click()
        opened = w.wait_for_modal()
        w.ck(f"open for {close_control}", "modal opens", "open" if opened else "no modal", opened)
        if not opened:
            continue
        opens += 1
        pack -= 1
        w.page.locator('#app-modal [data-wm-fanfare-state="done"]').wait_for()
        if close_control == "Esc":
            sound = w.page.locator("#app-modal [data-wm-fanfare-sound]")
            on = sound.get_attribute("aria-checked")
            w.ck("sound stays on after reload", "true", on, on == "true")
            sound.click()
            off = sound.get_attribute("aria-checked")
            stored = w.page.evaluate("localStorage.getItem('rewardSound')")
            w.ck(
                "sound turns off",
                "false, stored off",
                (off, stored),
                (off, stored) == ("false", "off"),
            )
        labels = w.reveal_labels()
        w.ck(
            f"reveal rows after open ({close_control})",
            expected_reveal_labels(),
            labels,
            labels == expected_reveal_labels(),
        )
        if close_control == "Done":
            w.page.locator("#app-modal [data-wm-open-done]").click()
        elif close_control == "Esc":
            w.page.keyboard.press("Escape")
        else:
            w.page.mouse.click(10, 10)
        closed = w.wait_for_modal_closed()
        w.ck(f"modal close: {close_control}", "closed", closed, closed)
        if closed:
            w.page.wait_for_load_state("networkidle")
            w.wait_for_pack(pack, f"inventory after {close_control} close: pack {pack}")
    return pack, opens


def check_reload_and_ledger(w: Walker, base: dict, opens: int) -> None:
    """Reload the sheet and confirm counts stuck plus the ledger entry.

    ``opens`` packs were opened in total, so every content item gained
    ``opens`` x its quantity and the pack went from the baseline down by
    ``opens``.
    """
    page = w.page
    resp = reload_inventory(page)
    status = resp.status if resp else None
    w.ck("sheet reload", "2xx/3xx", status, status is not None and 200 <= status < 400)
    sheet = w.read_sheet()
    base_pack = base["items"].get("Explorer's Pack") or 0
    w.ck(
        "pack count after reload",
        f"{base_pack - opens}",
        sheet["items"].get("Explorer's Pack"),
        sheet["items"].get("Explorer's Pack") == base_pack - opens,
    )
    deltas = {}
    for name, qty in PACK_CONTENTS:
        before = base["items"].get(name) or 0
        deltas[name] = (sheet["items"].get(name), before + opens * qty)
    ok_contents = all(got == want for got, want in deltas.values())
    w.ck(
        "contents after reload match opens x the pack contents",
        f"+{opens}x each",
        {n: v[0] for n, v in deltas.items()},
        ok_contents,
    )
    # Ledger "Recent changes" lists "Opened Explorer's Pack".
    page.locator("#sheet-tab-journal").click()
    page.locator(".wm-sheet-ledger li").first.wait_for()
    entries = page.locator(".wm-sheet-ledger li").all_inner_texts()
    latest = entries[0] if entries else ""
    w.ck(
        "ledger: Opened Explorer's Pack in recent changes",
        "latest ledger entry opened the pack",
        latest[:160],
        bool(latest) and "Opened" in latest and "Explorer's Pack" in latest,
    )


def check_stale_second_open(w: Walker) -> None:
    """Open the last pack in a second tab, then submit the old form in the first tab."""
    page = w.page
    open_inventory_tab(page)
    pack = w.pack_qty()
    w.ck("stale test: pack on main tab before", ">=1", pack, bool(pack) and pack >= 1)
    if not pack:
        return
    tab2 = w.ctx.new_page()
    rec2 = lib.Recorder()
    rec2.attach(tab2)
    try:
        tab2.goto(w.base_url + w.sheet_url, wait_until="networkidle")
        open_inventory_tab(tab2)
        row = pack_row(tab2)
        open_btn = row.locator(".wm-row-menu button:text-is('Open')")
        w.ck("stale test: tab2 Open button present", "1", open_btn.count(), open_btn.count() == 1)
        # Tab 2 opens the remaining packs one at a time until the server has none.
        for n in range(pack):
            if open_btn.count() != 1:
                break
            open_row_menu(open_btn.first)
            open_btn.first.click()
            tab2_wait = wait_until(lambda: tab2.locator("#app-modal.show").count() > 0, 15, 0.2)
            w.ck(
                f"stale test: tab2 modal opens (pack {n + 1} of {pack})",
                "modal opens",
                "open" if tab2_wait else "no modal",
                bool(tab2_wait),
            )
            if not tab2_wait:
                break
            tab2.locator("#app-modal [data-wm-open-done]").wait_for()
            tab2.locator("#app-modal .btn-close").first.click()
            wait_until(lambda: tab2.locator("#app-modal.show").count() == 0, 10, 0.2)
            reload_inventory(tab2)
        # pack now 0 on the server; main tab still shows a stale Open button.
        row = pack_row(page)
        open_btn = row.locator(".wm-row-menu button:text-is('Open')")
        stale_present = open_btn.count() == 1 and open_btn.is_enabled()
        w.ck(
            "stale test: main tab still shows Open button",
            "stale button present",
            stale_present,
            stale_present,
        )
        if stale_present:
            mark = w.rec.mark()
            open_row_menu(open_btn.first)
            open_btn.first.click()
            opened = w.wait_for_modal()
            page.locator("#app-modal.show .alert-danger").first.wait_for()
            alert_count = page.locator("#app-modal.show .alert-danger").count()
            alert_text = ""
            if alert_count:
                alert_text = (
                    page.locator("#app-modal.show .alert-danger").first.inner_text().strip()
                )
            w.ck(
                "stale test: old form submits error alert",
                "alert 'has no ... available'",
                alert_text,
                opened and alert_count and "has no" in alert_text and "available" in alert_text,
            )
            page.locator("#app-modal .btn-close").first.click()
            w.wait_for_modal_closed()
            # reload the stale tab so it re-reads from the server (pack now 0)
            reload_inventory(page)
            new_problems = w.rec.since(mark)
            w.ck(
                "stale test: pack stays gone after reload",
                "no new HTTP error, pack now 0 after reload",
                f"problems={new_problems} pack={w.pack_qty()}",
                not new_problems and (w.pack_qty() or 0) == 0,
            )
    finally:
        for problem in rec2.problems():
            w.ck("second tab browser error", "no errors", problem, False)
        tab2.close()


def check_no_leave_behind(w: Walker) -> None:
    """The open path leaves nothing behind (#1012 applies to consume only)."""
    reload_inventory(w.page)
    sheet = w.read_sheet()
    names = list(sheet["items"])
    gone = "Explorer's Pack" not in names or not sheet["items"].get("Explorer's Pack")
    w.ck(
        "last pack opened: Explorer's Pack row gone",
        "gone",
        sheet["items"].get("Explorer's Pack"),
        gone,
    )
    empties = [n for n in names if n.startswith("Empty")]
    w.ck("open path leaves no 'Empty ...' item", "none", empties, not empties)


def check_enchanted_cache(w: Walker) -> None:
    """Open the weapon cache: one enchanted slot (#1015), reload shows the sword."""
    page = w.page
    row = (
        page.locator("tr")
        .filter(has=page.locator(".wm-sheet-item-name").filter(has_text=CACHE_NAME))
        .first
    )
    open_btn = row.locator(".wm-row-menu button:text-is('Open')")
    w.ck("cache Open button present", "1", open_btn.count(), open_btn.count() == 1)
    if open_btn.count() != 1:
        return
    open_row_menu(open_btn.first)
    open_btn.first.click()
    opened = w.wait_for_modal()
    w.ck("cache Open opens the result modal", "modal shows", opened, opened)
    if not opened:
        return
    wait_until(lambda: w.reveal_items().count() >= 1, 10, 0.2)
    page.locator('#app-modal [data-wm-fanfare-state="done"]').wait_for()
    labels = w.reveal_labels()
    w.ck(
        "cache reveal: enchanted item received",
        [ENCHANTED_LABEL],
        labels,
        labels == [ENCHANTED_LABEL],
    )
    page.locator("#app-modal [data-wm-open-done]").first.click()
    page.wait_for_load_state("networkidle")
    reload_inventory(page)
    items = w.read_sheet()["items"]
    w.ck(
        "after reload: Longsword +1 is 1",
        1,
        items.get("Longsword +1"),
        items.get("Longsword +1") == 1,
    )
    w.ck(
        "after reload: cache row gone",
        "gone",
        items.get(CACHE_NAME),
        not items.get(CACHE_NAME),
    )


def check_non_owner(browser, base_url, width, height, sheet_url, open_url) -> list[str]:
    """Log in as bob, view Aria's sheet (no Open button) and POST the open URL (403).

    Returns a list of problem strings.
    """
    ctx = browser.new_context(viewport={"width": width, "height": height})
    page = ctx.new_page()
    rec = lib.Recorder()
    rec.attach(page)
    try:
        lib.login(page, base_url, "player2")
        page.goto(base_url + sheet_url, wait_until="networkidle")
        page.locator(".wm-sheet-header h1").filter(has_text="Aria").wait_for()
        # A non-owner gets the public sheet without the private Inventory tab.
        open_buttons = page.locator(
            ".wm-row-menu button:text-is('Open'), .wm-open-pill-form button"
        )
        rec.check(
            FLOW,
            page.url,
            f"bob sees no Open button on Aria's sheet @{width}",
            "0 Open buttons",
            open_buttons.count(),
            open_buttons.count() == 0,
        )
        # Use Bob's page token. The CSRF cookie is HttpOnly, and a missing
        # token would also produce 403 before the ownership check runs.
        headers = page.locator("body").get_attribute("hx-headers")
        token = json.loads(headers)["X-CSRFToken"]
        response = ctx.request.post(
            base_url + open_url, headers={"X-CSRFToken": token}, max_redirects=0
        )
        status = response.status
        rec.check(
            FLOW,
            page.url,
            f"bob direct POST open container @{width}",
            "403",
            status,
            status == 403,
        )
    finally:
        ctx.close()
    return rec.problems()


# ---------------------------------------------------------------------------
# per-width run
# ---------------------------------------------------------------------------


def run_flow(w: Walker) -> int | None:
    """Run the alice flow. Returns the pack quantity on the sheet at the end."""
    lib.login(w.page, w.base_url, "player")

    state: dict = {}
    w.section("sheet baseline", lambda: state.setdefault("base", check_sheet_baseline(w)))
    base = state.get("base")
    if base is None or base["cp"] is None:
        return base["items"].get("Explorer's Pack") if base else None
    w.section("inventory groups", lambda: check_inventory_groups(w))
    w.section("favourite star", lambda: check_favourite_star(w))
    w.section("open and reveal", lambda: state.setdefault("after_open", check_open_and_reveal(w)))
    if state.get("after_open") is None:
        return w.pack_qty()
    w.section(
        "close controls Esc/backdrop/Done",
        lambda: state.setdefault("after_close", check_close_controls(w, state["after_open"])),
    )
    if "after_close" not in state:
        return w.pack_qty()
    pack, close_opens = state["after_close"]
    opens_total = 1 + close_opens  # the initial open + close-control opens
    w.section("reload and ledger", lambda: check_reload_and_ledger(w, base, opens_total))
    if pack >= 1:
        w.section("stale second open", lambda: check_stale_second_open(w))
    w.section("no leave-behind", lambda: check_no_leave_behind(w))
    w.section("enchanted cache", lambda: check_enchanted_cache(w))
    return w.pack_qty()


def run_width(browser, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow5-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", SEED_EXTRAS],
            cwd=ROOT,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        with lib.run_server(env) as server:
            w = Walker(browser, server.base_url, width, height)
            try:
                run_flow(w)
            except Exception as exc:
                w.ck("flow", "completes", f"{type(exc).__name__}: {exc}"[:300], False)
            problems = [f"@{width}: {p}" for p in w.rec.problems()]
            # Non-owner check in a separate context (fresh login as bob).
            try:
                nb_problems = check_non_owner(
                    browser, server.base_url, width, height, w.sheet_url, w.open_url
                )
                problems.extend([f"@{width}: {p}" for p in nb_problems])
            except Exception as exc:
                problems.append(f"@{width}: non-owner check {type(exc).__name__}: {exc}")
            finally:
                w.ctx.close()
            return w.rec.controls_tried, problems


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 5 container check: browser={browser_name}")
        try:
            for width, height in ((1280, 800), (390, 844)):
                print(f"--- width {width} ---")
                tried, found = run_width(browser, width, height)
                per_width[width] = tried
                problems.extend(found)
        finally:
            browser.close()

    total = sum(per_width.values())
    counts = ", ".join(f"{w}px={n}" for w, n in per_width.items())
    if problems:
        print(
            f"Flow 5 container check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(
        f"Flow 5 container check: clean, browser={browser_name}, controls tried={total} ({counts})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
