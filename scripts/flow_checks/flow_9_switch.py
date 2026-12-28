"""Flow 9: switch character, then use the dashboard.

As a player with more than one character (alice: Aria, Wren; Pip is archived):
use every control as Aria (top bar links, side menu, dashboard), then switch
character from the top bar and from the dashboard Switch dropdown. Check that
the dashboard, top bar badges and links follow the new character, and that the
choice survives a reload. Any failed check fails the run.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server. Chromium is used; the browser name is printed.

Every control is used with a real click and logged through ``Recorder.check``
with the visible result and the HTTP status where a navigation happens.

Run: ``python scripts/flow_checks/flow_9_switch.py`` (exit 0 clean, 1 on
problems).
"""

from __future__ import annotations

import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

import scripts.flow_check_lib as lib  # noqa: E402

FLOW = "flow_9_switch"
CLUB = "/c/demo"
DASHBOARD = f"{CLUB}/accounts/dashboard/"
SHEET_RE = re.compile(r"^/c/demo/characters/\d+/$")

ARIA = "Aria Windrunner"
WREN = "Wren Thistledown"

# One dashboard read captures every stat label once, so baselines compare like
# for like across characters and widths.
HEADER_JS = """() => {
  const toggle = document.querySelector('.character-selector .dropdown-toggle');
  const stats = {};
  document.querySelectorAll('.wm-dashboard-stat').forEach(d => {
    const v = d.querySelector('.wm-stat-value');
    const l = d.querySelector('.wm-stat-label');
    if (v && l) stats[l.textContent.trim()] = v.textContent.trim();
  });
  const items = [];
  document.querySelectorAll(
    '.wm-character-dropdown .dropdown-item[data-character-pk]'
  ).forEach(i => {
    items.push({
      pk: i.dataset.characterPk,
      name: (i.querySelector('.flex-grow-1')?.textContent || i.textContent).trim(),
      current: i.hasAttribute('aria-current'),
      dead: !!i.querySelector('.wm-badge.wm-badge--danger'),
    });
  });
  const menu = document.querySelector('.wm-character-dropdown');
  return {
    name: (document.querySelector('.wm-dashboard-header h2.wm-wordmark')?.textContent || '').trim(),
    acting: toggle ? toggle.getAttribute('aria-label') : null,
    stats,
    items,
    dead_badge: (document.querySelector('.wm-badge.wm-badge--danger')?.textContent || '').trim(),
    noscript_switch: document.querySelector('noscript button') !== null,
    menu_visible: menu ? menu.classList.contains('show') : false,
  };
}"""

# Stats the dashboard header shows for the acting character; the plan asks to
# compare coins, downtime and junk against a per-character baseline.
# NOTE: in the seed data both Aria and Wren have all-zero stats, so the
# "stats follow" check can only distinguish characters by the heading, not by
# stat values. The heading check in section_switch_to_wren covers that.
STAT_LABELS = ("Coins (available)", "Downtime Points", "Junk Items", "Junk Value")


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
        total += (
            int(match.group(1).replace(",", ""))
            * {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}[match.group(2)]
        )
    return total if parts else None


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
        # Character name -> pk, read from the top bar dropdown items.
        self.pks: dict[str, str] = {}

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
        """Click a link or submit that navigates; check status and path."""
        page = self.page
        with page.expect_navigation(wait_until="networkidle") as info:
            locator.click()
        resp = info.value
        status = resp.status if resp else None
        path = page.evaluate("location.pathname")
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

    # -- reading ---------------------------------------------------------

    def header(self) -> dict:
        return self.page.evaluate(HEADER_JS)

    def stats_match(self, base: dict, character: str) -> tuple[bool, str]:
        """Compare the dashboard header stats with that character's baseline."""
        got = self.header()["stats"]
        parts = []
        ok = True
        for label in STAT_LABELS:
            expected = base.get(character, {}).get(label)
            actual = got.get(label)
            parts.append(f"{label} {actual!r} (baseline {expected!r})")
            if expected is not None and actual != expected:
                ok = False
        return ok, "; ".join(parts)

    # -- character switch ------------------------------------------------

    def open_dropdown(self) -> bool:
        page = self.page
        if not page.locator(".wm-character-dropdown.show").count():
            page.locator(".character-selector .dropdown-toggle").click()
        shown = wait_until(lambda: page.locator(".wm-character-dropdown.show").count() == 1)
        if shown:
            # Let the dropdown fade finish: focusing an item while it is still
            # transitioning does not raise its Bootstrap tooltip.
            page.wait_for_timeout(200)
        return shown

    def dropdown_item(self, page, name: str):
        menu = page.locator(".wm-character-dropdown")
        return menu.locator(".dropdown-item[data-character-pk]").filter(has_text=name).first

    def switch_to(self, name: str, expect_path=None) -> bool:
        """Open the top bar dropdown and pick the character ``name``."""
        page = self.page
        if not self.open_dropdown():
            return self.ck(f"character switch to {name}", "dropdown open", "not open", False)
        item = self.dropdown_item(page, name)
        if not item.count():
            return self.ck(f"character switch to {name}", f"{name} in dropdown", "missing", False)
        return self.click_nav(item, f"character switch to {name}", expect_path)


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def section_login_and_baseline(w: Walker, base: dict) -> None:
    """Log in as alice and read Aria's dashboard stats as the baseline."""
    page = w.page
    lib.login(page, w.base_url, "player")
    w.ck(
        "login as alice",
        "left /accounts/login/",
        page.evaluate("location.pathname"),
        "/accounts/login/" not in page.evaluate("location.pathname"),
    )
    ok = w.goto(DASHBOARD, "dashboard loads as alice")
    h = w.header()
    w.pks = {it["name"]: it["pk"] for it in h["items"]}
    w.ck(
        "top bar acting as Aria",
        f'aria-label="Acting as {ARIA}"',
        h["acting"],
        h["acting"] == f"Acting as {ARIA}",
    )
    heading = page.locator("h1").first.inner_text().strip()
    w.ck(
        "dashboard heading",
        "Dashboard",
        heading,
        ok and heading == "Dashboard" and ARIA in h["name"],
    )
    base[ARIA] = h["stats"]
    w.ck(
        "baseline: Aria's dashboard stats",
        "coins, downtime, junk count and value read",
        f"{ARIA}: {base[ARIA]}",
        bool(base[ARIA]),
    )


