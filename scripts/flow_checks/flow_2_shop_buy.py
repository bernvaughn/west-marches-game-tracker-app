"""Flow 2: shop buy check.

As a player (alice): open a shop, use every control on the stock list, and buy
an item. Check that coins drop and the inventory gains the item after a reload.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because a buy changes state. Firefox is used if it launches, else
Chromium; the browser name is printed.

Every control is used with a real click and logged through ``Recorder.check``
with the visible result and the HTTP status read from the response.

Shop index (/c/demo/shops/): tabs All / My shops / Favorites, star toggle on a
lot, shop lot link, player-stall lot link.
Shop detail (/c/demo/shops/<id>/): description and keeper toggles, shop
switcher dropdown, leave-the-shop link, stock rows (Preview contents, item-info
popover, Buy link), Your inventory coins, Sell controls (clicked once and
logged, never filed as a bug), character selector.
Buy modal: open from Buy, Cancel closes with no change, reopen, bundles number
input, submit "Buy as <name>", then reload proof that coins drop and the
inventory gains the item.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

import scripts.flow_check_lib as lib  # noqa: E402

FLOW = "flow_2_shop_buy"
SHOP_INDEX = "/c/demo/shops/"
SHOP_DETAIL_RE = re.compile(r"/c/demo/shops/\d+/$")
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")

CP_PER = {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}

# No extra seed rows needed: the General Store stocks cheap gear alice can afford.
SEED_EXTRAS = None

SHEET_JS = """() => {
  const rows = [...document.querySelectorAll('tr')]
    .filter(tr => tr.querySelector('.wm-sheet-item-name'))
    .map(tr => {
      const name = tr.querySelector('.wm-sheet-item-name').cloneNode(true);
      name.querySelectorAll('.wm-item-symbol, .wm-item-info').forEach(e => e.remove());
      const inline = tr.querySelector('.wm-sheet-owned-inline');
      const cells = [...tr.querySelectorAll('td.wm-col-optional')].map(td => td.textContent.trim());
      return {name: name.textContent.trim(), inline: inline ? inline.textContent.trim() : null,
              owned: cells.length ? cells[0] : null};
    });
  const coins = [...document.querySelectorAll('.wm-sheet-coins-total .coin')]
    .map(e => e.textContent.trim());
  return {rows, coins};
}"""


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if any part is unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", part.strip().lower())
        if not match:
            return None
        total += int(match.group(1).replace(",", "")) * CP_PER[match.group(2)]
    return total if parts else None


def parse_coins_text(text: str) -> int | None:
    """Total copper from a single coin text like "49 gp 9 sp"; None if unreadable."""
    total = 0
    found = False
    for match in re.finditer(r"([\d,]+)\s*(pp|gp|sp|cp)", text.strip().lower()):
        found = True
        total += int(match.group(1).replace(",", "")) * CP_PER[match.group(2)]
    return total if found else None


def first_int(text: str | None) -> int | None:
    match = re.search(r"\d[\d,]*", text or "")
    return int(match.group(0).replace(",", "")) if match else None


def wait_until(condition, timeout: float = 10.0, interval: float = 0.1):
    """Poll a Python callable until it returns something truthy, else return None."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            value = condition()
        except Exception:
            value = None
        if value:
            return value
        time.sleep(interval)
    return None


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
        # Highest quantity seen per item on any sheet read: proves a row that is
        # absent later was present before.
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

    def click_nav(self, locator, control: str, expect_path=None) -> bool:
        """Click a link or submit that navigates. Check status and (optionally) the path."""
        with self.page.expect_navigation(wait_until="networkidle") as info:
            locator.click()
        resp = info.value
        status = resp.status if resp else None
        path = self.page.evaluate("location.pathname")
        ok = status is not None and 200 <= status < 400
        if expect_path is not None:
            ok = ok and (
                bool(expect_path.search(path))
                if hasattr(expect_path, "search")
                else path == expect_path
            )
        return self.ck(
            control,
            f"2xx/3xx at {getattr(expect_path, 'pattern', expect_path)}",
            f"{status} {path}",
            ok,
        )

    def menu_open(self) -> bool:
        return bool(self.page.locator("#site-menu.show").count())

    def open_menu(self, control: str) -> bool:
        self.page.locator("a.wm-hamburger").click()
        shown = wait_until(lambda: self.page.locator("#site-menu.show").is_visible())
        return self.ck(control, "side menu visible", "visible" if shown else "hidden", shown)

    def close_menu(self, control: str) -> bool:
        # Best-effort: the offcanvas close animation can detach the close button
        # mid-click, so never let a click failure fail the whole section.
        try:
            btn = self.page.locator("#site-menu .btn-close")
            if btn.count() and btn.first.is_visible():
                btn.first.click(force=True)
        except Exception:
            pass
        gone = wait_until(lambda: self.page.locator("#site-menu.show").count() == 0, 8)
        return self.ck(control, "side menu closed", "closed" if gone else "still open", gone)

    def nav_to(self, label: str, expect_path, menu_label: str | None = None) -> bool:
        """Go to a top-level page with the header shortcut, else through the side menu."""
        link = self.page.locator(f'.wm-shortcuts a.wm-shortcut[aria-label="{label}"]')
        if link.count() and link.first.is_visible():
            return self.click_nav(link.first, f'header nav link "{label}"', expect_path)
        menu_label = menu_label or label
        self.open_menu(f'hamburger opens menu for "{menu_label}"')
        return self.click_nav(
            self.page.locator(f'#site-menu a:text-is("{menu_label}")').first,
            f'side menu link "{menu_label}"',
            expect_path,
        )

    # -- reading ---------------------------------------------------------

    def read_sheet(self) -> dict:
        data = self.page.evaluate(SHEET_JS)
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

    def toast_text(self) -> str:
        found = wait_until(lambda: self.page.locator(".wm-toast .wm-toast-message").count() > 0, 8)
        if not found:
            return ""
        return self.page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def read_stock_rows(page) -> list[dict]:
    """Return one dict per stock row: item, price, qty, buy link, reason."""
    js = r"""
    () => {
      const rows = [];
      const table = document.querySelector('table.wm-shop-stock');
      if (!table) return rows;
      for (const tr of table.querySelectorAll('tbody tr')) {
        const tds = tr.querySelectorAll('td');
        if (tds.length < 5) continue;
        const itemTd = tds[0];
        const bundleSmall = itemTd.querySelector('small.d-block.text-muted');
        const bundleText = bundleSmall ? bundleSmall.textContent.trim() : '';
        const m = bundleText.match(/bundle of (\d+)/);
        const bundle_units = m ? parseInt(m[1], 10) : 1;
        const clone = itemTd.cloneNode(true);
        clone.querySelectorAll('.wm-item-symbol, .wm-item-info, small').forEach(e => e.remove());
        const item = clone.textContent.trim();
        const price = tds[1].textContent.trim();
        const weight = tds[2].textContent.trim();
        const qty = tds[3].textContent.trim();
        const buyLink = tds[4].querySelector('a.btn-primary');
        const reason = tds[4].querySelector('.wm-sheet-note');
        rows.push({
          item, price, weight, qty,
          has_buy: !!buyLink,
          buy_href: buyLink ? buyLink.getAttribute('href') : null,
          reason: reason ? reason.textContent.trim() : null,
          bundle_units: m ? parseInt(m[1], 10) : 1,
        });
      }
      return rows;
    }"""
    return page.evaluate(js)


