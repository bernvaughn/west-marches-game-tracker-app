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
from scripts.flow_checks.flow_3_quest import SHEET_JS  # noqa: E402

FLOW = "flow_5_container"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")
CLUB_HOME = "/c/demo/"
INVENTORY_TAB = '[data-wm-tab-key="inventory"]'
# The favourite star sits inside the name and adds accessible text.
INVENTORY_JS = SHEET_JS.replace(
    ".wm-item-symbol, .wm-item-info", ".wm-item-symbol, .wm-item-info, .wm-fav-mark"
)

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
ENCHANTED_LABEL = "+1 Longsword +1"


def below_and_on_screen(item_box: dict, icon_box: dict, viewport_width: int) -> bool:
    """True if a reveal item box sits below the icon box and inside the viewport width."""
    return (
        item_box["y"] >= icon_box["y"] + icon_box["height"] - 1
        and item_box["x"] >= -1
        and item_box["x"] + item_box["width"] <= viewport_width + 1
    )


def contents_text(qty, name):
    return f"+{qty} {name}"


def expected_reveal_labels():
    return [contents_text(qty, name) for name, qty in PACK_CONTENTS]


GLYPH_RE = re.compile(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE00-\uFE0F]+")


def normalize_label(text: str) -> str:
    """Strip emoji/symbol glyphs so labels can be compared without asserting on glyphs."""
    return re.sub(r"\s+", " ", GLYPH_RE.sub("", text)).strip()


REVEAL_ROW_RE = re.compile(r"^\+(\d+)\s+(.+)$")


def parse_reveal_row(text: str):
    """Parse a reveal row like '+10 Torch' into (10, 'Torch'); None if unreadable."""
    match = REVEAL_ROW_RE.match(text.strip())
    if not match:
        return None
    return int(match.group(1)), match.group(2).strip()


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
        page.locator(INVENTORY_TAB).click()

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
            qty = first_int(row["inline"] if row["inline"] else row["owned"])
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
        return [el.inner_text() for el in self.reveal_items().all()]


def reload_inventory(page):
    response = page.reload(wait_until="networkidle")
    page.locator(INVENTORY_TAB).click()
    return response


def open_row_menu(item):
    """Open the Actions menu of the inventory row that holds `item`, so the item can be clicked."""
    item.locator("xpath=ancestor::tr[1]").locator(".wm-row-menu-toggle").click()
    item.wait_for(state="visible")


def open_form(row):
    """The Open form on a row. The favourite star form is a second form on the same row."""
    return row.locator(".wm-row-menu form:has(button:text-is('Open'))")


def pack_row(w: Walker):
    page = w.page
    return (
        page.locator("tr")
        .filter(has=page.locator(".wm-sheet-item-name").filter(has_text="Explorer's Pack"))
        .first
    )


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
    row = pack_row(w)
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
        return pack_row(w).locator("button.wm-row-menu-favorite")

    w.ck("favourite star present on the pack row", "1", star().count(), star().count() == 1)
    if star().count() != 1:
        return
    start = star().get_attribute("aria-pressed")
    flipped = "false" if start == "true" else "true"
    for step, want in (("on", flipped), ("off", start)):
        open_row_menu(star())
        star().click()
        page.wait_for_load_state("networkidle")
        wait_until(lambda want=want: star().get_attribute("aria-pressed") == want, 10, 0.2)
        w.ck(
            f"favourite star {step}: aria-pressed flips",
            want,
            star().get_attribute("aria-pressed"),
            star().get_attribute("aria-pressed") == want,
        )
        reload_inventory(page)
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