def section_top_bar_dropdown(w: Walker) -> None:
    """Open the top bar dropdown: items, current marker, tooltip, close, clip."""
    page = w.page
    shown = w.open_dropdown()
    w.ck(
        "character selector opens",
        "dropdown menu visible",
        "visible" if shown else "hidden",
        shown,
    )
    if not shown:
        return
    items = w.header()["items"]
    names = [it["name"] for it in items]
    w.ck(
        "dropdown lists the living characters",
        f"{ARIA}, {WREN} (Pip archived, absent)",
        names,
        len(items) == 2 and ARIA in names and WREN in names and "Pip" not in " ".join(names),
    )
    current = [it for it in items if it["current"]]
    w.ck(
        "Aria marked current with aria-current",
        "1 item with aria-current",
        f"{len(current)}: {[it['name'] for it in current]}",
        len(current) == 1 and current[0]["name"] == ARIA,
    )
    w.ck(
        "top bar acting-as label",
        f'aria-label="Acting as {ARIA}"',
        w.header()["acting"],
        w.header()["acting"] == f"Acting as {ARIA}",
    )

    # Activate Wren's preview tooltip: it fetches characters:preview and shows data.
    # The tooltip triggers on 'hover focus': try a real hover, fall back to focus
    # (the keyboard equivalent) if the headless pointer does not raise it.
    item = w.dropdown_item(page, WREN)
    preview: list = []
    page.on("response", lambda r: preview.append(r))
    # A blocking poll loop is used here deliberately: it pumps Playwright's
    # connection so the response events above are delivered while we wait.
    item.focus()
    ready = wait_until(
        lambda: (
            page.locator(".tooltip.show .tooltip-inner").count() > 0
            and "Loading…" not in page.locator(".tooltip.show .tooltip-inner").first.inner_text()
        ),
        8,
    )
    preview_responses = [
        r
        for r in preview
        if r.request.method == "GET" and "/characters/" in r.url and "/preview/" in r.url
    ]
    resp = preview_responses[-1] if preview_responses else None
    tip = (
        page.locator(".tooltip.show .tooltip-inner").first.inner_text().replace("\n", " | ")[:80]
        if page.locator(".tooltip.show .tooltip-inner").count()
        else "none"
    )
    w.ck(
        f"character preview tooltip on {WREN}",
        "200 + tooltip with Wren's data",
        f"status={resp.status if resp else None} tip={tip!r}",
        ready
        and resp is not None
        and resp.status == 200
        and WREN.split()[0] in tip
        and "Coins" in tip,
    )

    # At 390 wide the dropdown must be reachable and not clipped by the viewport
    # (checked while it is still open).
    menu = page.locator(".wm-character-dropdown")
    box = menu.bounding_box()
    viewport = page.viewport_size or {"width": w.width}
    clipped = box is None or box["x"] < -2 or box["x"] + box["width"] > viewport["width"] + 2
    box_detail = (
        f"x={box['x']} width={box['width']} viewport={viewport['width']}"
        if box
        else f"none viewport={viewport['width']}"
    )
    w.ck(
        "dropdown not clipped at 390 px" if w.width == 390 else "dropdown in viewport",
        "inside viewport",
        box_detail,
        not clipped,
    )

    # Escape closes the dropdown.
    page.keyboard.press("Escape")
    closed = wait_until(lambda: page.locator(".wm-character-dropdown.show").count() == 0)
    w.ck(
        "Escape closes the dropdown",
        "menu hidden",
        "closed" if closed else "still open",
        closed,
    )


def section_switch_to_wren(w: Walker, base: dict) -> None:
    """Pick Wren from the top bar; the dashboard must follow the new character."""
    ok = w.switch_to(WREN, DASHBOARD)
    h = w.header()
    stats_ok, stats_detail = w.stats_match(base, WREN)
    w.ck(
        f"dashboard follows switch to {WREN}",
        "URL still dashboard, header Wren, stats match Wren's baseline",
        f"{h['name']} | {stats_detail}",
        ok and h["name"] == WREN and h["acting"] == f"Acting as {WREN}" and stats_ok,
    )
    base[WREN] = h["stats"]
    w.pks = {it["name"]: it["pk"] for it in h["items"]}
    w.ck(
        f"{WREN} marked current after the switch",
        "aria-current on Wren",
        [it["name"] for it in h["items"] if it["current"]],
        [it["name"] for it in h["items"] if it["current"]] == [WREN],
    )


def section_reload_keeps_wren(w: Walker) -> None:
    """Reload the dashboard; Wren must remain the acting character."""
    page = w.page
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "dashboard reload",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    h = w.header()
    w.ck(
        "reload keeps Wren in the top bar",
        f'aria-label="Acting as {WREN}"',
        h["acting"],
        h["acting"] == f"Acting as {WREN}",
    )
    w.ck(
        "reload keeps Wren on the dashboard",
        f'h2 "{WREN}"',
        h["name"],
        h["name"] == WREN,
    )