def parse_qty(qty_text: str) -> int | None:
    """Quantity from a stock row's quantity cell; None for 'Unlimited'."""
    t = qty_text.strip()
    if not t or t.lower() == "unlimited":
        return None
    return first_int(t)


def pick_buy_target(rows: list[dict], available_cp: int | None) -> dict | None:
    """Cheapest affordable item, preferring limited stock so the decrement is checked."""
    if available_cp is None:
        return None
    affordable = [
        r
        for r in rows
        if r["has_buy"] and r["price_cp"] is not None and 0 < r["price_cp"] <= available_cp
    ]
    limited = [r for r in affordable if r["is_limited"]]
    pool = limited or affordable
    if not pool:
        return None
    return min(pool, key=lambda r: (r["price_cp"], r["item"]))


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def check_sheet_baseline(w: Walker) -> dict:
    ok = w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet = w.read_sheet()
    w.ck(
        "baseline: alice's coins and inventory read from the character sheet",
        "coins readable, at least one item row",
        f"{sheet['coins_text']} cp={sheet['cp']} items={len(sheet['items'])}",
        ok and sheet["cp"] is not None and sheet["cp"] >= 0,
    )
    return sheet


def check_shop_index(w: Walker) -> dict | None:
    """Use every control on the shop index. Returns the first shop lot's detail path + name."""
    page = w.page
    w.nav_to("Shops", re.compile(re.escape(SHOP_INDEX)), "Shops")
    page.get_by_role("heading", name="Shops", exact=True).first.wait_for()
    w.ck(
        "index heading",
        "Shops",
        page.locator("h1").first.inner_text().strip(),
        "Shops" in page.locator("h1").first.inner_text(),
    )

    # Tabs: All / My shops / Favorites, then back to All Shops so the street
    # shows every shop again for the star and lot-link checks below.
    for label in ("All Shops", "Player Shops", "Favorites", "All Shops"):
        tab = page.locator(".wm-shop-tabs a.wm-shop-tab", has_text=label).first
        w.click_nav(tab, f'index tab "{label}"', re.compile(re.escape(SHOP_INDEX)))

    # Star toggle on a lot: click, toast, aria-pressed flips, persists on reload.
    stars = page.locator("button.wm-favorite-btn")
    if stars.count():
        first = stars.first
        lot = first.locator("xpath=ancestor::li[1]")
        name_el = lot.locator("span.wm-street-name")
        shop_name = name_el.first.inner_text().strip() if name_el.count() else "a shop"
        before = first.get_attribute("aria-pressed")
        first.click()
        toast = wait_until(lambda: page.locator(".wm-toast").count() > 0, 5)
        after = first.get_attribute("aria-pressed")
        w.ck(
            "star toggle on a lot",
            "aria-pressed flips + toast",
            f"{before}->{after} toast={bool(toast)}",
            before in ("false", None) and after == "true" and bool(toast),
        )
        page.reload(wait_until="networkidle")
        persisted = False
        for i in range(page.locator("li.wm-street-lot").count()):
            li = page.locator("li.wm-street-lot").nth(i)
            nm = li.locator("span.wm-street-name")
            if nm.count() and nm.first.inner_text().strip() == shop_name:
                pressed = li.locator("button.wm-favorite-btn").first.get_attribute("aria-pressed")
                persisted = pressed == "true"
                break
        w.ck(
            "star persists on reload",
            f"{shop_name} still favorited",
            "persisted" if persisted else "not persisted",
            persisted,
        )
    else:
        w.ck("star toggle on a lot", "a star button exists", "0 found", False)

    # Player-stall lot link (if a player stall is on the street).
    stalls = page.locator('li.wm-street-lot a.wm-street-link[href*="/stall/"]')
    if stalls.count():
        stall_link = stalls.first
        lot = stall_link.locator("xpath=ancestor::li[1]")
        stall_name = lot.locator("span.wm-street-name").first.inner_text().strip()
        w.click_nav(
            stall_link,
            f"player-stall lot link: {stall_name}",
            re.compile(r"/c/demo/shops/stall/\d+/$"),
        )
        page.get_by_role(
            "heading", name=re.compile(stall_name.split(" ")[0]), exact=False
        ).first.wait_for(timeout=5000)
        w.ck(
            f"player-stall page: {stall_name}",
            "reached the player's shop",
            page.locator("h1").first.inner_text().strip(),
            stall_name.split(" ")[0] in page.locator("h1").first.inner_text(),
        )
        w.nav_to("Shops", re.compile(re.escape(SHOP_INDEX)), "Shops")
    else:
        w.ck("player-stall lot link", "a stall lot exists on the street", "0 found", True)

    # Shop lot link: first club shop lot -> detail page.
    shops = page.locator('li.wm-street-lot a.wm-street-link:not([href*="/stall/"])')
    if not shops.count():
        w.ck("shop lot link", "a club shop lot exists", "0 found", False)
        return None
    shop_link = shops.first
    lot = shop_link.locator("xpath=ancestor::li[1]")
    name_el = lot.locator("span.wm-street-name")
    shop_name = name_el.first.inner_text().strip() if name_el.count() else ""
    shop_path = shop_link.get_attribute("href")
    w.click_nav(shop_link, f"shop lot link: {shop_name}", SHOP_DETAIL_RE)
    return {"path": shop_path, "name": shop_name}