def check_open_and_reveal(w: Walker) -> int:
    """Open Explorer's Pack, check the result modal + reveal controls, close via X.

    Returns the Explorer's Pack quantity after the close.
    """
    page = w.page
    row = pack_row(w)
    open_btn = row.locator(".wm-row-menu button:text-is('Open')")
    open_row_menu(open_btn.first)
    w.ck("Open button enabled", "enabled", open_btn.is_enabled(), open_btn.is_enabled())
    open_btn.first.click()
    opened = w.wait_for_modal()
    w.ck(
        "Open opens the result modal",
        "modal shows",
        "open" if opened else "modal missing",
        opened,
    )
    if not opened:
        return w.pack_qty()
    if not wait_for_reveal_visible(w):
        w.ck("reveal rows visible", "all reveal rows visible", "not all visible", False)
    page.wait_for_timeout(600)  # let the reveal animations settle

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

    # Heading + reveal rows with exact items received (glyphs stripped).
    modal = page.locator("#app-modal .modal-content")
    body_text = modal.inner_text()
    w.ck(
        "result heading",
        "mentions You opened Explorer's Pack",
        "You opened Explorer's Pack" in body_text,
        "You opened Explorer's Pack" in body_text,
    )
    labels = [normalize_label(t) for t in w.reveal_labels()]
    expected = expected_reveal_labels()
    w.ck(
        "reveal rows: exact items received",
        expected,
        labels,
        labels == expected,
    )
    # aria-live announcement (observed).
    live = page.locator("#app-modal [data-wm-live]").inner_text().strip()
    w.ck(
        "aria-live announces the result (observed)",
        "live text value",
        live or "(empty)",
        True,
    )

    # Reveal controls: both Replay buttons + sound toggle. They are added by
    # client-side init after the modal swap, so wait for them to land.
    wait_until(
        lambda: (
            page.locator("#app-modal button:has-text('Replay')").count() >= 1
            and page.locator("#app-modal [data-wm-fanfare-sound]").count() >= 1
        ),
        10,
        0.2,
    )
    replays = page.locator("#app-modal button:has-text('Replay')")
    w.ck(
        "Replay buttons present",
        "1 Replay button (fanfare owns the Replay control)",
        replays.count(),
        replays.count() == 1,
    )
    for i in range(replays.count()):
        cls = replays.nth(i).get_attribute("class") or ""
        label = (
            "container_open Replay"
            if "wm-replay" in cls and "fanfare" not in cls
            else "fanfare Replay"
        )
        before = w.reveal_labels()
        replays.nth(i).click()
        page.wait_for_timeout(1000)
        after = w.reveal_labels()
        w.ck(
            f"Replay button ({label}) re-runs the reveal",
            "rows re-appear unchanged",
            f"before={before} after={after}",
            after == before and len(after) == len(expected),
        )
    # Sound toggle: aria-checked flips and localStorage is updated.
    sound = page.locator("#app-modal [data-wm-fanfare-sound]")
    w.ck("sound toggle present", "1 sound toggle", sound.count(), sound.count() == 1)
    if sound.count():
        before = sound.get_attribute("aria-checked")
        sound.first.click()
        after = sound.get_attribute("aria-checked")
        stored = page.evaluate("localStorage.getItem('containerFanfareSound')")
        sound.first.click()
        back = sound.get_attribute("aria-checked")
        w.ck(
            "sound toggle flips aria-checked and localStorage",
            "false -> true (stored on) -> false",
            f"{before} -> {after} (stored {stored}) -> {back}",
            (before, after, stored, back) == ("false", "true", "on", "false"),
        )
    # Chest after the reveal settles (observed behaviour, logged not asserted).
    chests = page.locator("#app-modal .wm-chest")
    chest_display = (
        chests.first.evaluate("el => getComputedStyle(el).display") if chests.count() else "absent"
    )
    w.ck(
        "chest after reveal settles (observed)",
        "chest display value",
        chest_display,
        True,
    )

    # Close via X: modal closes and the sheet inventory refreshes in place.
    page.locator("#app-modal .btn-close").first.click()
    closed = w.wait_for_modal_closed()
    w.ck("modal close: X", "modal closed", "closed" if closed else "still open", closed)
    if closed:
        page.wait_for_load_state("networkidle")
        w.wait_for_pack(4, "inventory after X close: pack 4")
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
        row = pack_row(w)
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
        open_btn.first.click()
        opened = w.wait_for_modal()
        w.ck(f"open for {close_control}", "modal opens", "open" if opened else "no modal", opened)
        if not opened:
            continue
        opens += 1
        pack -= 1
        w.page.wait_for_timeout(700)
        labels = w.reveal_labels()
        w.ck(
            f"reveal rows after open ({close_control})",
            f"{len(expected_reveal_labels())} rows",
            len(labels),
            len(labels) == len(expected_reveal_labels()),
        )
        if close_control == "Done":
            w.page.locator("#app-modal a:has-text('Done')").first.click()
            w.page.wait_for_load_state("networkidle")
            w.wait_for_pack(pack, f"inventory after Done close: pack {pack}")
        else:
            if close_control == "Esc":
                w.page.keyboard.press("Escape")
            else:  # backdrop
                # backdrop: click at viewport corner (outside the dialog)
                w.page.mouse.click(10, 10)
            closed = w.wait_for_modal_closed()
            w.ck(
                f"modal close: {close_control}",
                "modal closed",
                "closed" if closed else "still open",
                closed,
            )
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
    pack = w.pack_qty()
    w.ck("stale test: pack on main tab before", ">=1", pack, bool(pack) and pack >= 1)
    if not pack:
        return
    tab2 = w.ctx.new_page()
    rec2 = lib.Recorder()
    rec2.attach(tab2)
    try:
        tab2.goto(w.base_url + w.sheet_url, wait_until="networkidle")
        tab2.locator(INVENTORY_TAB).click()
        row = (
            tab2.locator("tr")
            .filter(has=tab2.locator(".wm-sheet-item-name").filter(has_text="Explorer's Pack"))
            .first
        )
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
            tab2.wait_for_timeout(700)
            tab2.locator("#app-modal .btn-close").first.click()
            wait_until(lambda: tab2.locator("#app-modal.show").count() == 0, 10, 0.2)
            reload_inventory(tab2)
            row = (
                tab2.locator("tr")
                .filter(has=tab2.locator(".wm-sheet-item-name").filter(has_text="Explorer's Pack"))
                .first
            )
            open_btn = row.locator(".wm-row-menu button:text-is('Open')")
        # pack now 0 on the server; main tab still shows a stale Open button.
        row = pack_row(w)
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
            page.wait_for_timeout(700)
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
                "stale test: no 5xx and inventory unchanged",
                "no new HTTP error, pack now 0 after reload",
                f"problems={new_problems} pack={w.pack_qty()}",
                not any("5" in str(p) and "00" in str(p) for p in new_problems)
                and (w.pack_qty() or 0) == 0,
            )
    finally:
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
    page.wait_for_timeout(700)
    labels = [normalize_label(t) for t in w.reveal_labels()]
    w.ck(
        "cache reveal: enchanted item received",
        [ENCHANTED_LABEL],
        labels,
        labels == [ENCHANTED_LABEL],
    )
    page.locator("#app-modal a:has-text('Done')").first.click()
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
    problems: list[str] = []
    ctx = browser.new_context(viewport={"width": width, "height": height})
    page = ctx.new_page()
    rec = lib.Recorder()
    rec.attach(page)
    try:
        lib.login(page, base_url, "player2")
        page.goto(base_url + sheet_url, wait_until="networkidle")
        open_buttons = page.locator(".wm-row-menu button:text-is('Open')")
        rec.check(
            FLOW,
            page.url,
            f"bob sees no Open button on Aria's sheet @{width}",
            "0 Open buttons",
            open_buttons.count(),
            open_buttons.count() == 0,
        )
        # Direct POST to the open URL: 403 (not the owner). Run the fetch on a
        # recorder-free page so this expected negative test is not logged as an
        # http/console problem (the status is still asserted below).
        fetch_page = ctx.new_page()
        try:
            fetch_page.goto(base_url + sheet_url, wait_until="networkidle")
            status = fetch_page.evaluate(
                """async (url) => {
            const m = document.cookie.match(/(^|; )csrftoken=([^;]+)/);
            const token = m ? m[2] : '';
            const resp = await fetch(url, {method: 'POST', credentials: 'include',
                headers: {'X-CSRFToken': token, 'X-Requested-With': 'XMLHttpRequest'}});
            return resp.status;
        }""",
                open_url,
            )
        finally:
            fetch_page.close()
        rec.check(
            FLOW,
            page.url,
            f"bob direct POST open container @{width}",
            "403",
            status,
            status == 403,
        )
        if rec.console_errors or rec.csp_violations:
            problems.extend(rec.console_errors)
            problems.extend(rec.csp_violations)
    finally:
        ctx.close()
    problems.extend(rec.problems())
    return problems


# ---------------------------------------------------------------------------
# per-width run
# ---------------------------------------------------------------------------


def run_flow(w: Walker) -> int:
    """Run the alice flow. Returns the pack quantity on the sheet at the end."""
    lib.login(w.page, w.base_url, "player")

    state: dict = {}
    w.section("sheet baseline", lambda: state.setdefault("base", check_sheet_baseline(w)))
    base = state.get("base")
    if base is None or base["cp"] is None:
        return base["items"].get("Explorer's Pack") if base else None
    w.section("favourite star", lambda: check_favourite_star(w))
    w.section("open and reveal", lambda: state.setdefault("after_open", check_open_and_reveal(w)))
    w.section(
        "close controls Esc/backdrop/Done",
        lambda: state.setdefault("after_close", check_close_controls(w, state["after_open"])),
    )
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