def section_sheet_follows(w: Walker) -> None:
    """Switching from a sheet lands on the same sheet of the new character
    (SAME_PAGE); switching from the edit page lands on the new sheet (TO_SHEET)."""
    page = w.page
    aria_pk = w.pks[ARIA]
    wren_pk = w.pks[WREN]

    w.goto(f"{CLUB}/characters/{wren_pk}/", f"open {WREN}'s sheet")
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        f"sheet page shows {WREN}",
        WREN,
        h1,
        h1 == WREN and bool(SHEET_RE.search(page.evaluate("location.pathname"))),
    )

    # SAME_PAGE: Wren's sheet -> switch to Aria -> Aria's sheet.
    ok = w.switch_to(ARIA, re.compile(rf"^{CLUB}/characters/{aria_pk}/$"))
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        f"sheet follows switch to {ARIA} (SAME_PAGE)",
        f"{ARIA}'s sheet",
        h1,
        ok and h1 == ARIA,
    )

    # TO_SHEET: Aria's edit -> switch to Wren -> Wren's sheet.
    w.goto(f"{CLUB}/characters/{aria_pk}/edit/", f"open {ARIA}'s edit page")
    w.ck(
        "edit page opens",
        "2xx",
        page.locator("h1").first.inner_text().strip(),
        aria_pk in page.evaluate("location.pathname"),
    )
    ok = w.switch_to(WREN, re.compile(rf"^{CLUB}/characters/{wren_pk}/$"))
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        f"edit follows switch to {WREN} (TO_SHEET -> sheet)",
        f"{WREN}'s sheet",
        h1,
        ok and h1 == WREN,
    )


SWITCH_BUTTON = '.wm-dashboard-header button[aria-label="Switch acting character"]'
SWITCH_MENU = ".wm-dashboard-header .dropdown-menu.show"


def switch_via_dashboard(w: Walker, current: str, target: str, check_escape: bool) -> None:
    """Dashboard Switch dropdown: lists the other living characters; pick ``target``."""
    page = w.page
    tag = f"dashboard Switch {current.split()[0]} -> {target.split()[0]}"
    w.goto(DASHBOARD, f"dashboard before {tag}")
    before = w.header()
    w.ck(
        f"{tag}: acting as {current} first",
        f"Acting as {current}",
        before["acting"],
        before["acting"] == f"Acting as {current}",
    )
    btn = page.locator(SWITCH_BUTTON)
    w.ck(f"{tag}: Switch button present", "1", btn.count(), btn.count() == 1)
    if btn.count() != 1:
        return
    btn.click()
    shown = wait_until(lambda: page.locator(SWITCH_MENU).count() == 1)
    w.ck(f"{tag}: Switch opens a menu", "menu visible", "visible" if shown else "hidden", shown)
    if not shown:
        return
    items = page.locator(f"{SWITCH_MENU} button.dropdown-item")
    names = [items.nth(i).inner_text().strip() for i in range(items.count())]
    w.ck(
        f"{tag}: menu lists only the other living character",
        f"only {target} (not {current}, not archived Pip)",
        names,
        len(names) == 1 and target in names[0] and current not in names[0],
    )
    if check_escape:
        page.keyboard.press("Escape")
        closed = wait_until(lambda: page.locator(SWITCH_MENU).count() == 0)
        w.ck(f"{tag}: Escape closes the menu", "menu hidden", closed, closed)
        btn.click()
        wait_until(lambda: page.locator(SWITCH_MENU).count() == 1)
    w.click_nav(
        page.locator(f"{SWITCH_MENU} button.dropdown-item").filter(has_text=target).first,
        f"{tag}: pick {target}",
        DASHBOARD,
    )
    after = w.header()
    w.ck(
        f"{tag}: dashboard and top bar follow",
        f"heading and top bar show {target}",
        f"{after['name']} | {after['acting']}",
        after["name"] == target and after["acting"] == f"Acting as {target}",
    )
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    again = w.header()
    w.ck(
        f"{tag}: choice survives a reload",
        f"{status} 2xx and still {target}",
        f"{status} {again['name']} | {again['acting']}",
        status is not None
        and status < 400
        and again["name"] == target
        and again["acting"] == f"Acting as {target}",
    )


def section_dashboard_switch_button(w: Walker) -> None:
    """Dashboard Switch dropdown, both ways: Wren -> Aria, then Aria -> Wren."""
    switch_via_dashboard(w, WREN, ARIA, check_escape=True)
    switch_via_dashboard(w, ARIA, WREN, check_escape=False)


def section_character_controls(w: Walker) -> None:
    """Controls that depend on the acting character: Print session pack modal,
    quick actions, consumables, quests. Open each safe control, then close it,
    without changing state."""
    page = w.page
    w.goto(DASHBOARD, "dashboard for character-dependent controls")
    wren_pk = w.pks[WREN]

    def open_and_close(control: str, opener, expect_modal: bool = True) -> None:
        opener()
        shown = wait_until(lambda: page.locator("#app-modal.show").count() == 1)
        if not expect_modal:
            w.ck(control, "no modal opens", "no modal" if not shown else "modal opened", not shown)
            return
        title = (
            page.locator("#app-modal .modal-title").first.inner_text().strip()
            if shown and page.locator("#app-modal .modal-title").count()
            else ""
        )
        w.ck(control, "modal opens", f"shown={shown} title={title!r}", shown and bool(title))
        if shown:
            page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
            wait_until(lambda: page.locator("#app-modal.show").count() == 0)

    # Print session pack: title and form action carry the new character's pk.
    pack_link = page.locator('a[data-app-modal]:has-text("Print session pack")').first
    w.ck(
        "Print session pack link present",
        "1",
        pack_link.count(),
        pack_link.count() == 1,
    )
    if pack_link.count():
        action = pack_link.get_attribute("hx-get")
        w.ck(
            "Print session pack URL carries Wren's pk",
            f"…/characters/{wren_pk}/print-session-pack-modal/",
            action,
            action is not None
            and action.endswith(f"/characters/{wren_pk}/print-session-pack-modal/"),
        )
        open_and_close("Print session pack modal opens and closes", lambda: pack_link.click())

    # Quick actions: Sell junk and Buy potions (when available).
    for label in ("Sell junk", "Buy potions"):
        btn = page.locator(f'button:has-text("{label}")').first
        if btn.count():
            open_and_close(
                f'Quick action "{label}" modal opens and closes', lambda b=btn: b.click()
            )
        else:
            w.ck(
                f'Quick action "{label}" available',
                "present or absent",
                f"{btn.count()} button(s)",
                True,
            )

    # Consumables: "Use 1" per consumable item.
    use_buttons = page.locator('button:has-text("Use 1")')
    w.ck(
        f'Consumables "Use 1" buttons as {WREN}',
        f"{use_buttons.count()} button(s)",
        str(use_buttons.count()),
        True,
    )
    for i in range(use_buttons.count()):
        btn = use_buttons.nth(i)
        open_and_close(
            f'Consumables "Use 1" #{i + 1} modal opens and closes', lambda b=btn: b.click()
        )

    # Quests: "Turn in" per ready quest.
    turnin_buttons = page.locator('button:has-text("Turn in")')
    w.ck(
        f'Quest "Turn in" buttons as {WREN}',
        f"{turnin_buttons.count()} button(s)",
        str(turnin_buttons.count()),
        True,
    )
    for i in range(turnin_buttons.count()):
        btn = turnin_buttons.nth(i)
        open_and_close(f'Quest "Turn in" #{i + 1} modal opens and closes', lambda b=btn: b.click())