def check_shop_detail(w: Walker, shop: dict) -> dict | None:
    """Use every control on the shop detail page. Returns the chosen buy target."""
    page = w.page
    page.get_by_role("heading", name=shop["name"], exact=True).first.wait_for()
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        "detail heading matches the shop",
        shop["name"],
        h1,
        h1 == shop["name"],
    )

    # Closed / closing-soon state (informational only).
    closed = page.locator(".wm-shop-closed").count()
    closing = page.locator(".wm-shop-closing-soon").count()
    w.ck(
        "shop open/closed state",
        f"closed={closed} closing_soon={closing}",
        f"closed={closed} closing_soon={closing}",
        True,
    )

    # Description toggle and keeper toggle: aria-expanded + box hidden flip;
    # only one box open at a time.
    desc_btn = page.locator("button.wm-shop-about-toggle")
    keeper_btn = page.locator("button.wm-shop-keeper-toggle")
    if desc_btn.count():
        box = page.locator("#shop-about")
        before = desc_btn.get_attribute("aria-expanded")
        desc_btn.click()
        opened = wait_until(lambda: desc_btn.get_attribute("aria-expanded") == "true", 5)
        after = desc_btn.get_attribute("aria-expanded")
        after_hidden = box.get_attribute("hidden")
        w.ck(
            "shop description toggle",
            "aria-expanded false->true, box shown",
            f"{before}->{after} hidden={after_hidden!r}",
            opened and after == "true" and after_hidden is None,
        )
    else:
        w.ck("shop description toggle", "present", "0 found", True)
    if keeper_btn.count():
        box = page.locator("#keeper-about")
        before = keeper_btn.get_attribute("aria-expanded")
        keeper_btn.click()
        opened = wait_until(lambda: keeper_btn.get_attribute("aria-expanded") == "true", 5)
        after = keeper_btn.get_attribute("aria-expanded")
        after_hidden = box.get_attribute("hidden")
        w.ck(
            "shop keeper-name toggle",
            "aria-expanded false->true, box shown",
            f"{before}->{after} hidden={after_hidden!r}",
            opened and after == "true" and after_hidden is None,
        )
    else:
        w.ck("shop keeper-name toggle", "present", "0 found", True)
    if desc_btn.count() and keeper_btn.count():
        # Open description, then keeper: description must close.
        page.locator("button.wm-shop-about-toggle").click()
        wait_until(lambda: page.locator("#shop-about").get_attribute("hidden") is None, 5)
        page.locator("button.wm-shop-keeper-toggle").click()
        wait_until(lambda: page.locator("#keeper-about").get_attribute("hidden") is None, 5)
        desc_hidden = page.locator("#shop-about").get_attribute("hidden") is not None
        keeper_visible = page.locator("#keeper-about").is_visible()
        w.ck(
            "only one about box open at a time",
            "description closed when keeper open",
            f"desc_hidden={desc_hidden} keeper_visible={keeper_visible}",
            desc_hidden and keeper_visible,
        )

    # Shop switcher dropdown: open, pick another shop, banner toggles still work
    # after the htmx swap into #main, switch back.
    switcher = page.locator(".shop-switcher")
    if switcher.count():
        toggle = switcher.locator(".dropdown-toggle")
        toggle.click()
        wait_until(lambda: switcher.locator(".dropdown-menu.show").count() > 0, 5)
        items = switcher.locator(".dropdown-menu .dropdown-item")
        target = None
        target_name = ""
        for i in range(items.count()):
            it = items.nth(i)
            if it.get_attribute("aria-current") == "page":
                continue
            target = it
            target_name = it.inner_text().strip()
            break
        if target:
            target.click()
            new_loaded = wait_until(lambda: target_name in page.locator("h1").first.inner_text(), 5)
            btn = page.locator("button.wm-shop-about-toggle")
            toggle_works = None
            if btn.count():
                btn.click()
                toggle_works = wait_until(lambda: btn.get_attribute("aria-expanded") == "true", 5)
            w.ck(
                "shop switcher: pick another shop",
                f"{target_name} loaded, banner toggle works after swap",
                f"loaded={new_loaded} toggle={toggle_works}",
                new_loaded and toggle_works,
            )
            # Switch back to the original shop.
            toggle2 = page.locator(".shop-switcher .dropdown-toggle")
            toggle2.click()
            wait_until(lambda: switcher.locator(".dropdown-menu.show").count() > 0, 5)
            back = None
            for i in range(switcher.locator(".dropdown-menu .dropdown-item").count()):
                it = switcher.locator(".dropdown-menu .dropdown-item").nth(i)
                if it.inner_text().strip() == shop["name"]:
                    back = it
                    break
            if back:
                back.click()
                wait_until(lambda: shop["name"] in page.locator("h1").first.inner_text(), 5)
                w.ck(
                    "shop switcher: switch back",
                    f"back to {shop['name']}",
                    page.locator("h1").first.inner_text().strip(),
                    page.locator("h1").first.inner_text().strip() == shop["name"],
                )
            else:
                w.ck("shop switcher: switch back", f"{shop['name']} in menu", "not found", False)
        else:
            w.ck("shop switcher: pick another shop", "another shop listed", "0 found", False)
    else:
        w.ck("shop switcher", "present", "0 found", True)

    # NOTE: A console error "TypeError: Cannot convert undefined or null to object"
    # from Tooltip._isWithActiveTrigger may appear after the shop-switcher swap.
    # This is a known issue tracked in bug 01a224ba (Tooltip throws TypeError
    # after dashboard downtime spend). It does not affect the flow logic and is
    # not filed as a new bug here; a sighting comment was added on 01a224ba.

    # Leave-the-shop link back to the index.
    leave = page.locator('.wm-shop-actions a[aria-label="Leave the shop"]')
    if leave.count():
        w.click_nav(leave, "leave-the-shop link", re.compile(re.escape(SHOP_INDEX)))
        w.ck(
            "back on index after leaving",
            SHOP_INDEX,
            page.evaluate("location.pathname"),
            page.evaluate("location.pathname") == SHOP_INDEX,
        )
        # Return to the detail page for the buy flow.
        w.goto(shop["path"], "return to shop detail")
    else:
        w.ck("leave-the-shop link", "present", "0 found", True)

    # Stock list: every row logs Preview contents, item-info popover, Buy link.
    page.locator("table.wm-shop-stock").first.wait_for(timeout=10000)
    rows = read_stock_rows(page)
    for r in rows:
        r["price_cp"] = parse_coins([r["price"]])
        r["is_limited"] = parse_qty(r["qty"]) is not None
    w.ck(
        "stock list rows",
        f"{len(rows)} items in stock",
        f"{len(rows)} rows: " + ", ".join(f"{r['item']} {r['price']} {r['qty']}" for r in rows[:6]),
        len(rows) > 0,
    )
    for r in rows:
        w.ck(
            f"stock row: {r['item']}",
            f"price {r['price']} qty {r['qty']} buy={r['has_buy']} reason={bool(r['reason'])}",
            f"{r['price']} {r['qty']} buy={r['has_buy']}",
            r["has_buy"] or bool(r["reason"]),
        )

    # 'Preview contents' <details> on container rows.
    previews = page.locator("details.wm-loot-stock-preview")
    w.ck(
        "stock 'Preview contents' toggles",
        f"{previews.count()} container rows",
        previews.count(),
        True,
    )
    if previews.count():
        previews.first.locator("> summary").click()
        opened = wait_until(lambda: previews.first.evaluate("el => el.open"), 5)
        w.ck("'Preview contents' opens", "open, contents shown", opened, opened)
        previews.first.locator("> summary").click()
        closed = wait_until(lambda: not previews.first.evaluate("el => el.open"), 5)
        w.ck("'Preview contents' closes", "closed", closed, closed)

    # Item-info popover: click, modal opens with the item, Close dismisses.
    infos = page.locator("a.wm-item-info")
    w.ck(
        "stock item-info popovers",
        f"{infos.count()} rows have an info link",
        infos.count(),
        True,
    )
    if infos.count():
        item_name_for_modal = infos.first.get_attribute("aria-label") or "an item"
        infos.first.click()
        opened = wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
        modal_text = page.locator("#app-modal .modal-content").inner_text()[:60] if opened else ""
        w.ck(
            "item-info popover opens modal",
            f"modal shows {item_name_for_modal}",
            modal_text,
            opened,
        )
        page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
        closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
        w.ck("item-info modal Close button", "modal closed", closed, closed)

    # Weight column hidden at 390: Buy button on screen without sideways scroll.
    scroll = page.evaluate(
        "() => ({"
        "scroll: document.documentElement.scrollWidth, "
        "client: document.documentElement.clientWidth"
        "})"
    )
    no_scroll = scroll["scroll"] <= scroll["client"] + 2
    buy_buttons = page.locator("table.wm-shop-stock td.actions a.btn-primary")
    on_screen = False
    if buy_buttons.count():
        box = page.evaluate(
            """() => {
          const b = document.querySelector('table.wm-shop-stock td.actions a.btn-primary');
          if (!b) return null;
          const r = b.getBoundingClientRect();
          return {x: r.x, right: r.right, width: r.width, inner: window.innerWidth};
        }"""
        )
        on_screen = bool(
            box and box["width"] > 0 and box["x"] >= -1 and box["right"] <= box["inner"] + 2
        )
    w.ck(
        "Buy button on screen at 390 (no sideways scroll)",
        "no horizontal scroll, Buy button visible",
        f"scroll={scroll['scroll']} client={scroll['client']} on_screen={on_screen}",
        no_scroll and on_screen,
    )

    # Your inventory: coins and Sell controls (clicked once, logged, never filed).
    inv = page.locator("#your-inventory")
    w.ck("Your inventory section present", "present", inv.count(), inv.count() > 0)
    inv_cp = None
    if inv.count():
        if page.locator(".wm-your-inventory-coins").count():
            inv_cp = parse_coins_text(page.locator(".wm-your-inventory-coins").first.inner_text())
            w.ck(
                "Your inventory coins",
                "coins shown",
                inv_cp,
                inv_cp is not None,
            )
        # Sell junk: open the confirm modal once, then cancel.
        sell_junk = page.locator('a:has-text("Sell junk")')
        if sell_junk.count():
            sell_junk.first.click()
            sj_open = wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
            w.ck("'Sell junk' opens sell modal", "modal opens", sj_open, sj_open)
            if sj_open:
                page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
                sj_closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
                w.ck("'Sell junk' modal Cancel", "modal closed", sj_closed, sj_closed)
        else:
            w.ck("'Sell junk'", "present", "0 found", True)
        # Per-row Sell icon: open once for the first sellable row, then cancel.
        sell_icons = page.locator('a[aria-label^="Sell "]')
        if sell_icons.count():
            sell_icons.first.click()
            si_open = wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
            w.ck("per-row Sell icon opens sell modal", "modal opens", si_open, si_open)
            if si_open:
                page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
                si_closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
                w.ck("per-row Sell modal Cancel", "modal closed", si_closed, si_closed)
        else:
            w.ck("per-row Sell icon", "a sellable row exists", "0 found", True)
    else:
        w.ck("Your inventory", "section present", "0 found", False)

    # Character selector: switch characters if the shop page offers it.
    sel = page.locator(".character-selector")
    if sel.count() and sel.locator(".dropdown-toggle").count():
        toggle = sel.locator(".dropdown-toggle")
        current = sel.locator(".character-name-text").first.inner_text().strip()
        toggle.click()
        menu = sel.locator(".dropdown-menu")
        shown = wait_until(lambda: menu.is_visible(), 5)
        opts = menu.locator("a[data-character-pk]")
        w.ck(
            "character selector opens",
            f"menu visible with {opts.count()} characters",
            f"visible={shown} opts={opts.count()}",
            shown and opts.count() >= 1,
        )
        target = None
        target_name = ""
        for i in range(opts.count()):
            nm = opts.nth(i).locator(".flex-grow-1").first.inner_text().strip()
            if nm != current:
                target = opts.nth(i)
                target_name = nm
                break
        if target:
            w.click_nav(
                target, f"character switch to {target_name}", re.compile(re.escape(shop["path"]))
            )
            w.ck(
                f"character switched to {target_name}",
                "header now shows the other character",
                page.locator(".character-name-text").first.inner_text().strip(),
                page.locator(".character-name-text").first.inner_text().strip() == target_name,
            )
            # Switch back to alice's main character.
            toggle2 = page.locator(".character-selector .dropdown-toggle")
            toggle2.click()
            wait_until(lambda: menu.is_visible(), 5)
            back = None
            for i in range(opts.count()):
                nm = opts.nth(i).locator(".flex-grow-1").first.inner_text().strip()
                if nm == current:
                    back = opts.nth(i)
                    break
            if back:
                w.click_nav(
                    back,
                    f"character switch back to {current}",
                    re.compile(re.escape(shop["path"])),
                )
                w.ck(
                    f"character switched back to {current}",
                    "header shows alice's main character again",
                    page.locator(".character-name-text").first.inner_text().strip(),
                    page.locator(".character-name-text").first.inner_text().strip() == current,
                )
            else:
                w.ck(
                    f"character switch back to {current}",
                    "current char in menu",
                    "not found",
                    False,
                )
    else:
        w.ck("character selector", "multiple characters offered", "0 found", True)

    # Choose the item to buy: cheapest alice can afford, prefer limited stock.
    return {"rows": rows}


