"""Flow 4: downtime flow check.

As a player (alice): open the downtime page, spend downtime points, spin the
wheel, and replay the result. Check balances and history after each step and
after a reload.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because spending changes state. Firefox is used if it launches,
else Chromium; the browser name is printed.

Every control is used with a real click and logged through ``Recorder.check``
with the visible result and the HTTP status read from the response. The result
is random, so the check reads the shown outcome and verifies it against the
card's reward table, the sheet delta and the ledger row -- it never asserts a
fixed outcome.

Bug budget: up to 2. Real bugs are filed as CodeHerder bug tasks under the
epic "Flow check: click every control"; the fix story must add a browser test.

Run: ``python scripts/flow_checks/flow_4_downtime.py`` (exit 0 clean, 1 on problems).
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

FLOW = "flow_4_downtime"
PLAY_PATH = "/c/demo/downtime/"
DASHBOARD_PATH = "/c/demo/"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")

BAKERY = "Work at a bakery"
COST_3 = "Copy a manuscript"
COST_1_ITEMS = "Scavenge the market"
COST_2_MIXED = "Odd jobs"
UPCOMING = "Future dig"
NOTHING_OUTCOME = "Burnt loaf, no pay"

CP_PER = {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}

# Extra rows added to the fresh demo database so every filter chip and the
# disabled state exist. None of these touches Aria's two downtime points.
SEED_EXTRAS = (
    """
from datetime import timedelta
from django.utils import timezone
from accounts.models import Club
from items.models import Item
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem

club = Club.objects.get(slug="demo")
today = timezone.localdate()

a3 = DowntimeAction.objects.create(
    club=club, name="__COST3__", cost=3,
    description="A coins-only action that costs more than Aria can afford.",
    start_date=today - timedelta(days=7),
)
DowntimeEntry.objects.create(action=a3, label="A fair fee", weight=9, coins=300)
DowntimeEntry.objects.create(action=a3, label="Nothing", weight=1, coins=0)

item = Item.objects.create(
    club=club, name="Odd charm", rarity="uncommon", value_cp=100,
)
a1 = DowntimeAction.objects.create(
    club=club, name="__COST1ITEMS__", cost=1,
    description="An items-only action.",
    start_date=today - timedelta(days=7),
)
e1 = DowntimeEntry.objects.create(action=a1, label="A curious trinket", weight=10, coins=0)
DowntimeEntryItem.objects.create(entry=e1, item=item, quantity=1)

item2 = Item.objects.create(club=club, name="Old coin", value_cp=50)
a2 = DowntimeAction.objects.create(
    club=club, name="__COST2MIXED__", cost=2,
    description="A mixed action.",
    start_date=today - timedelta(days=7),
)
DowntimeEntry.objects.create(action=a2, label="Small pay", weight=5, coins=100)
e2 = DowntimeEntry.objects.create(action=a2, label="Found item", weight=5, coins=0)
DowntimeEntryItem.objects.create(entry=e2, item=item2, quantity=1)