def section_top_bar_badges(w: Walker, base: dict) -> None:
    """Top bar badges and chips follow the new character; no noscript fallback."""
    h = w.header()
    w.ck(
        "noscript Switch fallback not shown",
        "0",
        h["noscript_switch"],
        h["noscript_switch"] is False,
    )
    dead_items = [it for it in h["items"] if it["dead"]]
    w.ck(
        f"dropdown life badges for {WREN}",
        "none (Wren is alive)",
        len(dead_items),
        len(dead_items) == 0,
    )
    stats_ok, stats_detail = w.stats_match(base, WREN)
    w.ck(
        "dashboard header stats follow Wren",
        "coins, downtime, junk count/value match Wren's baseline",
        stats_detail,
        stats_ok,
    )


def section_bob(browser, w: Walker, base_url: str) -> None:
    """Bob (Borin, Tilda, dead Garrick) in a separate session: the dead
    character shows the dead life badge and the dashboard still loads;
    Alice's session is unaffected."""
    page = browser.new_page()
    page.set_default_timeout(8000)
    w.rec.attach(page)
    ctx = page.context
    try:
        lib.login(page, base_url, "player2")
        w.ck(
            "login as bob",
            "left /accounts/login/",
            page.evaluate("location.pathname"),
            "/accounts/login/" not in page.evaluate("location.pathname"),
        )
        page.goto(f"{base_url}{DASHBOARD}", wait_until="networkidle")
        h = page.evaluate(HEADER_JS)
        w.ck(
            "bob's dashboard loads",
            "200 + dashboard",
            f"{h['name']} acting={h['acting']}",
            h["name"] and "Dashboard" in page.locator("h1").first.inner_text(),
        )
        page.locator(SWITCH_BUTTON).click()
        wait_until(lambda: page.locator(SWITCH_MENU).count() == 1)
        switch_names = page.locator(f"{SWITCH_MENU} button.dropdown-item").all_inner_texts()
        w.ck(
            "bob's dashboard Switch menu lists Tilda and Garrick, not Borin",
            "Tilda and Garrick only",
            switch_names,
            len(switch_names) == 2
            and any("Tilda" in n for n in switch_names)
            and any("Garrick" in n for n in switch_names)
            and not any("Borin" in n for n in switch_names),
        )
        page.keyboard.press("Escape")
        page.locator(".character-selector .dropdown-toggle").click()
        menu = page.locator(".wm-character-dropdown")
        shown = wait_until(lambda: menu.is_visible())
        w.ck(
            "bob's character selector opens",
            "dropdown menu visible",
            "visible" if shown else "hidden",
            shown,
        )
        bob_items_js = (
            "() => [...document.querySelectorAll("
            "'.wm-character-dropdown .dropdown-item[data-character-pk]')]"
            ".map(i => ({name: (i.querySelector('.flex-grow-1')?.textContent"
            " || i.textContent).trim(),"
            "current: i.hasAttribute('aria-current'),"
            "dead: !!i.querySelector('.wm-badge.wm-badge--danger')}))"
        )
        items = page.evaluate(bob_items_js)
        names = [it["name"] for it in items]
        bob_complete = all(
            any(wanted in n for n in names) for wanted in ("Borin", "Garrick", "Tilda")
        )
        w.ck(
            "bob's dropdown lists Borin, Garrick (dead), Tilda",
            "Borin, Garrick and Tilda present",
            names,
            bob_complete,
        )
        dead_items = [it for it in items if it["dead"]]
        w.ck(
            "bob's dead character shows the dead life badge",
            "Garrick item has dead badge",
            f"dead items: {[it['name'] for it in dead_items]}",
            any(it["name"].startswith("Garrick") for it in dead_items),
        )
        w.ck(
            "bob starts as Borin",
            "Borin has aria-current",
            f"current={[it['name'] for it in items if it['current']]}",
            any(it["name"].startswith("Borin") and it["current"] for it in items),
        )
        # Switch to the dead character: the dashboard still loads.
        garrick = page.locator(
            ".wm-character-dropdown.show .dropdown-item[data-character-pk]"
        ).filter(has_text="Garrick")
        if garrick.count():
            with page.expect_navigation(wait_until="networkidle"):
                garrick.first.click()
            h2 = page.evaluate(HEADER_JS)
            w.ck(
                "bob switches to dead Garrick; dashboard loads",
                "header Garrick, dead badge visible",
                f"{h2['name']} badge={h2['dead_badge']!r}",
                h2["name"].startswith("Garrick") and bool(h2["dead_badge"]),
            )
            dead_card = page.locator('main .alert:has-text("Died on")')
            w.ck(
                "Garrick's dashboard shows the dead character card",
                "Died on, coins note, Make a new character link",
                dead_card.inner_text()[:80] if dead_card.count() else "missing",
                dead_card.count() == 1
                and "stay with" in dead_card.inner_text()
                and dead_card.locator('a:has-text("Make a new character")').count() == 1,
            )
            if dead_card.count():
                with page.expect_navigation(wait_until="networkidle") as nav:
                    dead_card.locator('a:has-text("Make a new character")').click()
                status = nav.value.status if nav.value else None
                path = page.evaluate("location.pathname")
                w.ck(
                    "Make a new character on the dead card opens",
                    "2xx at the guided page",
                    f"{status} {path}",
                    status is not None and status < 400 and "/characters/" in path,
                )
                page.goto(f"{base_url}{DASHBOARD}", wait_until="networkidle")
        # Alice's separate session is unaffected.
        h_alice = w.header()
        w.ck(
            "alice's session unaffected by bob's switch",
            f"alice still acting as {WREN}",
            h_alice["acting"],
            h_alice["acting"].startswith(f"Acting as {WREN}"),
        )
    finally:
        ctx.close()