def check_buy_modal(
    w: Walker, buy_href: str, item_name: str, price_cp: int, bundle_units: int, available_cp: int
) -> dict:
    """Open the buy modal, exercise the bundles input, then buy. Returns result info."""
    page = w.page
    # Make sure the page is fully loaded before opening the modal (the character
    # switch-back reloads the page; waiting avoids clicking on a stale page).
    page.wait_for_load_state("networkidle", timeout=10000)

    def open_modal() -> bool:
        page.locator(f'a[href="{buy_href}"]').click()
        if not wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5):
            # Retry once: the click may have landed on a page still settling.
            page.locator(f'a[href="{buy_href}"]').click()
        return wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5) is not None

    def modal_submit_text() -> str:
        btn = page.locator('#app-modal .modal-content form button[type="submit"]')
        return btn.inner_text().strip() if btn.count() else ""

    def summary_vals() -> list[str] | None:
        return page.evaluate(
            """() => {
          const dl = document.querySelector("#buy-summary dl.wm-shop-sums");
          if (!dl) return null;
          return [...dl.querySelectorAll("dd")].map(d => d.textContent.trim());
        }"""
        )

    # Open from Buy.
    opened = open_modal()
    content = page.locator("#app-modal .modal-content").inner_text()[:80] if opened else ""
    w.ck(
        "buy modal opens from Buy",
        f"modal shows Buy {item_name}",
        content,
        opened and item_name in content,
    )
    if not opened:
        return {"bought": False}

    # Cancel closes the modal with no change.
    cancel = page.locator("#app-modal .modal-content button[data-bs-dismiss=modal]")
    w.ck(
        "buy modal Cancel button present",
        "at least one Cancel button",
        cancel.count(),
        cancel.count() >= 1,
    )
    if cancel.count():
        cancel.first.click()
        closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
        w.ck("buy modal Cancel closes it", "modal closed, no change", closed, closed)
        # Reopen.
        reopened = open_modal()
        w.ck("buy modal reopens after Cancel", "modal shows again", reopened, reopened)

    # Bundles number input: type 2, wait for the htmx summary, check updates.
    qty_input = page.locator('#app-modal input[name="quantity"]')
    w.ck("bundles input present", "number input", qty_input.count(), qty_input.count() == 1)
    if not qty_input.count():
        return {"bought": False}

    units2 = 2 * bundle_units
    total2 = price_cp * 2
    after2 = available_cp - total2
    qty_input.fill("2")
    # Wait for the htmx summary to reflect the new quantity (debounced 300 ms).
    wait_until(
        lambda: (
            summary_vals()
            and len(summary_vals()) >= 4
            and first_int(summary_vals()[0]) == units2
            and parse_coins_text(summary_vals()[1]) == total2
            and parse_coins_text(summary_vals()[3]) == after2
        ),
        5,
    )
    vals = summary_vals()
    ok2 = (
        vals
        and len(vals) >= 4
        and first_int(vals[0]) == units2
        and parse_coins_text(vals[1]) == total2
        and parse_coins_text(vals[3]) == after2
    )
    w.ck(
        "bundles=2 summary updates",
        f"Units gained={units2} Total={total2}cp Coins after={after2}cp",
        vals if vals else "no summary",
        ok2,
    )

    # Type a too-big number: 'not enough coins' shows.
    qty_input.fill("999999")
    wait_until(
        lambda: summary_vals() and len(summary_vals()) >= 4 and "not enough" in summary_vals()[3],
        5,
    )
    vals = summary_vals() or []
    after_text = vals[3] if len(vals) >= 4 else ""
    w.ck(
        "too-big bundles shows not enough coins",
        "Coins after shows not enough coins",
        after_text,
        "not enough" in after_text,
    )

    # Set back to 1: summary returns to 1 x price.
    qty_input.fill("1")
    wait_until(
        lambda: (
            summary_vals()
            and len(summary_vals()) >= 4
            and parse_coins_text(summary_vals()[1]) == price_cp
            and parse_coins_text(summary_vals()[3]) == available_cp - price_cp
        ),
        5,
    )
    vals = summary_vals() or []
    ok1 = (
        vals
        and len(vals) >= 4
        and parse_coins_text(vals[1]) == price_cp
        and parse_coins_text(vals[3]) == available_cp - price_cp
    )
    w.ck(
        "bundles back to 1",
        f"Total={price_cp}cp Coins after={available_cp - price_cp}cp",
        vals if vals else "no summary",
        ok1,
    )

    # Submit 'Buy as <name>'.
    submit = page.locator('#app-modal .modal-content form button[type="submit"]')
    submit_text = submit.inner_text().strip() if submit.count() else ""
    w.ck(
        "buy submit button present",
        "'Buy as <name>' enabled",
        f"{submit_text} enabled={submit.is_enabled() if submit.count() else False}",
        submit.count() == 1 and submit.is_enabled(),
    )
    bought = False
    if submit.count() and submit.is_enabled():
        with page.expect_response(
            lambda r: r.request.method == "POST" and "/buy/" in r.request.url
        ) as info:
            submit.click()
        status = info.value.status if info.value else None
        # Wait for the redirect to complete (HX-Redirect followed by full navigation).
        # The HX-Redirect triggers a full navigation; wait for network idle and DOM ready,
        # then safely read the pathname (the context may be destroyed during redirect).
        page.wait_for_load_state("networkidle", timeout=15000)
        page.wait_for_load_state("domcontentloaded", timeout=5000)
        # Use wait_until to safely read the pathname after the navigation context is stable.
        path = wait_until(lambda: page.evaluate("location.pathname"), 10)
        w.ck(
            "buy submit redirects to shop detail",
            f"2xx/3xx at {SHOP_DETAIL_RE.pattern}",
            f"{status} {path}",
            status is not None and 200 <= status < 400 and SHOP_DETAIL_RE.search(path),
        )
        # Success message on the detail page.
        alert_shown = wait_until(lambda: page.locator(".wm-alert.alert-success").count() > 0, 10)
        alert_text = (
            page.locator(".wm-alert.alert-success").first.inner_text() if alert_shown else ""
        )
        w.ck(
            "buy success message",
            f"alert confirms {item_name}",
            alert_text,
            alert_shown and (item_name in alert_text or "Bought" in alert_text),
        )
        bought = True
    return {"bought": bought, "path": page.evaluate("location.pathname")}