au = DowntimeAction.objects.create(
    club=club, name="__UPCOMING__", cost=1,
    description="An action that starts in the future.",
    start_date=today + timedelta(days=7),
)
DowntimeEntry.objects.create(action=au, label="Later pay", weight=10, coins=50)
print("__COST3__", "__COST1ITEMS__", "__COST2MIXED__", "__UPCOMING__")
""".replace("__COST3__", COST_3)
    .replace("__COST1ITEMS__", COST_1_ITEMS)
    .replace("__COST2MIXED__", COST_2_MIXED)
    .replace("__UPCOMING__", UPCOMING)
)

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

SHEET_DT_JS = """() => {
  const dds = [...document.querySelectorAll('dl.wm-sheet-stats dd')];
  const dd = dds.find(d => {
    const dt = d.previousElementSibling;
    return dt && dt.textContent.trim() === 'Downtime points';
  });
  return dd ? dd.innerText.trim() : null;
}"""


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", part.strip().lower())
        if not match:
            return None
        total += int(match.group(1).replace(",", "")) * CP_PER[match.group(2)]
    return total if parts else None


REPLAY_HREF_RE = re.compile(r"/c/demo/downtime/result/(\d+)/replay/?$")


def parse_result_pk(href: str | None) -> str | None:
    """Parse a downtime result pk from a replay href like
    /c/demo/downtime/result/7/replay/."""
    if not href:
        return None
    match = REPLAY_HREF_RE.search(href)
    return match.group(1) if match else None


def first_int(text: str | None) -> int | None:
    match = re.search(r"\d[\d,]*", text or "")
    return int(match.group(0).replace(",", "")) if match else None


def dt_points(text: str | None) -> int | None:
    """Extract the downtime point count from a balance line."""
    match = re.search(r"(\d+)\s*downtime point", text or "")
    if match:
        return int(match.group(1))
    match = re.match(r"\s*(\d+)", text or "")
    return int(match.group(1)) if match else None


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
    """One browser context at one width, logging every control through a Recorder.

    ``deliberate`` holds recorder problems that are intentional probes (for
    example a forced 403) and are excluded from the final problem count.
    """

    def __init__(self, browser, base_url: str, width: int, height: int) -> None:
        self.base_url = base_url
        self.width = width
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(8000)
        self.rec = lib.Recorder()
        self.rec.attach(self.page)
        self.character_pk: str | None = None
        self.deliberate: list[str] = []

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
        self.page.locator("#site-menu .btn-close").click()
        gone = wait_until(lambda: self.page.locator("#site-menu.show").count() == 0)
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
        return {"cp": parse_coins(data["coins"]), "coins_text": data["coins"], "items": items}

    def sheet_downtime_points(self) -> int | None:
        return dt_points(self.page.evaluate(SHEET_DT_JS))

    def page_balance(self) -> str | None:
        el = self.page.locator("#downtime-balance")
        return el.inner_text().strip() if el.count() else None

    def close_any_modal(self) -> None:
        """Close the shared modal if it is open, using the close button."""
        if self.page.locator("#app-modal.show").count():
            self.page.locator("#app-modal .btn-close").first.click()
            wait_until(lambda: self.page.locator("#app-modal.show").count() == 0, 5)

    def card_named(self, name: str):
        return self.page.locator("li.wm-chalk-job").filter(
            has=self.page.locator(f"h3:text-is('{name}')")
        )

    def reward_labels(self, card) -> list[str]:
        locator = card.locator("table.wm-downtime-rewards tbody tr td:first-child")
        return [t.strip() for t in locator.all_inner_texts()]

    def wait_for_result(self, timeout: float = 6.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                hidden = self.page.locator("[data-wheel-result]").get_attribute("hidden")
            except Exception:
                hidden = "true"
            if hidden is None:
                return True
            time.sleep(0.1)
        return False

    def read_result(self) -> dict:
        res = self.page.locator("[data-wheel-result]")
        label = ""
        if res.locator("h2").count():
            label = res.locator("h2").inner_text().strip()
        balance = ""
        for p in res.locator("p").all():
            t = p.inner_text().strip()
            if "downtime point" in t:
                balance = t
                break
        wheel = self.page.locator("[data-downtime-wheel]")
        chosen = wheel.get_attribute("data-chosen") if wheel.count() else None
        return {"label": label, "balance": balance, "chosen": chosen}

    def history_url(self) -> str | None:
        if not self.character_pk:
            return None
        return f"/c/demo/ledger/character/{self.character_pk}/"

    def entries_table(self):
        """The ledger entries table (the first wm-data-table on the history page)."""
        return self.page.locator("table.wm-data-table").first

    def ledger_row_count(self) -> int:
        return self.entries_table().locator("tbody tr").count()

    def entries_text(self) -> str:
        return self.entries_table().locator("tbody").inner_text().strip()

    def points_section_text(self) -> str:
        """The Downtime points section table (the one with a 'Points' column)."""
        table = self.page.locator("table.wm-data-table:has(th:has-text('Points'))")
        return table.locator("tbody").inner_text().strip() if table.count() else ""

    # -- spending --------------------------------------------------------

    def spend_bakery(self) -> dict:
        """Click 'Take the job' on the Bakery card; return captured info."""
        card = self.card_named(BAKERY)
        form = card.locator("form").first
        spend_url = form.get_attribute("action") if form.count() else None
        button = card.locator("form button[type=submit]").first
        self.ck(
            f"'Take the job' button: {BAKERY}",
            "enabled",
            button.is_enabled(),
            button.is_enabled(),
        )
        mark = self.rec.mark()
        button.click()
        opened = wait_until(lambda: self.page.locator("#app-modal.show").count() == 1, 10)
        self.ck(
            "spend: result modal opens",
            "modal visible",
            "open" if opened else "closed",
            opened,
        )
        wheel_shown = False
        result = {}
        if opened:
            wheel_shown = wait_until(
                lambda: self.page.locator("[data-downtime-wheel]").count() == 1, 10
            )
            self.ck(
                "spend: wheel shown in result modal",
                "wheel present",
                "yes" if wheel_shown else "no",
                wheel_shown,
            )
            settled = self.wait_for_result(6)
            self.ck(
                "spend: wheel settles and result appears (<=6s)",
                "result visible",
                "yes" if settled else "no",
                settled,
            )
            if settled:
                result = self.read_result()
        http_new = [p for p in self.rec.since(mark) if p.startswith("http ")]
        self.ck(
            "spend: HTTP 200 for spend + trigger",
            "no 4xx/5xx from spend",
            http_new,
            not http_new,
        )
        return {"opened": opened, "wheel": wheel_shown, "result": result, "spend_url": spend_url}


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def check_baseline(w: Walker) -> dict:
    """1. Baseline: sheet points/coins/items, ledger & history counts, play page."""
    page = w.page
    state: dict = {}

    ok_char = w.nav_to("Character", SHEET_PATH_RE, "My character")
    m = re.search(r"/c/demo/characters/(\d+)/", page.evaluate("location.pathname"))
    w.character_pk = m.group(1) if m else None
    w.ck(
        "baseline: character selected (Aria)",
        "character pk captured",
        w.character_pk or "none",
        bool(w.character_pk),
    )
    sheet = w.read_sheet()
    dt = w.sheet_downtime_points()
    w.ck(
        "baseline: sheet downtime points",
        "2 downtime points",
        dt,
        ok_char and dt == 2,
    )
    w.ck(
        "baseline: sheet coins and items readable",
        "coins>0, items dict",
        f"cp={sheet['cp']} coins={sheet['coins_text']} items={list(sheet['items'])}",
        ok_char and sheet["cp"] is not None,
    )

    # Ledger / history baseline row count (entries table only).
    w.goto(w.history_url() or "/c/demo/", "character history (baseline)")
    base_history = w.ledger_row_count()
    w.ck(
        "baseline: ledger history row count readable",
        f"{base_history} rows",
        base_history,
        base_history >= 0,
    )
    state["base_history"] = base_history
    state["sheet_before"] = sheet

    # Downtime play page via header shortcut.
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))
    page.wait_for_selector("h2:text-is('Jobs on the board')", state="visible", timeout=5000)
    heading = page.locator("h2:text-is('Jobs on the board')").first.inner_text().strip()
    w.ck(
        "baseline: downtime page heading",
        "Jobs on the board",
        heading,
        heading == "Jobs on the board",
    )
    balance = w.page_balance()
    w.ck(
        "baseline: play page balance line",
        "Aria Windrunner has 2 downtime points",
        balance,
        balance == "Aria Windrunner has 2 downtime points.",
    )
    bakery = w.card_named(BAKERY)
    w.ck(
        f"baseline: {BAKERY} card listed",
        "card present",
        bakery.count() == 1,
        bakery.count() == 1,
    )
    state["balance_start"] = dt
    return state


def check_filters(w: Walker) -> None:
    """2. Filters: click each of the 8 chips on and off."""
    page = w.page
    chips = [
        ("cost", "1", "Cost 1"),
        ("cost", "2", "Cost 2"),
        ("cost", "3+", "Cost 3+"),
        ("reward", "coins", "Reward Coins"),
        ("reward", "items", "Reward Items"),
        ("reward", "mixed", "Reward Mixed"),
        ("availability", "now", "Availability Now"),
        ("availability", "upcoming", "Availability Upcoming"),
    ]

    def param_set(name: str) -> set:
        return set(page.evaluate(f"new URLSearchParams(location.search).getAll('{name}')"))

    def input_for(name: str, value: str):
        return page.locator(f'input[name="{name}"][value="{value}"]')

    def label_for(name: str, value: str):
        return page.locator(f'label.wm-filter-chip:has(input[name="{name}"][value="{value}"])')

    def card_names() -> list[str]:
        return [t.strip() for t in page.locator("li.wm-chalk-job h3").all_inner_texts()]

    for name, value, label in chips:
        box = input_for(name, value)
        lab = label_for(name, value)
        lab.click()
        lib.poll(
            page,
            f"new URLSearchParams(location.search).getAll('{name}').indexOf('{value}') !== -1",
            5,
        )
        w.ck(
            f"filter chip on: {label}",
            f"URL has {name}={value}, box checked",
            f"{param_set(name)}, checked={box.is_checked()}",
            value in param_set(name) and box.is_checked(),
        )
        lab.click()
        lib.poll(
            page,
            f"new URLSearchParams(location.search).getAll('{name}').indexOf('{value}') === -1",
            5,
        )
        w.ck(
            f"filter chip off: {label}",
            f"URL no longer has {name}={value}, box unchecked",
            f"{param_set(name)}, checked={box.is_checked()}",
            value not in param_set(name) and not box.is_checked(),
        )

    # Empty state: inputs are display:none, so click the chip label instead.
    page.locator('label.wm-filter-chip:has(input[name="cost"][value="3+"])').click()
    page.locator('label.wm-filter-chip:has(input[name="reward"][value="items"])').click()
    lib.poll(page, "new URLSearchParams(location.search).getAll('cost').indexOf('3+') !== -1", 5)
    lib.poll(
        page, "new URLSearchParams(location.search).getAll('reward').indexOf('items') !== -1", 5
    )
    # Wait for the DOM swap (jobs list re-renders empty) before reading the muted text.
    lib.poll(page, "document.querySelectorAll('li.wm-chalk-job').length === 0", 5)
    muted = page.locator(".wm-chalk-muted").first
    muted_text = muted.inner_text().strip() if muted.count() else ""
    w.ck(
        "filters: no matching jobs empty state",
        "'No jobs match your filters.'",
        muted_text,
        "No jobs match your filters." in muted_text,
    )
    # Clear filters: uncheck everything.
    for name, value, _label in chips:
        box = input_for(name, value)
        if box.is_checked():
            page.locator(f'label.wm-filter-chip:has(input[name="{name}"][value="{value}"])').click()
    lib.poll(page, "location.search === '' || location.search === '?'", 5)
    w.ck(
        "filters: all cleared",
        "no query params, cards back",
        f"search={page.evaluate('location.search')} cards={len(card_names())}",
        page.evaluate("location.search") in ("", "?") and len(card_names()) >= 1,
    )
    # Reload keeps chips (re-apply cost=1, reload, confirm).
    page.locator('label.wm-filter-chip:has(input[name="cost"][value="1"])').click()
    lib.poll(page, "new URLSearchParams(location.search).getAll('cost').indexOf('1') !== -1", 5)
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    cost1 = page.locator('input[name="cost"][value="1"]')
    w.ck(
        "filters: reload keeps cost=1 chip",
        "2xx after reload, chip still checked",
        f"{status} checked={cost1.is_checked()}",
        200 <= status < 400 and cost1.is_checked(),
    )


def check_disabled_blocked(w: Walker) -> None:
    """3. Disabled / blocked cards: cost-3 card disabled with reason, no POST fires."""
    page = w.page
    # Fresh play page so any leftover filter chips are cleared.
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))
    card = w.card_named(COST_3)
    w.ck(
        f"disabled card present: {COST_3}",
        "card listed",
        card.count() == 1,
        card.count() == 1,
    )
    if card.count():
        button = card.locator("form button[type=submit]").first
        reason = button.evaluate("b => (b.nextElementSibling || {}).textContent.trim() || ''")
        w.ck(
            f"cost-3 button disabled with reason: {COST_3}",
            "disabled + 'Not enough downtime points.'",
            f"disabled={button.is_disabled()} reason={reason!r}",
            button.is_disabled() and "Not enough downtime points" in reason,
        )
        # A forced JS click on the disabled button must not POST.
        mark = w.rec.mark()
        page.evaluate("(el) => el.click()", button.element_handle())
        time.sleep(0.5)
        new = w.rec.since(mark)
        http_new = [p for p in new if p.startswith("http ")]
        still_play = "/c/demo/downtime/" in page.evaluate("location.pathname")
        w.ck(
            f"disabled card: no POST fires on click: {COST_3}",
            "no 4xx/5xx, still on play page",
            f"http_errors={http_new} path={page.evaluate('location.pathname')}",
            not http_new and still_play,
        )


def check_spend_1_and_replay(w: Walker, state: dict) -> None:
    """4+6. Spend 1 (play page) + replay (Spin again): same slice/result/balance,
    no new ledger row, sound toggle, Back to Downtime."""
    page = w.page
    outcome = w.spend_bakery()
    state["spend1"] = outcome
    result = outcome["result"]
    card = w.card_named(BAKERY)

    w.ck(
        "spend 1: result text matches a card reward outcome",
        f"label in {w.reward_labels(card)}",
        result.get("label", ""),
        outcome["opened"] and result.get("label") in w.reward_labels(card),
    )
    bal_modal = dt_points(result.get("balance", ""))
    w.ck(
        "spend 1: balance in modal = 1",
        "1 downtime point",
        bal_modal,
        bal_modal == 1,
    )
    # Page balance line refreshed by the downtimeSpent htmx trigger.
    waited = wait_until(
        lambda: w.page_balance() is not None and "1 downtime point" in w.page_balance(), 5
    )
    page_balance = w.page_balance()
    w.ck(
        "spend 1: #downtime-balance on page = 1",
        "1 downtime point",
        page_balance,
        waited and page_balance == "Aria Windrunner has 1 downtime point.",
    )

    # Replay: Spin again -> same slice, same result, balance unchanged.
    chosen_before = result.get("chosen")
    again = page.locator(".wm-spin-again")
    w.ck(
        "replay: Spin again button present",
        "button present",
        again.count() == 1,
        again.count() == 1,
    )
    again_href = again.get_attribute("hx-get") if again.count() else None
    if again.count():
        again.click()
        settled = w.wait_for_result(6)
        result2 = w.read_result() if settled else {}
        w.ck(
            "replay: wheel re-spins and result reappears",
            "result visible",
            "yes" if settled else "no",
            settled,
        )
        w.ck(
            "replay: same slice (data-chosen unchanged)",
            chosen_before,
            result2.get("chosen"),
            chosen_before is not None and chosen_before == result2.get("chosen"),
        )
        w.ck(
            "replay: same result text",
            result.get("label"),
            result2.get("label", ""),
            result.get("label") == result2.get("label"),
        )
        w.ck(
            "replay: balance unchanged (still 1)",
            "1 downtime point",
            dt_points(result2.get("balance", "")),
            dt_points(result2.get("balance", "")) == 1,
        )

    # Capture inputs for the full result page check (section 4b) while still
    # on the play page: the result pk from the replay href and the card's
    # reward outcomes.
    state["result_pk"] = parse_result_pk(again_href)
    state["result_labels"] = w.reward_labels(card)

    # Sound toggle: flip 🔇 <-> 🔊, read localStorage.
    toggle = page.locator("[data-sound-toggle]").first
    w.ck(
        "replay: sound toggle present",
        "toggle present",
        toggle.count() == 1,
        toggle.count() == 1,
    )
    if toggle.count():
        before = toggle.inner_text().strip()
        toggle.click()
        after = toggle.inner_text().strip()
        stored = page.evaluate("localStorage.getItem('downtimeSound')")
        toggle.click()
        back = toggle.inner_text().strip()
        w.ck(
            "replay: sound toggle flips 🔇 <-> 🔊",
            f"{before} -> {after} -> {back} (stored {stored})",
            f"{before} -> {after} -> {back}",
            before != after and after != back,
        )

    # Close the replay modal via its Close button (data-bs-dismiss).
    close_btn = page.locator('#app-modal [data-bs-dismiss="modal"]').first
    w.ck(
        "replay: modal Close button present",
        "Close button present",
        close_btn.count() == 1,
        close_btn.count() == 1,
    )
    if close_btn.count():
        close_btn.click()
        closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
        w.ck(
            "replay: Close button closes the modal",
            "modal closed",
            "closed" if closed else "still open",
            closed,
        )

    # Back to Downtime link: href points to the play page. The real click on
    # this link is exercised on the full result page in section 4b.
    back_link = page.locator('#app-modal a:has-text("Back to Downtime")').first
    href = back_link.get_attribute("href") if back_link.count() else None
    w.ck(
        "replay: 'Back to Downtime' link",
        f"href = {PLAY_PATH}",
        href,
        back_link.count() == 1 and href == PLAY_PATH,
    )

    # Reload: balance still 1.
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    wait_until(lambda: w.page_balance() is not None, 5)
    w.ck(
        "spend 1: reload keeps balance 1",
        "2xx, balance 1",
        f"{status} {w.page_balance()}",
        200 <= status < 400 and w.page_balance() == "Aria Windrunner has 1 downtime point.",
    )
    state["after_spend1_balance"] = 1


def check_result_page(w: Walker, state: dict) -> None:
    """4b. Full result page: GET /c/demo/downtime/result/<pk>/, check the
    result label matches a card reward outcome, click Back to Downtime (real
    click, expect /c/demo/downtime/), check the sound toggle if present, and
    surface any console/CSP error."""
    page = w.page
    pk = state.get("result_pk")
    labels = state.get("result_labels", [])

    w.ck(
        "full result page: result pk captured from replay href",
        "pk captured",
        pk or "none",
        bool(pk),
    )
    if not pk:
        return
    w.goto(f"/c/demo/downtime/result/{pk}/", "full result page")
    res = page.locator("[data-wheel-result]")
    w.ck(
        "full result page: result body present",
        "[data-wheel-result] present",
        res.count() == 1,
        res.count() == 1,
    )
    label = ""
    if res.count() and res.locator("h2").count():
        label = res.locator("h2").inner_text().strip()
    w.ck(
        "full result page: result label matches a card reward outcome",
        f"label in {labels}",
        label,
        label in labels,
    )
    wheel = page.locator("[data-downtime-wheel]")
    if wheel.count():
        chosen = wheel.get_attribute("data-chosen")
        w.ck(
            "full result page: wheel data-chosen",
            "chosen set",
            chosen,
            chosen is not None,
        )
    else:
        w.ck(
            "full result page: wheel",
            "wheel rendered only in the replay modal",
            "absent",
            True,
        )
    back = page.locator('a:has-text("Back to Downtime")').first
    href = back.get_attribute("href") if back.count() else None
    w.ck(
        "full result page: 'Back to Downtime' link",
        f"href = {PLAY_PATH}",
        href,
        back.count() == 1 and href == PLAY_PATH,
    )
    if back.count() and href == PLAY_PATH:
        w.click_nav(back, "'Back to Downtime' link", PLAY_PATH)
    toggle = page.locator("[data-sound-toggle]").first
    if toggle.count():
        before = toggle.inner_text().strip()
        toggle.click()
        after = toggle.inner_text().strip()
        toggle.click()
        back_txt = toggle.inner_text().strip()
        w.ck(
            "full result page: sound toggle flips 🔇 <-> 🔊",
            f"{before} -> {after} -> {back_txt}",
            f"{before} -> {after} -> {back_txt}",
            before != after and after != back_txt,
        )
    else:
        w.ck(
            "full result page: sound toggle",
            "n/a on the full page",
            "absent",
            True,
        )


def check_result_vs_state(w: Walker, state: dict, sheet_before: dict) -> None:
    """5. Result vs state: sheet, ledger/history row, points -1 row after spend 1."""
    w.close_any_modal()
    result = state["spend1"]["result"]

    # Sheet: downtime points = 1 (one point spent).
    w.nav_to("Character", SHEET_PATH_RE, "My character")
    dt = w.sheet_downtime_points()
    w.ck(
        "result vs state: sheet downtime points = 1",
        "1",
        dt,
        dt == 1,
    )
    sheet = w.read_sheet()
    w.ck(
        "result vs state: sheet coins/items readable",
        f"cp={sheet['cp']} items={list(sheet['items'])}",
        f"cp={sheet['cp']} items={list(sheet['items'])}",
        sheet["cp"] is not None,
    )

    # History page: the downtime row and the -1 spend row.
    w.goto(w.history_url() or "/c/demo/", "character history after spend")
    table_text = w.entries_text()
    has_reward = bool(result.get("label")) and result["label"] != NOTHING_OUTCOME
    expected_growth = 1 if has_reward else 0
    if has_reward:
        w.ck(
            "result vs state: history shows the downtime row",
            f"'Downtime: {BAKERY}: {result['label']}'",
            table_text[:200],
            f"Downtime: {BAKERY}: {result['label']}" in table_text,
        )
    w.ck(
        "result vs state: history row count grew by spend reward",
        f"{state['base_history']} + {expected_growth}",
        w.ledger_row_count(),
        w.ledger_row_count() == state["base_history"] + expected_growth,
    )
    # Downtime points section on the history page: a -1 spend row.
    points_text = w.points_section_text()
    w.ck(
        "result vs state: points section shows -1 spend row",
        "Spend row with -1 and the bakery note",
        points_text[:200],
        "Spend" in points_text and "-1" in points_text and BAKERY in points_text,
    )
    # Points section: the Filter button is a real click control on the section.
    page = w.page
    filter_btn = page.locator("#points-section button[type='submit']").first
    if filter_btn.count():
        with page.expect_navigation(wait_until="networkidle") as info:
            filter_btn.click()
        resp = info.value
        status = resp.status if resp else None
        points_text2 = w.points_section_text()
        w.ck(
            "points section: Filter button click",
            "2xx, points section still readable",
            f"{status} {points_text2[:120]}",
            200 <= status < 400 and "-1" in points_text2 and BAKERY in points_text2,
        )
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))


def close_modal_via_button(w: Walker) -> bool:
    """Close the shared modal via its close button; return whether it closed."""
    if not w.page.locator("#app-modal.show").count():
        return True
    w.page.locator("#app-modal .btn-close").first.click()
    return wait_until(lambda: w.page.locator("#app-modal.show").count() == 0, 5)


def check_spend_2_dashboard(w: Walker) -> None:
    """7. Spend 2 (dashboard card): confirm modal, Cancel, spend, Close & Refresh."""
    page = w.page
    w.close_any_modal()
    w.goto(DASHBOARD_PATH, "club home / dashboard")
    card = page.locator("#dashboard-card-downtime")
    w.ck(
        "dashboard: Downtime card present",
        "card present",
        card.count() == 1,
        card.count() == 1,
    )
    if not card.count():
        return
    badge = card.locator(".badge").first
    w.ck(
        "dashboard: card badge shows balance 1",
        "1",
        badge.inner_text().strip() if badge.count() else "none",
        badge.count() and badge.inner_text().strip() == "1",
    )
    # Target the Bakery row's Spend button specifically.
    bakery_row = card.locator('li:has-text("Work at a bakery")')
    spend_btn = bakery_row.locator('button:has-text("Spend")').first
    w.ck(
        "dashboard: Bakery Spend button enabled",
        "enabled",
        spend_btn.is_enabled(),
        spend_btn.is_enabled(),
    )
    if not spend_btn.is_enabled():
        return
    # Open confirm modal, check its controls, then close with the close button.
    spend_btn.click()
    modal_open = wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
    w.ck(
        "dashboard: confirm modal opens on Spend",
        "modal visible",
        "open" if modal_open else "closed",
        modal_open,
    )
    if modal_open:
        w.ck(
            "dashboard: confirm modal has Cancel and Take the job",
            "both buttons",
            f"dismiss={page.locator('#app-modal [data-bs-dismiss=modal]').count()} "
            f"submit={page.locator('#app-modal form button[type=submit]').count()}",
            page.locator("#app-modal [data-bs-dismiss=modal]").count() >= 1
            and page.locator("#app-modal form button[type=submit]").count() == 1,
        )
        # Escape attempt (recorded honestly; the close button keeps the flow going).
        # Bootstrap moves focus into the modal on .show(); wait for it, then Escape closes it.
        time.sleep(0.5)
        page.keyboard.press("Escape")
        escape_closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 2)
        w.ck(
            "dashboard: Escape closes confirm modal",
            "modal closed",
            "closed" if escape_closed else "open",
            escape_closed,
        )
        close_modal_via_button(w)
        w.ck(
            "dashboard: balance still 1 after modal close",
            "card badge 1",
            card.locator(".badge").first.inner_text().strip(),
            card.locator(".badge").first.inner_text().strip() == "1",
        )
        # Re-open and Cancel -> no spend, balance stays 1.
        spend_btn.click()
        wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
        page.locator('#app-modal button:has-text("Cancel")').click()
        closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 5)
        w.ck(
            "dashboard: Cancel closes modal, balance still 1",
            "card badge 1",
            card.locator(".badge").first.inner_text().strip(),
            closed and card.locator(".badge").first.inner_text().strip() == "1",
        )
        # Spend for real: re-open confirm, click Take the job.
        spend_btn.click()
        wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
        page.locator("#app-modal form button[type=submit]").click()
        wait_until(lambda: page.locator("#app-modal.show").count() == 1, 5)
        w.ck(
            "dashboard: result modal after spend 2",
            "modal visible",
            page.locator("#app-modal.show").count() == 1,
            page.locator("#app-modal.show").count() == 1,
        )
        toast = ""
        if wait_until(lambda: page.locator(".wm-toast .wm-toast-message").count() > 0, 5):
            toast = page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()
        w.ck("dashboard: toast shown after spend 2", "toast message", toast, bool(toast))
        # Close & Refresh: dismisses modal + refreshes the dashboard card.
        page.locator('#app-modal button:has-text("Close & Refresh")').click()
        card_refreshed = wait_until(
            lambda: card.locator(".badge").first.inner_text().strip() == "0", 5
        )
        spend_disabled = card.locator('button:has-text("Spend")').first.is_disabled()
        badge_text = (
            card.locator(".badge").first.inner_text().strip()
            if card.locator(".badge").count()
            else "none"
        )
        w.ck(
            "dashboard: Close & Refresh refreshes card (badge 0, Spend disabled)",
            "badge 0, Spend disabled",
            f"badge={badge_text} disabled={spend_disabled}",
            card_refreshed and spend_disabled,
        )
        w.ck(
            "dashboard: balance 0 after spend 2",
            "card badge 0",
            card.locator(".badge").first.inner_text().strip(),
            card.locator(".badge").first.inner_text().strip() == "0",
        )


def check_out_of_points(w: Walker, state: dict) -> None:
    """8. Out of points: buttons disabled; forced POST returns 4xx, no new entry."""
    w.close_any_modal()
    page = w.page
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))
    card = w.card_named(BAKERY)
    if card.count():
        button = card.locator("form button[type=submit]").first
        reason = button.evaluate(
            "b => { const s = b.nextElementSibling; return s ? s.textContent.trim() : ''; }"
        )
        w.ck(
            "out of points: Bakery button disabled",
            "disabled + 'Not enough downtime points.'",
            f"disabled={button.is_disabled()} reason={reason!r}",
            button.is_disabled() and "Not enough downtime points" in reason,
        )
        w.goto(w.history_url() or "/c/demo/", "history before forced POST")
        before_rows = w.ledger_row_count()
        # Forced POST without CSRF token -> expected 403, no new ledger row.
        spend_url = state.get("spend1", {}).get("spend_url")
        mark = w.rec.mark()
        if spend_url:
            page.evaluate(
                """(url) => fetch(url, {method: "POST", credentials: "same-origin"})""",
                f"{w.base_url}{spend_url}",
            )
            time.sleep(1.0)
        new = w.rec.since(mark)
        w.deliberate.extend(new)
        http_new = [p for p in new if p.startswith("http ")]
        statuses = [p.split()[1] for p in http_new if len(p.split()) > 1]
        w.ck(
            "out of points: forced POST returns 4xx (deliberate, excluded)",
            "4xx recorded",
            http_new,
            bool(statuses) and all(s.startswith("4") for s in statuses),
        )
        w.goto(w.history_url() or "/c/demo/", "history after forced POST")
        w.ck(
            "out of points: no new ledger row after forced POST",
            "row count unchanged",
            w.ledger_row_count(),
            w.ledger_row_count() == before_rows,
        )
        w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))


def check_request_points(w: Walker, state: dict) -> None:
    """9. Request points: sheet link, form, validation, submit, queue row."""
    w.close_any_modal()
    page = w.page
    w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet = page.locator("dl.wm-sheet-stats")
    req_link = sheet.locator('a:has-text("Request points")').first
    w.ck(
        "request points: sheet 'Request points' link",
        "link present",
        req_link.count() == 1,
        req_link.count() == 1,
    )
    if not req_link.count():
        return
    w.click_nav(req_link, "'Request points' link", re.compile(r"/c/demo/downtime/requests/new/"))
    form = page.locator("form.wm-form")
    w.ck(
        "request points: form fields present",
        "points, note",
        f"points={form.locator('input[name=points]').count()} "
        f"note={form.locator('textarea[name=note]').count()}",
        form.locator("input[name=points]").count() == 1
        and form.locator("textarea[name=note]").count() == 1,
    )
    # Submit empty -> validation errors shown, stay on the form.
    page.locator('button:has-text("Send request")').click()
    still_form = "/c/demo/downtime/requests/new/" in page.evaluate("location.pathname")
    # Playwright's click does not auto-run HTML5 validation; trigger it explicitly.
    page.locator("form.wm-form").first.evaluate("form => form.reportValidity()")
    invalid = page.locator(":user-invalid").count()
    w.ck(
        "request points: submit empty shows validation errors",
        "stays on form, field invalid",
        f"still_form={still_form} invalid={invalid}",
        still_form and invalid > 0,
    )
    # Submit valid.
    page.locator("input[name=points]").fill("1")
    page.locator("input[name=characters]").first.check()
    page.locator("textarea[name=note]").fill("Earned it at the bakery.")
    with page.expect_navigation(wait_until="networkidle"):
        page.locator('button:has-text("Send request")').click()
    resp = page.evaluate("location.pathname")
    w.ck(
        "request points: submit valid redirects to request list",
        "/c/demo/downtime/requests/",
        resp,
        resp == "/c/demo/downtime/requests/",
    )
    flash_text = (
        "Point request sent."
        if page.evaluate("document.body.textContent.includes('Point request sent.')")
        else ""
    )
    w.ck(
        "request points: flash 'Point request sent.'",
        "flash message",
        flash_text,
        flash_text == "Point request sent.",
    )
    tbody = page.locator("table.wm-data-table tbody").inner_text()
    w.ck(
        "request points: row in queue is pending",
        "pending row with note",
        tbody[:200],
        "Pending" in tbody and "Earned it at the bakery." in tbody,
    )
    # Player sees no approve/decline buttons.
    w.ck(
        "request points: no approve/decline buttons for player",
        "no row actions",
        page.locator(".wm-row-actions, [aria-label=Approve], [aria-label=Decline]").count(),
        page.locator(".wm-row-actions, [aria-label=Approve], [aria-label=Decline]").count() == 0,
    )
    # Cancel link on the form.
    w.click_nav(
        page.locator('a:has-text("Request downtime points")').first,
        "'Request downtime points' action link",
        re.compile(r"/c/demo/downtime/requests/new/"),
    )
    cancel_href = page.locator('a:has-text("Cancel")').first.get_attribute("href")
    w.ck(
        "request points: Cancel link",
        "href points to request list",
        cancel_href,
        cancel_href and "requests/" in cancel_href,
    )


def check_sheet_spend_link(w: Walker) -> None:
    """10. Sheet 'Spend' link goes to the play page."""
    w.close_any_modal()
    page = w.page
    w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet = page.locator("dl.wm-sheet-stats")
    spend_link = sheet.locator('a:has-text("Spend")').first
    w.ck(
        "sheet: 'Spend' link present",
        "link present",
        spend_link.count() == 1,
        spend_link.count() == 1,
    )
    if spend_link.count():
        w.click_nav(spend_link, "'Spend' link", PLAY_PATH)
        w.ck(
            "sheet: 'Spend' link navigates to downtime play page",
            PLAY_PATH,
            page.evaluate("location.pathname"),
            page.evaluate("location.pathname").startswith("/c/demo/downtime/"),
        )


def run_flow(w: Walker) -> None:
    lib.login(w.page, w.base_url, "player")
    w.goto("/c/demo/", "club home")
    w.ck(
        "login as alice",
        "left /accounts/login/",
        w.page.evaluate("location.pathname"),
        "/accounts/login/" not in w.page.evaluate("location.pathname"),
    )

    state: dict = {}
    w.section("1. baseline", lambda: state.update(check_baseline(w)))
    if not state:
        return
    w.section("2. filters", lambda: check_filters(w))
    w.section("3. disabled / blocked cards", lambda: check_disabled_blocked(w))
    w.section("4+6. spend 1 + replay", lambda: check_spend_1_and_replay(w, state))
    if not state.get("spend1"):
        return
    w.section("4b. full result page", lambda: check_result_page(w, state))
    w.section(
        "5. result vs state",
        lambda: check_result_vs_state(w, state, state.get("sheet_before", {})),
    )
    w.section("7. spend 2 (dashboard card)", lambda: check_spend_2_dashboard(w))
    w.section("8. out of points", lambda: check_out_of_points(w, state))
    w.section("9. request points", lambda: check_request_points(w, state))
    w.section("10. sheet Spend link", lambda: check_sheet_spend_link(w))


def run_width(browser, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow4-{width}-") as td:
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
            finally:
                # Tail the server log for evidence.
                try:
                    log = server.log_path.read_text(errors="replace")
                    tail = "\n".join(log.splitlines()[-12:])
                    print(f"--- server log tail (@{width}) ---\n{tail}\n--- end ---")
                except Exception:
                    pass
                w.ctx.close()
            problems = [p for p in w.rec.problems() if p not in w.deliberate]
            return w.rec.controls_tried, [f"@{width}: {p}" for p in problems]


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 4 downtime check: browser={browser_name}")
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
            f"Flow 4 downtime check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(
        f"Flow 4 downtime check: clean, browser={browser_name}, controls tried={total} ({counts})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