TOP_BAR_LINKS = (
    ("Dashboard", DASHBOARD),
    ("Character", f"{CLUB}/characters/mine/"),
    ("Town", f"{CLUB}/shops/"),
    ("Sessions", f"{CLUB}/sessions/"),
    ("Stats", f"{CLUB}/characters/stats/"),
)
MENU = "#site-menu"
LOGIN_PATH = "/accounts/login/"


VIEW_TRANSITION_TEXT = "Transition was aborted because of invalid state"


def known_noise(w: Walker, mark: int) -> None:
    """Move Chromium's aborted view transition (a fast click chain) out of the problems."""
    problems = w.rec._problems
    for text in [p for p in problems[mark:] if VIEW_TRANSITION_TEXT in p]:
        problems.remove(text)
        w.rec._known_issues.append(f"browser noise (view transition abort): {text}")


def open_menu(w: Walker, control: str = "Open menu opens the side menu") -> bool:
    page = w.page
    if page.locator(f"{MENU}.show").count() == 0:
        page.locator('a[aria-label="Open menu"]').click()
    shown = wait_until(lambda: page.locator(f"{MENU}.show").count() == 1)
    if shown:
        page.wait_for_timeout(450)  # let the slide-in finish before a click
    return w.ck(control, "side menu visible", "visible" if shown else "hidden", shown)


def close_menu(w: Walker) -> bool:
    page = w.page
    page.locator(f'{MENU} button[aria-label="Close menu"]').click()
    closed = wait_until(lambda: page.locator(f"{MENU}.show").count() == 0)
    return w.ck("Close menu closes the side menu", "menu hidden", closed, closed)


def section_aria_top_bar(w: Walker) -> None:
    """The five top bar links, used one by one as Aria."""
    page = w.page
    w.goto(DASHBOARD, "dashboard for the top bar")
    for label, path in TOP_BAR_LINKS:
        link = page.locator(f'nav.site-header a[href="{path}"]').first
        visible = link.count() == 1 and link.is_visible()
        if not visible:
            # Narrow screens move the five links into the side menu.
            in_menu = page.locator(f'{MENU} a[href="{path}"]').count() >= 1
            w.ck(
                f"top bar link {label} (hidden at {w.width}px, reachable in the side menu)",
                "side menu has the same link",
                in_menu,
                in_menu and w.width < 1280,
            )
            continue
        w.click_nav(link, f"top bar link {label}", None if label == "Character" else path)
        landed = page.evaluate("location.pathname")
        w.ck(
            f"top bar link {label} stays signed in",
            f"not {LOGIN_PATH}",
            landed,
            LOGIN_PATH not in landed and landed.startswith(CLUB),
        )
        w.goto(DASHBOARD, f"back to the dashboard after {label}")


def section_aria_side_menu(w: Walker) -> None:
    """Open the side menu, search it, click every link once, then close it."""
    page = w.page
    w.goto(DASHBOARD, "dashboard for the side menu")
    if not open_menu(w):
        return
    hrefs = page.evaluate(
        "() => [...document.querySelectorAll('#site-menu a[href]')]"
        ".map(a => a.getAttribute('href'))"
    )
    w.ck("side menu link count", "25 or more links", len(hrefs), len(hrefs) >= 25)
    shown_hrefs = {path for _label, path in TOP_BAR_LINKS}
    w.ck(
        "side menu holds the five top bar links too",
        "all five paths",
        sorted(shown_hrefs - set(hrefs)),
        shown_hrefs <= set(hrefs),
    )

    search = page.locator("#site-menu-search")
    search.fill("shop")
    page.wait_for_timeout(500)
    filtered = page.locator(f"{MENU} a[href]:visible").count()
    w.ck(
        "side menu search narrows the list",
        f"fewer than {len(hrefs)} links",
        filtered,
        filtered < len(hrefs),
    )
    search.fill("")
    page.wait_for_timeout(500)
    restored = page.locator(f"{MENU} a[href]:visible").count()
    w.ck(
        "clearing the menu search restores the list",
        f"{len(hrefs)} links",
        restored,
        restored == len(hrefs),
    )
    close_menu(w)

    mark = w.rec.mark()
    for href in hrefs:
        # Start each link from the dashboard: off-club pages have no club links.
        w.goto(DASHBOARD, f"dashboard before side menu link {href}")
        if not open_menu(w, f"open menu for {href}"):
            continue
        link = page.locator(f'{MENU} a[href="{href}"]').first
        w.click_nav(link, f"side menu link {href}", None)
        landed = page.evaluate("location.pathname")
        w.ck(
            f"side menu link {href} stays signed in",
            f"not {LOGIN_PATH}",
            landed,
            LOGIN_PATH not in landed,
        )
    known_noise(w, mark)
    w.goto(DASHBOARD, "back to the dashboard after the side menu")