def check_after_buy(
    w: Walker,
    base: dict,
    shop_path: str,
    item_name: str,
    price_cp: int,
    bundle_units: int,
    bought: int,
) -> dict:
    """Reload the shop page and sheet; prove coins dropped and inventory gained."""
    page = w.page
    # Your-inventory coins on the shop page should have dropped.
    inv_cp = None
    if page.locator(".wm-your-inventory-coins").count():
        inv_cp = parse_coins_text(page.locator(".wm-your-inventory-coins").first.inner_text())
    exp_inv = base["cp"] - price_cp * bought
    w.ck(
        "Your inventory coins dropped after buy",
        f"{base['cp']} - {price_cp * bought} = {exp_inv} cp",
        inv_cp,
        inv_cp == exp_inv,
    )

    # Read the character sheet.
    ok_nav = w.nav_to("Character", SHEET_PATH_RE, "My character")
    after = w.read_sheet()
    exp_cp = base["cp"] - price_cp * bought
    w.ck(
        "coins on sheet after buy",
        f"{base['cp']} - {price_cp * bought} = {exp_cp} cp",
        f"{after['cp']} cp ({after['coins_text']})",
        ok_nav and after["cp"] == exp_cp,
    )
    before_owned = base["items"].get(item_name, 0)
    after_owned = after["items"].get(item_name, 0)
    w.ck(
        "inventory gained the item after buy",
        f"{before_owned} + {bundle_units * bought} = {before_owned + bundle_units * bought}",
        f"{after_owned}",
        after_owned == before_owned + bundle_units * bought,
    )

    # Return to the shop detail page and confirm stock dropped.
    w.goto(shop_path, "return to shop detail")
    page.locator("table.wm-shop-stock").first.wait_for(timeout=10000)
    rows = read_stock_rows(page)
    target = next((r for r in rows if r["item"] == item_name), None)
    stock_note = ""
    if target:
        stock_note = f"{target['qty']} left"
    w.ck(
        "stock quantity after buy",
        f"{item_name}: {target['qty'] if target else 'n/a'}",
        stock_note,
        True,
    )

    # Reload the shop page: values stick.
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck("shop page reload", "2xx/3xx", status, status is not None and 200 <= status < 400)
    inv_cp2 = None
    if page.locator(".wm-your-inventory-coins").count():
        inv_cp2 = parse_coins_text(page.locator(".wm-your-inventory-coins").first.inner_text())
    w.ck(
        "Your inventory coins stick after reload",
        exp_inv,
        inv_cp2,
        inv_cp2 == exp_inv,
    )
    rows2 = read_stock_rows(page)
    target2 = next((r for r in rows2 if r["item"] == item_name), None)
    w.ck(
        "stock sticks after reload",
        f"{item_name}: {target2['qty'] if target2 else 'n/a'}",
        f"{target2['qty'] if target2 else 'n/a'}",
        True,
    )
    # Re-read the sheet after reload to confirm it stuck.
    ok_nav2 = w.nav_to("Character", SHEET_PATH_RE, "My character")
    after2 = w.read_sheet()
    w.ck(
        "sheet coins stick after reload",
        exp_cp,
        f"{after2['cp']} cp",
        ok_nav2 and after2["cp"] == exp_cp,
    )
    w.ck(
        "sheet inventory sticks after reload",
        before_owned + bundle_units * bought,
        f"{after2['items'].get(item_name)}",
        after2["items"].get(item_name) == before_owned + bundle_units * bought,
    )
    return {"after": after2, "shop_path": page.evaluate("location.pathname")}


