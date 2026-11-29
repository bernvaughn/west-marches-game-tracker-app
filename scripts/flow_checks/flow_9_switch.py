"""Flow 9: switch character, then use the dashboard.

As a player with more than one character (alice: Aria, Wren; Pip is archived):
switch character from the top bar, then use the dashboard. Check that the
dashboard, top bar badges and links follow the new character, and that the
choice survives a reload.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server. Firefox is used if it launches, else Chromium; the browser name is
printed.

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

# Bug excused per review: the dashboard "Switch" button re-selects the current
# character and does nothing. Tracked as bug 01a224b6-1fb9-7703-9604-184dc5689fc2
# under epic 01a22463-c721-7dae-a482-1b1d0ebaac6d. Do not fix the template here.
EXCUSED_BUG_ID = "01a224b6-1fb9-7703-9604-184dc5689fc2"


def is_excused(problem: str) -> bool:
    """True if a problem is the known Switch-button bug, excused by id."""
    return EXCUSED_BUG_ID in problem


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


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", part.strip().lower())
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


def section_dashboard_switch_button(w: Walker) -> None:
    """Dashboard 'Switch' button: it posts the current character's own pk.

    Expected: clicking Switch changes the acting character (or opens a picker).
    Actual: it re-selects the current character and nothing changes — a dead
    control. The "changes the acting character" check is logged as failed and
    excused under bug 01a224b6-1fb9-7703-9604-184dc5689fc2. Do not fix the
    template here.
    """
    page = w.page
    w.goto(DASHBOARD, "dashboard before Switch button")
    h_before = w.header()
    btn = page.locator('.wm-dashboard-header button:has-text("Switch")')
    w.ck("dashboard Switch button present", "1", btn.count(), btn.count() == 1)
    if not btn.count():
        return
    btn.click()
    page.wait_for_load_state("networkidle")
    # Real expectation: the acting character changes (or a picker opens).
    # It does not: Switch re-selects the current character. Failed control,
    # excused under bug 01a224b6-1fb9-7703-9604-184dc5689fc2.
    h_after = w.header()
    w.ck(
        "dashboard Switch button changes the acting character",
        f"acting character differs from {h_before['name']}",
        (
            f"still acting as {h_after['acting']} "
            f"(known bug {EXCUSED_BUG_ID}: Switch re-selects the current character)"
        ),
        h_after["acting"] != h_before["acting"],
    )
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "reload after Switch button",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    final_path = page.evaluate("location.pathname")
    h_final = w.header()
    w.ck(
        "dashboard still loads after Switch button",
        "dashboard path and header present after reload",
        f"path={final_path} header={bool(h_final['name'])}",
        final_path == DASHBOARD and bool(h_final["name"]),
    )


def section_character_controls(w: Walker) -> None:
    """Controls that depend on the acting character: Print Session Pack modal,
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

    # Print Session Pack: title and form action carry the new character's pk.
    pack_link = page.locator('a[data-app-modal]:has-text("Print Session Pack")').first
    w.ck(
        "Print Session Pack link present",
        "1",
        pack_link.count(),
        pack_link.count() == 1,
    )
    if pack_link.count():
        action = pack_link.get_attribute("hx-get")
        w.ck(
            "Print Session Pack URL carries Wren's pk",
            f"…/characters/{wren_pk}/print-session-pack-modal/",
            action,
            action is not None
            and action.endswith(f"/characters/{wren_pk}/print-session-pack-modal/"),
        )
        open_and_close("Print Session Pack modal opens and closes", lambda: pack_link.click())

    # Quick actions: Sell Junk and Buy Potions (when available).
    for label in ("Sell Junk", "Buy Potions"):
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
    w.section("switch to Wren", lambda: section_switch_to_wren(w, base))
    w.section("reload keeps Wren", lambda: section_reload_keeps_wren(w))
    w.section("sheet follows switch", lambda: section_sheet_follows(w))
    w.section("dashboard Switch button", lambda: section_dashboard_switch_button(w))
    w.section("character controls", lambda: section_character_controls(w))
    w.section("top bar badges", lambda: section_top_bar_badges(w, base))
    w.section("bob separate session", lambda: section_bob(browser, w, w.base_url))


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
    unexcused = [p for p in problems if not is_excused(p)]
    excused = [p for p in problems if is_excused(p)]
    if unexcused:
        print(
            f"Flow 9 switch check: PROBLEMS ({len(unexcused)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in unexcused:
            print(f"  {p}")
        if excused:
            print("  (known problems excused by bug id):")
            for p in excused:
                print(f"  {p}")
        return 1
    status = "clean"
    if excused:
        status = f"clean ({len(excused)} known problem(s) excused by bug id)"
    print(
        f"Flow 9 switch check: {status}, browser={browser_name}, controls tried={total} ({counts})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