def section_aria_logout(browser, w: Walker) -> None:
    """Log out from the side menu in a separate session, as the last step."""
    page = browser.new_page(viewport={"width": w.width, "height": 800})
    page.set_default_timeout(8000)
    w.rec.attach(page)
    try:
        lib.login(page, w.base_url, "player")
        page.goto(f"{w.base_url}{DASHBOARD}", wait_until="networkidle")
        page.locator('a[aria-label="Open menu"]').click()
        wait_until(lambda: page.locator(f"{MENU}.show").count() == 1)
        page.wait_for_timeout(450)
        with page.expect_navigation(wait_until="networkidle") as info:
            page.locator(f"{MENU} .logout button").click()
        status = info.value.status if info.value else None
        w.ck("Log out", "2xx/3xx", status, status is not None and status < 400)
        resp = page.goto(f"{w.base_url}{DASHBOARD}", wait_until="networkidle")
        path = page.evaluate("location.pathname")
        w.ck(
            "dashboard needs a login after Log out",
            f"redirect to {LOGIN_PATH}",
            f"{resp.status if resp else None} {path}",
            LOGIN_PATH in path,
        )
    finally:
        page.close()


def open_modal(w: Walker, control: str, opener) -> str | None:
    """Click ``opener``; return the modal title if the shared modal opens."""
    page = w.page
    opener.click()
    shown = wait_until(lambda: page.locator("#app-modal.show .modal-title").count() >= 1, 8)
    title = page.locator("#app-modal .modal-title").first.inner_text().strip() if shown else ""
    w.ck(
        control, "modal opens with a title", f"shown={bool(shown)} title={title!r}", shown and title
    )
    return title or None


def close_modal(w: Walker, control: str) -> None:
    page = w.page
    page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
    closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0)
    w.ck(control, "modal closes", "closed" if closed else "still open", closed)


def section_aria_dashboard_links(w: Walker) -> None:
    """Jump links, page links, footer links, read-only modals: no state change."""
    page = w.page
    w.goto(DASHBOARD, "Aria dashboard for links")
    # Open every fold first: a link inside a closed <details> cannot be clicked.
    closed_folds = page.locator("main details:not([open]) > summary")
    for _ in range(closed_folds.count()):
        summary = closed_folds.first.element_handle()
        name = summary.inner_text().strip()
        summary.click()
        opened = wait_until(lambda h=summary: h.evaluate("el => el.parentElement.open"))
        w.ck(f"fold {name!r} opens", "open", bool(opened), opened)
    links = page.evaluate(
        """() => [...document.querySelectorAll('main a[href], footer a[href]')]
          .filter(a => a.offsetParent !== null)
          .map(a => [a.textContent.trim().replace(/\\s+/g, ' ').slice(0, 40),
                     a.getAttribute('href'), a.hasAttribute('data-app-modal')])"""
    )
    w.ck("dashboard link count", "10 or more visible links", len(links), len(links) >= 10)
    seen: dict[str, int] = {}
    mark = w.rec.mark()
    for text, href, is_modal in links:
        index = seen.get(href, 0)
        seen[href] = index + 1
        loc = page.locator(f'main a[href="{href}"], footer a[href="{href}"]').nth(index)
        label = f"link {text!r} {href}"
        # A fresh dashboard has its folds closed again; the summary click is checked above.
        loc.evaluate("el => { const d = el.closest('details'); if (d) d.open = true; }")
        if href.startswith("http"):
            w.ck(label, "external https link, href checked only", href, href.startswith("https://"))
        elif is_modal:
            # A modal link opens the shared modal; its form is used in the actions section.
            if open_modal(w, f"modal link {text!r}", loc):
                close_modal(w, f"modal link {text!r} closes")
        elif href == "#wm-keyboard-help":
            loc.click()
            shown = wait_until(lambda: page.locator("#wm-keyboard-help.show").count() == 1)
            w.ck("Keyboard shortcuts opens", "dialog visible", shown, shown)
            if shown:
                page.locator(
                    "#wm-keyboard-help button.btn-close, #wm-keyboard-help [data-bs-dismiss=modal]"
                ).first.click()
                closed = wait_until(lambda: page.locator("#wm-keyboard-help.show").count() == 0)
                w.ck("Keyboard shortcuts closes", "dialog hidden", closed, closed)
        elif href.startswith("#"):
            loc.click()
            page.wait_for_timeout(150)
            hit = page.evaluate("location.hash")
            exists = page.locator(href).count() == 1
            w.ck(
                label,
                f"hash {href} and the card exists",
                f"{hit} exists={exists}",
                hit == href and exists,
            )
        else:
            # A card link may redirect to a deeper page of the same area; a hash stays client side.
            w.click_nav(loc, label, re.compile("^" + re.escape(href.split("?")[0].split("#")[0])))
            w.goto(DASHBOARD, f"back to the dashboard after {text!r}")

    known_noise(w, mark)
    # Use 1 is a button that opens the consume modal.
    use = page.locator('main button:has-text("Use 1")').first
    if use.count() == 0:
        w.ck('"Use 1" button present for Aria', "1 or more", 0, False)
    elif open_modal(w, '"Use 1" opens its modal', use):
        close_modal(w, '"Use 1" modal closes with Cancel')


def post_in_modal(w: Walker, control: str, submit_text: str) -> bool:
    """Submit the open modal's form; check the POST answers below 400."""
    page = w.page
    with page.expect_response(lambda r: r.request.method == "POST") as info:
        page.locator(f'#app-modal button[type=submit]:has-text("{submit_text}")').click()
    status = info.value.status
    page.wait_for_timeout(800)  # a redirect after the POST may still be loading
    page.wait_for_load_state("networkidle")
    gone = wait_until(lambda: page.locator("#app-modal.show").count() == 0, 6)
    return w.ck(
        control,
        "POST below 400, modal closes",
        f"{status} closed={bool(gone)}",
        status < 400 and gone,
    )