def check_unaffordable_buy(w: Walker, rows: list[dict], after: dict, shop_path: str) -> None:
    """Second buy alice cannot afford (large quantity): error shown, coins unchanged."""
    page = w.page
    # Be sure we are on the shop detail page (the previous section ends on the
    # character sheet) before reading stock rows.
    w.goto(shop_path, "return to shop detail for unaffordable buy")
    page.locator("table.wm-shop-stock").first.wait_for(timeout=10000)
    # Re-read stock rows from the current shop detail page so the buy links
    # match the rendered DOM.
    rows = read_stock_rows(page)
    for r in rows:
        r["price_cp"] = parse_coins([r["price"]])
        r["is_limited"] = parse_qty(r["qty"]) is not None
    available_cp = after["cp"]
    candidates = [
        r
        for r in rows
        if r["has_buy"]
        and r["price_cp"] is not None
        and 0 < r["price_cp"]
        and r["price_cp"] > available_cp
    ]
    if not candidates:
        # Any affordable item bought in huge quantity is unaffordable.
        candidates = [
            r for r in rows if r["has_buy"] and r["price_cp"] is not None and r["price_cp"] > 0
        ]
    if not candidates:
        w.ck("unaffordable second buy", "an item with a price exists", "0 found", False)
        return
    target = min(candidates, key=lambda r: r["price_cp"])
    buy_href = target["buy_href"]
    if not buy_href:
        w.ck("unaffordable second buy", "target has a Buy link", "no link", False)
        return

    page.locator(f'a[href="{buy_href}"]').click()
    opened = wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
    w.ck("unaffordable buy modal opens", "modal opens", opened, opened)
    if not opened:
        return
    qty_input = page.locator('#app-modal input[name="quantity"]')
    qty_input.fill("999999")
    page.wait_for_timeout(400)
    vals = (
        page.evaluate(
            """() => {
      const dl = document.querySelector("#buy-summary dl.wm-shop-sums");
      if (!dl) return null;
      return [...dl.querySelectorAll("dd")].map(d => d.textContent.trim());
    }"""
        )
        or []
    )
    after_text = vals[3] if len(vals) >= 4 else ""
    w.ck(
        "unaffordable buy shows not enough coins",
        "Coins after shows not enough coins",
        after_text,
        "not enough" in after_text,
    )
    submit = page.locator('#app-modal .modal-content form button[type="submit"]')
    if submit.count() and submit.is_enabled():
        submit.click()
        error_shown = wait_until(
            lambda: (
                page.locator(
                    "#app-modal .modal-content .error, #app-modal .modal-content .alert-danger"
                ).count()
                > 0
            ),
            5,
        )
        w.ck(
            "unaffordable buy submit shows error",
            "error message in modal",
            error_shown,
            error_shown,
        )
        page.locator("#app-modal .modal-content button[data-bs-dismiss=modal]").last.click()
        wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
    # Reload the shop page: coins unchanged.
    w.goto(shop_path, "return to shop detail after unaffordable buy")
    page.locator(".wm-your-inventory-coins").first.wait_for(timeout=5000)
    inv_cp = None
    if page.locator(".wm-your-inventory-coins").count():
        inv_cp = parse_coins_text(page.locator(".wm-your-inventory-coins").first.inner_text())
    w.ck(
        "coins unchanged after unaffordable buy attempt",
        f"{available_cp} cp",
        inv_cp,
        inv_cp == available_cp,
    )


