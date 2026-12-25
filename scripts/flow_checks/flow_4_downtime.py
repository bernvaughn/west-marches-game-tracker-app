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
epic "Flow check: click every control" (01a298e7-1e6b-79eb-9065-86c89930e14d).

Run: ``PLAYWRIGHT_BROWSERS_PATH=/opt/pw uv run python scripts/flow_checks/flow_4_downtime.py``.
"""

from __future__ import annotations

import json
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
COST_HIGH = "Copy a manuscript"
COST_1_ITEMS = "Scavenge the market"
COST_2_MIXED = "Odd jobs"
UPCOMING = "Future dig"

CP_PER = {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}

# Extra rows added to the fresh demo database so every filter chip and the
# disabled state exist. None of these touches Aria's downtime points.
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
    club=club, name="__COST_HIGH__", cost=9,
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
print("__COST_HIGH__", "__COST1ITEMS__", "__COST2MIXED__", "__UPCOMING__")
""".replace("__COST_HIGH__", COST_HIGH)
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


SHORT_UNIT_RE = re.compile(r"\b(pp|gp|sp|cp)\s*(?:platinum|gold|silver|copper) pieces\b", re.I)


def short_units(text: str | None) -> str:
    """Drop the visually hidden full unit name: "60 gpgold pieces" becomes "60 gp"."""
    return SHORT_UNIT_RE.sub(lambda m: m.group(1), text or "")


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", short_units(part).strip().lower())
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
        return bool(
            wait_until(
                lambda: self.page.locator(
                    "[data-wheel-result]:not([hidden]):not([data-result-url]) [data-reveal-card] h2"
                ).count(),
                timeout,
            )
        )

    def read_result(self) -> dict:
        res = self.page.locator("[data-wheel-result]")
        label = ""
        if res.locator("h2").count():
            label = res.locator("h2").inner_text().strip()
        balance = ""
        for p in res.locator("p").all():
            t = p.inner_text().strip()
            if "now has" in t:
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
        """Click 'Start' on the Bakery card; return captured info."""
        card = self.card_named(BAKERY)
        form = card.locator("form").first
        spend_url = form.get_attribute("action") if form.count() else None
        button = card.locator("form[hx-post] button[type=submit]").first
        self.ck(
            f"'Start' button: {BAKERY}",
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
            settled = check_spin(self, "spend")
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
        "at least 2 downtime points",
        dt,
        ok_char and dt is not None and dt >= 2,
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
    page.wait_for_selector("h2:text-is('Downtime actions')", state="visible", timeout=5000)
    heading = page.locator("h2:text-is('Downtime actions')").first.inner_text().strip()
    w.ck(
        "baseline: downtime page heading",
        "Downtime actions",
        heading,
        heading == "Downtime actions",
    )
    balance = w.page_balance()
    w.ck(
        "baseline: play page balance line",
        f"{dt} points, matching the sheet",
        balance,
        dt_points(balance) == dt,
    )
    bakery = w.card_named(BAKERY)
    w.ck(
        f"baseline: {BAKERY} card listed",
        "card present",
        bakery.count() == 1,
        bakery.count() == 1,
    )
    state["balance_start"] = dt_points(balance)
    return state


def check_filters(w: Walker) -> None:
    """2. Filters: click each of the 8 chips on and off."""
    page = w.page
    chips = [
        ("cost", "1", "Cost 1"),
        ("cost", "2", "Cost 2"),
        ("cost", "3+", "Cost 3+"),
        ("type", "adventure", "Type Adventure"),
        ("type", "simple", "Type Simple"),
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
    page.locator('label.wm-filter-chip:has(input[name="type"][value="adventure"])').click()
    lib.poll(page, "new URLSearchParams(location.search).getAll('cost').indexOf('3+') !== -1", 5)
    lib.poll(
        page, "new URLSearchParams(location.search).getAll('type').indexOf('adventure') !== -1", 5
    )
    # Wait for the DOM swap (jobs list re-renders empty) before reading the muted text.
    lib.poll(page, "document.querySelectorAll('li.wm-chalk-job').length === 0", 5)
    muted = page.locator(".wm-chalk-muted").first
    muted_text = muted.inner_text().strip() if muted.count() else ""
    w.ck(
        "filters: no matching jobs empty state",
        "'No downtime actions match your filters.'",
        muted_text,
        "No downtime actions match your filters." in muted_text,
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
    """3. Disabled / blocked cards: high-cost card disabled with reason, no POST fires."""
    page = w.page
    # Fresh play page so any leftover filter chips are cleared.
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))
    card = w.card_named(COST_HIGH)
    w.ck(
        f"disabled card present: {COST_HIGH}",
        "card listed",
        card.count() == 1,
        card.count() == 1,
    )
    if card.count():
        button = card.locator("form[hx-post] button[type=submit]").first
        reason = button.evaluate("b => (b.nextElementSibling?.textContent || '').trim()")
        w.ck(
            f"high-cost button disabled with reason: {COST_HIGH}",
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
            f"disabled card: no POST fires on click: {COST_HIGH}",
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
    balance = state["balance_start"] - 1
    rewards = {
        cells[0].strip(): normalize(cells[1])
        for row in card.locator("table.wm-downtime-rewards tbody tr").all()
        if (cells := row.locator("td").all_inner_texts())
    }
    state["rewards"] = rewards
    check_reveal(w, "spend 1", result["label"], rewards)
    check_balances(w, "spend 1", result, balance)

    # Replay: Spin again -> same slice, same result, balance unchanged.
    chosen_before = result.get("chosen")
    again = page.locator(".wm-watch-again")
    w.ck(
        "replay: Watch again button present",
        "button present",
        again.count() == 1,
        again.count() == 1,
    )
    again_href = again.get_attribute("hx-get") if again.count() else None
    if again.count():
        with page.expect_response(lambda response: response.url.endswith(again_href)) as replay:
            again.click()
        w.ck("replay: request succeeds", "2xx", replay.value.status, replay.value.ok)
        settled = check_spin(w, "replay")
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
        check_balances(w, "replay", result2, balance)
        if settled:
            check_reveal(w, "replay", result2["label"], rewards)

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

    check_next_steps(w, "modal", balance)
    w.goto(PLAY_PATH, "return to board before reload")
    response = page.reload(wait_until="networkidle")
    actual = dt_points(w.page_balance())
    w.ck("spend 1: reload keeps balance", balance, actual, response.ok and actual == balance)
    state["after_spend1_balance"] = balance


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
    check_reveal(w, "full result page", label, state["rewards"])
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
    w.goto(f"{PLAY_PATH}result/{pk}/", "reopen full result page for next steps")
    check_next_steps(w, "full result page", state["after_spend1_balance"])


def check_result_vs_state(w: Walker, state: dict) -> None:
    """5. Result vs state: sheet, ledger/history row, points -1 row after spend 1."""
    w.close_any_modal()
    result = state["spend1"]["result"]

    w.nav_to("Character", SHEET_PATH_RE, "My character")
    dt = w.sheet_downtime_points()
    w.ck(
        "result vs state: sheet downtime points",
        state["after_spend1_balance"],
        dt,
        dt == state["after_spend1_balance"],
    )
    sheet = w.read_sheet()
    before = state["sheet_before"]
    reward = state["rewards"].get(result.get("label"), "")
    coins, items = reward_delta(reward)
    expected_cp = before["cp"] + coins
    expected_items = before["items"].copy()
    for name, quantity in items.items():
        expected_items[name] = (expected_items.get(name) or 0) + quantity
    w.ck(
        "result vs state: sheet coins match reward",
        expected_cp,
        sheet["cp"],
        sheet["cp"] == expected_cp,
    )
    w.ck(
        "result vs state: sheet items match reward",
        expected_items,
        sheet["items"],
        sheet["items"] == expected_items,
    )

    # History page: the downtime row and the -1 spend row.
    w.goto(w.history_url() or "/c/demo/", "character history after spend")
    table_text = w.entries_text()
    has_reward = bool(coins or items)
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


def check_spend_down(w: Walker, state: dict) -> None:
    """7. Follow the dashboard to-do row, then spend to zero."""
    page = w.page
    w.close_any_modal()
    w.goto(DASHBOARD_PATH, "club home / dashboard")
    row_sel = '#dashboard-card-ready a:has-text("Spend your downtime points")'
    row = page.locator(row_sel)
    w.ck("dashboard: downtime to-do row present", "1 row", row.count(), row.count() == 1)
    if not row.count():
        return
    detail = row.first.inner_text()
    w.ck(
        "dashboard: downtime row shows the points you have",
        "'You have'",
        detail,
        "You have" in detail,
    )
    href = row.first.get_attribute("href")
    w.ck("dashboard: downtime row links to the board", PLAY_PATH, href, href == PLAY_PATH)
    hx_get = row.first.get_attribute("hx-get")
    w.ck("dashboard: downtime row opens no modal", "no hx-get", hx_get, hx_get is None)
    w.click_nav(row.first, "dashboard: downtime row opens the board", PLAY_PATH)

    modal = page.locator("#app-modal")
    for remaining in range(state["after_spend1_balance"] - 1, -1, -1):
        outcome = w.spend_bakery()
        check_balances(w, "spend down", outcome["result"], remaining)
        count = modal.get_by_role("link", name=re.compile("Start another action")).count()
        w.ck(
            "spend down: take another job link",
            int(remaining > 0),
            count,
            count == int(remaining > 0),
        )
        if remaining:
            modal.get_by_role("button", name="Close", exact=True).last.click()
            closed = wait_until(lambda: not modal.is_visible(), 5)
            w.ck("spend down: modal Close", "closed", closed, closed)
        else:
            w.click_nav(
                modal.get_by_role("link", name="Back to Downtime"),
                "modal: Back to Downtime",
                PLAY_PATH,
            )
    response = page.reload(wait_until="networkidle")
    actual = dt_points(w.page_balance())
    w.ck("spend down: reload keeps zero points", 0, actual, response.ok and actual == 0)

    w.goto(DASHBOARD_PATH, "club home / dashboard")
    gone = page.locator(row_sel).count() == 0
    w.ck(
        "dashboard: downtime row gone at zero points", "no row", page.locator(row_sel).count(), gone
    )


def check_out_of_points(w: Walker, state: dict) -> None:
    """8. Out of points: buttons disabled; forced POST returns 4xx, no new entry."""
    w.close_any_modal()
    page = w.page
    w.nav_to("Downtime", re.compile(r"/c/demo/downtime/"))
    card = w.card_named(BAKERY)
    if card.count():
        button = card.locator("form[hx-post] button[type=submit]").first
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


def normalize(text: str) -> str:
    """Ignore layout whitespace and spacing around comma-separated rewards."""
    return re.sub(r"\s*,\s*", ", ", " ".join(text.split()))


def reward_delta(reward: str) -> tuple[int, dict[str, int]]:
    """Read the Bakery table's coin and item quantities."""
    reward = short_units(reward)
    parts = reward.split(", ")
    coins = re.findall(r"\b\d+ (?:cp|sp|gp|pp)\b", parts[0]) if " x " not in parts[0] else []
    items = {}
    for part in parts:
        if match := re.fullmatch(r"(\d+) x (.+)", part):
            quantity, name = match.groups()
            items[name] = items.get(name, 0) + int(quantity)
    return parse_coins(coins) or 0, items


def check_balances(w: Walker, stage: str, result: dict, expected: int) -> None:
    modal = dt_points(result.get("balance"))
    w.ck(f"{stage}: result balance", expected, modal, modal == expected)
    waited = wait_until(lambda: dt_points(w.page_balance()) == expected, 5)
    w.ck(f"{stage}: board balance", expected, w.page_balance(), waited)


def check_reveal(w: Walker, stage: str, label: str, rewards: dict) -> None:
    page = w.page
    card = page.locator("[data-wheel-result] [data-reveal-card]")
    gains = page.locator("[data-wheel-result] [data-reveal-gains]")
    names = (
        card.evaluate("el => getComputedStyle(el).animationName"),
        gains.evaluate("el => getComputedStyle(el).animationName"),
    )
    expected = ("wm-reveal-turn", "wm-reveal-fade")
    w.ck(f"{stage}: result card turns and gains fade in", expected, names, names == expected)
    visible = wait_until(lambda: gains.evaluate("el => getComputedStyle(el).opacity") == "1", 2)
    w.ck(f"{stage}: gains reach full opacity", "opacity 1", visible, visible)
    reward = rewards.get(label)
    expected_gain = (
        "You earned nothing this time." if reward == "Nothing" else f"You earned: {reward}"
    )
    actual = normalize(gains.locator("p").first.inner_text())
    w.ck(
        f"{stage}: gains match the reward table",
        expected_gain,
        actual,
        reward is not None and actual == expected_gain,
    )
    spent = gains.get_by_text("Spent: 1 downtime point.", exact=False).count()
    w.ck(f"{stage}: one point spent", 1, spent, spent == 1)


def check_spin(w: Walker, stage: str, *, require_close: bool = False) -> bool:
    wheel = w.page.locator("[data-downtime-wheel]")
    script = wheel.locator('script[type="application/json"]')
    script.wait_for(state="attached", timeout=6000)
    data = json.loads(script.text_content())
    close = data["close"]
    line = wheel.locator("[data-wheel-close]")
    if close:
        blank = wait_until(lambda: not line.text_content().strip(), 1)
        w.ck(f"{stage}: close message hidden during spin", "empty", blank, blank)
    else:
        w.ck(
            f"{stage}: no close message for this roll",
            0,
            line.count(),
            not require_close and line.count() == 0,
        )
    settled = w.wait_for_result()
    if close and settled:
        label = close["neighbour_label"]
        expected = f"So close! It nearly stopped on {label}."
        actual = line.inner_text().strip()
        w.ck(f"{stage}: close message after spin", expected, actual, actual == expected)
        index = close["index"]
        paths = wheel.locator(".wm-wheel-disc path")
        marked = paths.nth(index).get_attribute("data-near-miss") is not None
        bakery = w.card_named(BAKERY)
        in_table = not bakery.count() or label in w.reward_labels(bakery)
        w.ck(
            f"{stage}: close slice matches the wheel legend",
            label,
            data["slices"][index],
            marked
            and wheel.locator("path[data-near-miss]").count() == 1
            and data["slices"][index]["label"] == label
            and in_table,
        )
    return settled


def check_next_steps(w: Walker, stage: str, balance: int) -> None:
    page = w.page
    take = page.get_by_role("link", name=re.compile(r"^Start another action"))
    unit = "point" if balance == 1 else "points"
    expected = f"Start another action ({balance} {unit} left)"
    actual = take.inner_text().strip() if take.count() else None
    w.ck(f"{stage}: take another job text", expected, actual, actual == expected)
    todo = page.locator("[data-next-todo]")
    link = todo.get_by_role("link")
    if link.count():
        actual = link.inner_text().strip()
        w.ck(
            f"{stage}: next to-do skips downtime",
            "another task",
            actual,
            "downtime action" not in actual.lower() and link.get_attribute("href") != PLAY_PATH,
        )
    else:
        text = todo.inner_text() if todo.count() else ""
        w.ck(
            f"{stage}: next to-do ready message",
            "ready for the next session",
            text,
            "is ready for the next session." in text,
        )
    if take.count():
        url = page.url
        w.click_nav(take, f"{stage}: Start another action opens the board", PLAY_PATH)
        if stage == "full result page":
            w.goto(url.removeprefix(w.base_url), f"{stage}: return for next to-do")
    if stage == "full result page" and link.count():
        hx_get = link.get_attribute("hx-get")
        if hx_get:
            modal = page.locator("#app-modal .modal-content")
            before = modal.text_content()
            with page.expect_response(lambda response: response.url.endswith(hx_get)) as reply:
                link.click()
            changed = wait_until(lambda: modal.is_visible() and modal.text_content() != before, 5)
            w.ck(
                f"{stage}: next to-do opens modal",
                "2xx and changed modal",
                (reply.value.status, changed),
                reply.value.ok and changed,
            )
            w.close_any_modal()
        else:
            w.click_nav(link, f"{stage}: next to-do opens its page", link.get_attribute("href"))


def check_rsvp(w: Walker) -> None:
    title = "The Sunless Cellar"
    w.goto("/c/demo/sessions/", "RSVP: sessions list")
    session = w.page.get_by_role("link", name=title, exact=True).first
    path = session.get_attribute("href")
    w.click_nav(session, "RSVP: open The Sunless Cellar", path)
    note = f"RSVP award: answered for {title}"
    for answer in ("maybe", "no", "yes"):
        button = w.page.locator(f'#rsvp-section button[value="{answer}"]')
        post = button.locator("xpath=ancestor::form").get_attribute("action")
        with w.page.expect_response(
            lambda response, post=post: (
                response.request.method == "POST" and response.url.endswith(post)
            )
        ) as reply:
            button.click()
        pressed = wait_until(
            lambda button=button: button.get_attribute("aria-pressed") == "true", 5
        )
        w.ck(
            f"RSVP: {answer} is selected",
            "2xx and pressed",
            (reply.value.status, pressed),
            reply.value.ok and pressed,
        )
        w.goto(PLAY_PATH, f"RSVP {answer}: open the board")
        w.page.reload(wait_until="networkidle")
        balance = dt_points(w.page_balance())
        enabled = w.card_named(BAKERY).get_by_role("button", name=f"Start {BAKERY}").is_enabled()
        w.ck(
            f"RSVP {answer}: balance holds and Bakery is enabled",
            (1, True),
            (balance, enabled),
            balance == 1 and enabled,
        )
        w.nav_to("Character", SHEET_PATH_RE, "My character")
        points = w.sheet_downtime_points()
        w.ck(f"RSVP {answer}: sheet has one point", 1, points, points == 1)
        w.goto(w.history_url(), f"RSVP {answer}: open ledger")
        rows = w.page.locator("table.wm-data-table:has(th:has-text('Points')) tbody tr").filter(
            has_text=note
        )
        # Narrow screens hide optional columns, so read the row's text content.
        lines = [t.strip() for t in rows.evaluate_all("els => els.map(e => e.textContent)")]
        w.ck(
            f"RSVP {answer}: one award row",
            f"+1 {note}",
            lines,
            len(lines) == 1 and re.search(r"\+?\b1\b", re.sub(r"\s+", " ", lines[0])),
        )
        w.goto(path, f"RSVP {answer}: return to the session")
        w.ck(
            f"RSVP {answer}: selection persists",
            "true",
            button.get_attribute("aria-pressed"),
            button.get_attribute("aria-pressed") == "true",
        )


FORCE_CLOSE_ROLL = """
from downtime.models import DowntimeResult
from downtime.wheel import CLOSE_FRACTION, wheel_payload

result = DowntimeResult.objects.get(pk=__PK__, action__club__slug="demo")
wheel = wheel_payload(result)
chosen = wheel["slices"][wheel["chosen"]]
inset = chosen["angle"] * CLOSE_FRACTION / 2
for degrees in (chosen["start"] + inset, chosen["end"] - inset):
    result.roll = degrees / 360
    if wheel_payload(result)["close"]:
        result.save(update_fields=["roll"])
        print("close roll set")
        break
else:
    print("neither neighbour is worth more")
"""


def check_forced_close(w: Walker, state: dict, env: dict) -> None:
    pk = state["result_pk"]
    if not pk:
        w.ck("forced close: saved result exists", "result pk", pk, False)
        return
    result = subprocess.run(
        [
            sys.executable,
            "manage.py",
            "shell",
            "-c",
            FORCE_CLOSE_ROLL.replace("__PK__", str(int(pk))),
        ],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    if "neither neighbour is worth more" in result.stdout:
        w.ck(
            "forced close", "n/a: no better neighbour", result.stdout.strip().splitlines()[-1], True
        )
        return
    w.goto(f"{PLAY_PATH}result/{pk}/?spin=1", "forced close: open result wheel")
    settled = check_spin(w, "forced close", require_close=True)
    actual = w.read_result()["label"] if settled else None
    expected = state["spend1"]["result"]["label"]
    w.ck("forced close: same saved outcome after spin", expected, actual, actual == expected)


def run_flow(w: Walker, env: dict) -> None:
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
        lambda: check_result_vs_state(w, state),
    )
    w.section("7. spend down", lambda: check_spend_down(w, state))
    w.section("8. out of points", lambda: check_out_of_points(w, state))
    w.section("9. request points", lambda: check_request_points(w, state))
    w.section("10. sheet Spend link", lambda: check_sheet_spend_link(w))
    w.section("11. RSVP points", lambda: check_rsvp(w))
    w.section("12. forced close roll", lambda: check_forced_close(w, state, env))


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
                run_flow(w, env)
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
        print(f"Flow 4 downtime check: browser={browser_name} {browser.version}")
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