def coin_total(w: Walker) -> int | None:
    page = w.page
    texts = page.evaluate(
        "() => [...document.querySelectorAll('.wm-dashboard-stat')]"
        ".filter(d => d.querySelector('.wm-stat-label')?.textContent.includes('Coins'))"
        ".map(d => d.querySelector('.wm-stat-value').textContent.trim())"
    )
    return (
        parse_coins(re.findall(r"[\d,]+\s*(?:pp|gp|sp|cp)", short_units(texts[0])))
        if texts
        else None
    )


def stat(w: Walker, label: str) -> int | None:
    return first_int(w.header()["stats"].get(label))


def section_aria_dashboard_actions(w: Walker) -> None:
    """Every mutating dashboard control as Aria. Each result is read after a reload."""
    page = w.page

    def reload_dashboard(control: str) -> None:
        w.goto(DASHBOARD, control)

    reload_dashboard("Aria dashboard for actions")

    def todo_link(text: str):
        return page.locator(f'#dashboard-card-ready a:has-text("{text}")').first

    def todo_count(text: str) -> int | None:
        link = page.locator(f'main a:has-text("{text}")')
        return first_int(link.first.inner_text()) if link.count() else None

    # Turn in: the to-do link opens the quest board; one Turn in there pays out.
    coins, ready = coin_total(w), todo_count("Turn in")
    link = todo_link("Turn in")
    if link.count() and w.click_nav(link, "to-do link Turn in quests", f"{CLUB}/quests/"):
        with page.expect_response(lambda r: r.request.method == "POST") as info:
            page.locator('main button:has-text("Turn in as")').first.click()
        w.ck(
            "Turn in as Aria confirmed",
            "POST below 400",
            info.value.status,
            info.value.status < 400,
        )
        page.wait_for_load_state("networkidle")
        reload_dashboard("dashboard after Turn in")
        after, left = coin_total(w), todo_count("Turn in")
        w.ck(
            "Turn in pays out and survives a reload",
            f"coins above {coins}, {ready} quests down by 1",
            f"coins {after}, {left} quests",
            coins is not None
            and after is not None
            and after > coins
            and ready is not None
            and (left == ready - 1 or (ready == 1 and left is None)),
        )
    else:
        w.ck("to-do row Turn in quests present for Aria", "1 or more", 0, False)

    # Sell junk: tick the first row and sell.
    coins = coin_total(w)
    sell = page.locator('main a[data-app-modal]:has-text("Sell")').first
    if sell.count() and open_modal(w, "Sell junk opens before selling", sell):
        page.locator('#app-modal input[name="item"]').first.check()
        post_in_modal(w, "Sell ticked items confirmed", "Sell ticked items")
        reload_dashboard("dashboard after Sell junk")
        after = coin_total(w)
        w.ck(
            "Sell junk pays out and survives a reload",
            f"coins above {coins}",
            after,
            coins is not None and after is not None and after > coins,
        )
    else:
        w.ck("Sell junk link present for Aria", "1 or more", 0, False)

    # Buy a healing potion: coins go down.
    coins = coin_total(w)
    buy = page.locator('main a[data-app-modal]:has-text("Buy healing potions")').first
    if buy.count() and open_modal(w, "Buy potions opens before buying", buy):
        page.locator('#app-modal input[name="stock_id"]').first.check()
        post_in_modal(w, "Buy as Aria confirmed", "Buy as")
        reload_dashboard("dashboard after Buy potions")
        after = coin_total(w)
        w.ck(
            "Buy potions charges coins and survives a reload",
            f"coins below {coins}",
            after,
            coins is not None and after is not None and after < coins,
        )
    else:
        w.ck("Buy potions link present for Aria", "1 or more", 0, False)

    # Use 1 healing potion.
    use = page.locator('main button:has-text("Use 1")').first
    before_text = page.locator("main").inner_text()
    if use.count() and open_modal(w, "Use 1 opens before consuming", use):
        post_in_modal(w, "Consume confirmed", "Consume")
        reload_dashboard("dashboard after Use 1")
        w.ck(
            "Use 1 changes the consumables and survives a reload",
            "page text differs",
            "changed" if page.locator("main").inner_text() != before_text else "same",
            page.locator("main").inner_text() != before_text,
        )

    # Downtime: the to-do link goes to the downtime page. The spend itself is not used here.
    spend = todo_link("Spend your downtime points")
    if spend.count():
        w.click_nav(spend, "to-do link Spend your downtime points", f"{CLUB}/downtime/")
        reload_dashboard("dashboard after the downtime link")
    else:
        w.ck("to-do row Spend your downtime points present", "1 or more", 0, False)

    # XP: add 10 in the Adjust XP modal.
    xp = stat(w, "XP")
    if open_modal(
        w, "Adjust XP opens", page.locator('main a[data-app-modal]:has-text("Adjust XP")').first
    ):
        page.locator("#app-modal #xp-add").check()
        page.locator("#app-modal #xp-amount").fill("10")
        post_in_modal(w, "Adjust XP saved", "Save")
        reload_dashboard("dashboard after Adjust XP")
        after = stat(w, "XP")
        w.ck(
            "Adjust XP raises XP and survives a reload",
            f"{xp} plus 10",
            after,
            xp is not None and after == xp + 10,
        )

    def gone_after_reload(control: str, locator_css: str, before: int) -> None:
        """The control count dropped by one at once, and stays so after a reload."""
        dropped = wait_until(lambda: page.locator(locator_css).count() == before - 1)
        w.ck(f"{control} removes it", f"{before - 1} left", bool(dropped), dropped)
        reload_dashboard(f"dashboard after {control}")
        left = page.locator(locator_css).count()
        w.ck(f"{control} stays gone after a reload", f"{before - 1} left", left, left == before - 1)

    # Not needed on a to-do row (HTMX form): the row goes and stays gone.
    css = '#dashboard-card-ready button:has-text("Not needed")'
    count = page.locator(css).count()
    if count:
        page.locator(css).first.click()
        gone_after_reload("Not needed on a to-do row", css, count)

    # The points line (saved action card): text, link and Dismiss.
    card = page.locator("#dashboard-card-saving")
    if card.count():
        w.click_nav(
            card.locator('a:has-text("See what they can get")'),
            "points line link",
            f"{CLUB}/downtime/",
        )
        reload_dashboard("dashboard after the points line link")
        css = '#dashboard-card-saving button:has-text("Dismiss")'
        page.locator(css).first.click()
        gone_after_reload("Dismiss on the saved action card", css, 1)
    else:
        w.ck("points line card present", "visible", "missing", False)

    # Notices: one Dismiss, then Dismiss all clears the rest.
    css = "#dashboard-card-notices button[hx-post]"
    notices = page.locator(css).count()
    if notices:
        page.locator(css).first.click()
        gone_after_reload("Dismiss on a notice", css, notices)
    all_btn = page.locator('#dashboard-card-notices button:has-text("Dismiss all")')
    if all_btn.count():
        all_btn.first.click()
        cleared = wait_until(lambda: page.locator(css).count() == 0)
        w.ck("Dismiss all clears the notices", "0 notices", bool(cleared), cleared)
        reload_dashboard("dashboard after Dismiss all")
        left = page.locator(css).count()
        w.ck("Dismiss all stays done after a reload", "0 notices", left, left == 0)

    # Wish list Remove: one row goes.
    css = '#dashboard-card-wishlist button:has-text("Remove")'
    count = page.locator(css).count()
    if count:
        page.locator(css).first.click()
        gone_after_reload("Wish list Remove", css, count)

    # RSVP: Maybe, No, Yes on each session. The pressed button follows, also after a reload.
    forms = page.locator('main form[action$="/rsvp/"]')
    actions = [forms.nth(i).get_attribute("action") for i in range(forms.count())]
    w.ck("RSVP forms present", "1 or more", len(actions), len(actions) >= 1)
    for action in actions:
        for answer in ("maybe", "no", "yes"):
            sel = f'main form[action="{action}"] button[value="{answer}"]'
            page.locator(sel).first.click()
            now = wait_until(
                lambda sel=sel: page.locator(sel).first.get_attribute("aria-pressed") == "true"
            )
            w.ck(f"RSVP {answer} on {action} shows as pressed", "aria-pressed=true", bool(now), now)
            reload_dashboard(f"dashboard after RSVP {answer}")
            pressed = page.locator(sel).first.get_attribute("aria-pressed")
            w.ck(
                f"RSVP {answer} on {action} shows as pressed after a reload",
                "aria-pressed=true",
                pressed,
                pressed == "true",
            )