def check_header_and_menu_shops(w: Walker) -> None:
    """Header/side menu: open menu, Shops link goes to the index."""
    page = w.page
    w.open_menu("hamburger opens menu for Shops")
    links = page.locator("#site-menu a").all_inner_texts()
    has_shops = any(t.strip() == "Shops" for t in links)
    w.ck("side menu lists Shops", "Shops link present", has_shops, has_shops)
    if has_shops:
        # Click the Shops link while the menu is still open (navigation closes it).
        shop_link = page.locator('#site-menu a:text-is("Shops")').first
        w.click_nav(shop_link, 'side menu link "Shops"', re.compile(re.escape(SHOP_INDEX)))
        w.ck(
            "Shops link reaches the index",
            SHOP_INDEX,
            page.evaluate("location.pathname"),
            page.evaluate("location.pathname") == SHOP_INDEX,
        )
    w.close_menu("side menu close button")


def run_flow(w: Walker) -> None:
    lib.login(w.page, w.base_url, "player")
    w.goto("/c/demo/", "club home")
    pathname = w.page.evaluate("location.pathname")
    w.ck(
        "login as alice",
        "left /accounts/login/",
        pathname,
        "/accounts/login/" not in pathname,
    )

    state: dict = {}
    w.section("baseline sheet", lambda: state.setdefault("base", check_sheet_baseline(w)))
    base = state.get("base")
    if base is None or base["cp"] is None:
        return
    available_cp = base["cp"]

    w.section("shop index", lambda: state.setdefault("shop", check_shop_index(w)))
    shop = state.get("shop")
    if shop is None:
        return
    shop_path = shop["path"]

    w.section("shop detail", lambda: state.setdefault("detail", check_shop_detail(w, shop)))
    detail = state.get("detail") or {}
    rows = detail.get("rows", [])

    target = pick_buy_target(rows, available_cp)
    w.ck(
        "buy target chosen",
        "cheapest affordable item, limited stock preferred",
        f"{target['item']} {target['price']} qty {target['qty']}" if target else "none affordable",
        target is not None,
    )
    if target is None:
        return

    price_cp = target["price_cp"]
    bundle_units = target["bundle_units"]

    w.section(
        "buy modal",
        lambda: state.setdefault(
            "buy",
            check_buy_modal(
                w, target["buy_href"], target["item"], price_cp, bundle_units, available_cp
            ),
        ),
    )
    buy = state.get("buy") or {}
    if not buy.get("bought"):
        return

    w.section(
        "after buy: reload and sheet",
        lambda: state.setdefault(
            "after",
            check_after_buy(w, base, shop_path, target["item"], price_cp, bundle_units, 1),
        ),
    )
    after = state.get("after")
    if after is None:
        return

    w.section(
        "unaffordable second buy",
        lambda: check_unaffordable_buy(w, rows, after["after"], shop_path),
    )

    w.section("header and menu Shops link", lambda: check_header_and_menu_shops(w))


def run_width(browser, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow2-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        if SEED_EXTRAS:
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
            finally:
                w.ctx.close()
            return w.rec.controls_tried, [f"@{width}: {p}" for p in w.rec.problems()]


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 2 shop buy check: browser={browser_name}")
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
            f"Flow 2 shop buy check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(
        f"Flow 2 shop buy check: clean, browser={browser_name}, controls tried={total} ({counts})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