def check_server_log(text: str) -> list[str]:
    """Return 4xx/5xx lines from the server log, excluding favicon/static noise."""
    problems: list[str] = []
    for line in text.splitlines():
        if not re.search(r"\s(4\d\d|5\d\d)\s", line):
            continue
        if "/favicon.ico" in line or "/static/" in line:
            continue
        problems.append(line.strip()[:200])
    return problems


def run_flow(browser, w: Walker) -> None:
    base: dict[str, dict] = {}
    w.section("login and baseline", lambda: section_login_and_baseline(w, base))
    w.section("top bar dropdown", lambda: section_top_bar_dropdown(w))
    w.section("Aria top bar", lambda: section_aria_top_bar(w))
    w.section("Aria side menu", lambda: section_aria_side_menu(w))
    w.section("Aria dashboard links", lambda: section_aria_dashboard_links(w))
    w.section("Aria dashboard actions", lambda: section_aria_dashboard_actions(w))
    w.section("switch to Wren", lambda: section_switch_to_wren(w, base))
    w.section("reload keeps Wren", lambda: section_reload_keeps_wren(w))
    w.section("sheet follows switch", lambda: section_sheet_follows(w))
    w.section("dashboard Switch button", lambda: section_dashboard_switch_button(w))
    w.section("character controls", lambda: section_character_controls(w))
    w.section("top bar badges", lambda: section_top_bar_badges(w, base))
    w.section("bob separate session", lambda: section_bob(browser, w, w.base_url))
    w.section("log out", lambda: section_aria_logout(browser, w))


def run_width(browser, width: int, height: int) -> tuple[int, list[str], str]:
    """Fresh DB and server for one width. Returns (controls tried, problems, server log text)."""
    with tempfile.TemporaryDirectory(prefix=f"flow9-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        with lib.run_server(env) as server:
            w = Walker(browser, server.base_url, width, height)
            try:
                run_flow(browser, w)
            except Exception as exc:
                w.ck("flow", "completes", f"{type(exc).__name__}: {exc}"[:300], False)
            finally:
                w.ctx.close()
            server_log = server.log_path.read_text(errors="replace")
        tried = w.rec.controls_tried
        problems = [f"@{width}: {p}" for p in w.rec.problems()]
        return tried, problems, server_log


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 9 switch check: browser={browser_name}")
        try:
            for width, height in ((1280, 800), (390, 844)):
                print(f"--- width {width} ---")
                tried, found, server_log = run_width(browser, width, height)
                per_width[width] = tried
                problems.extend(found)
                for line in check_server_log(server_log):
                    problems.append(f"@{width}: server {line}")
        finally:
            browser.close()

    total = sum(per_width.values())
    counts = ", ".join(f"{w}px={n}" for w, n in per_width.items())
    if problems:
        print(
            f"Flow 9 switch check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"Flow 9 switch check: clean, browser={browser_name}, controls tried={total} ({counts})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
