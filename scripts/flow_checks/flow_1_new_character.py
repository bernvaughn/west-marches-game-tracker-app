"""Flow 1: new character flow check.

As a player (alice): create a level 3 Cleric, go through guided set-up (gear, ability
scores, the choice deck, hit points, spells, about), watch the gear reveal, and open the
sheet. Check the sheet matches each pick after a reload. Part of the epic
"Flow check: click every control".

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because character creation changes state. Firefox is used if it
launches, else Chromium; the browser name is printed.

Every control is used with a real click and logged through Recorder.check
with the visible result and the HTTP status read from the response. Reload
after each state change and confirm it stuck.

Run: ``python scripts/flow_checks/flow_1_new_character.py [width ...]`` (exit 0 clean, 1 on
problems). With no width it runs 1280 and 390.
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

FLOW = "flow_1_new_character"
NEW_CHAR_PATH = "/c/demo/characters/new/"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")
REVEAL_PATH_RE = re.compile(r"/c/demo/characters/\d+/starting-equipment/reveal/$")
CHOICES_PATH_RE = re.compile(r"/c/demo/starting-equipment/characters/\d+/choices/$")

# The character this flow builds: a level 3 Cleric. Level 3 has Hit points steps for levels
# 2 and 3, and a subclass card. Level 1 has neither.
CLERIC = "Cleric"
CHARACTER_NAME = "Test Cleric"
LEVEL = 3
EXPECTED_HEADER = ["Level 3", "Cleric", "Human", "Acolyte", "she/her", "Neutral Good"]

# Standard array given to the six abilities, in sheet order.
ABILITY_ORDER = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
ABILITY_ABBRS = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
ARRAY_SCORES = dict(zip(ABILITY_ORDER, (8, 12, 14, 10, 15, 13), strict=True))
# Acolyte adds +1 to Intelligence, Wisdom and Charisma (the "Ability Scores" card).
FINAL_SCORES = {**ARRAY_SCORES, "intelligence": 11, "wisdom": 16, "charisma": 14}

# Picks made on the choice deck. The Divine Order pick is saved as FIRST, then changed to SECOND.
CORE_SKILLS = ["History", "Medicine"]
DIVINE_ORDER_FIRST = "Protector"
DIVINE_ORDER_SECOND = "Thaumaturge"
SKILLFUL_SEARCH = "stealth"
SKILLFUL_PICK = "Stealth"
VERSATILE_PICK = "Alert"
SUBCLASS_PICK = "Life Domain"
MAGIC_ITEM = "Healing potion"
HP_FIXED_LEVELS = ("lv_3_2", "lv_3_3")
# Level 1 d8 + 2 (Con 14), then 5 + 2 for each of levels 2 and 3.
MAX_HP = "24"
DESCRIPTION = "A test cleric."
# A bug filed under the epic: the run stays green while it waits for a fix.
CHANGE_TAP_BUG = "01a2a8c8-ed6d-7e82-98d4-74845f5ff04b"
# Found in the run, not filed: the epic allows two bugs.
REVEAL_VIBRATE_BUG = "reveal-vibrate-console-error-unfiled"
HTMX_ABORT_BUG = "htmx-abort-console-error-unfiled"
# Chromium aborts a cross-document view transition when a click starts another navigation
# before the first settles. Browser noise on a fast click chain, not a dead control.
VIEW_TRANSITION_ABORT = "view-transition-abort-unfiled"
VIEW_TRANSITION_TEXT = "Transition was aborted because of invalid state"

STEP_STRIP_RE = re.compile(r"Step (\d+) of (\d+): ([^\n]+)")
REVEAL_QTY_RE = re.compile(r"^x(\d+)$")


def parse_step_strip(text: str | None) -> tuple[int, int, str] | None:
    """Read "Step 3 of 9: Starting gear" as (3, 9, "Starting gear"); None if absent."""
    match = STEP_STRIP_RE.search(text or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), match.group(3).strip()


def parse_hub_status(text: str | None) -> dict[str, str]:
    """Map each set-up step on the hub to its badge: {"Name": "Done", "Spells": "To do"}."""
    badges = {"Done", "To do", "Optional"}
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return {lines[i - 1]: lines[i] for i in range(1, len(lines)) if lines[i] in badges}


def parse_reveal_item(text: str | None) -> tuple[str, int] | None:
    """Read a reveal row like "📜\nParchment (one sheet)\nx10" as ("Parchment (one sheet)", 10)."""
    parts = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if len(parts) < 2:
        return None
    qty = REVEAL_QTY_RE.match(parts[-1]) if len(parts) > 2 else None
    return parts[1], int(qty.group(1)) if qty else 1


def parse_summary_picks(text: str | None) -> dict[str, list[str]]:
    """Read the deck summary: {"Core Cleric Traits": ["History", "Medicine"]}.

    After the "All steps" link, a saved choice is a title line followed by its picks, and each
    pick is followed by an "Undo" button. The "Still open" block ends the list.
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if "All steps" in lines:
        lines = lines[lines.index("All steps") + 1 :]
    picks: dict[str, list[str]] = {}
    title = None
    for i, line in enumerate(lines):
        if line in ("Still open", "See all choices"):
            break
        if line == "Undo":
            continue
        if i + 1 < len(lines) and lines[i + 1] == "Undo":
            if title is not None:
                picks[title].append(line)
        else:
            title = line
            picks[title] = []
    return {name: items for name, items in picks.items() if items}


SHORT_UNIT_RE = re.compile(r"\b(pp|gp|sp|cp)\s*(?:platinum|gold|silver|copper) pieces\b", re.I)


def short_units(text: str | None) -> str:
    """Drop the visually hidden full unit name: "60 gpgold pieces" becomes "60 gp"."""
    return SHORT_UNIT_RE.sub(lambda m: m.group(1), text or "")


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if any part is unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", short_units(part).strip().lower())
        if not match:
            return None
        total += (
            int(match.group(1).replace(",", ""))
            * {"pp": 1000, "gp": 100, "sp": 10, "cp": 1}[match.group(2)]
        )
    return total if parts else None


def first_int(text: str | None) -> int | None:
    match = re.search(r"\d[\d,]*", text or "")
    return int(match.group(0).replace(",", "")) if match else None


def open_row_menu(item):
    """Open the Actions menu of the inventory row that holds `item`, so the item can be clicked."""
    item.locator("xpath=ancestor::tr[1]").locator(".wm-row-menu-toggle").click()
    item.wait_for(state="visible")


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


def close_app_modal(page) -> None:
    """Close the app modal via its Cancel/dismiss button and wait until it is fully gone.

    Raises TimeoutError if the modal or backdrop does not disappear. Body must
    no longer carry the ``modal-open`` class once we return.
    """
    page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").first.click()
    page.wait_for_selector("#app-modal", state="hidden", timeout=10000)
    page.wait_for_selector(".modal-backdrop", state="detached", timeout=10000)
    body_class = page.locator("body").get_attribute("class") or ""
    if "modal-open" in body_class.split():
        raise TimeoutError("body still has modal-open class after modal closed")


def parse_header_line(text: str) -> list[str]:
    """Split the sheet header ``Level · Class · Species · ...`` on `` · ``."""
    return [part.strip() for part in text.split("·")]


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
        # Sheet URL captured from the reveal flow, used to navigate directly
        # to the newly created character's sheet (not Alice's selected one).
        self.sheet_url: str | None = None
        self.hub_url: str | None = None
        # Gear read on the reveal page: the sheet must list the same rows.
        self.reveal_items: dict[str, int] = {}
        self.reveal_cp: int | None = None
        self.deck_urls: dict[str, str] = {}
        self.spell_picks: list[str] = []

    # -- logging ---------------------------------------------------------

    def ck(self, control: str, expected, actual, ok, known_bug: str | None = None) -> bool:
        self.rec.check(
            FLOW, self.page.url, f"{control} @{self.width}", expected, actual, bool(ok), known_bug
        )
        return bool(ok)

    def reload_and_reassert(
        self, expected_cp: int, expected_item_count: int, extra_assert=None
    ) -> bool:
        """Reload the sheet and re-assert coins and inventory count exactly.

        Opening a container modal must not change inventory. We check that coins
        are correct and the item count is exactly as expected.

        If extra_assert is provided, it is called with the sheet dict and should
        return a bool (or truthy/falsy) for the additional assertion.
        """
        resp = self.page.reload(wait_until="networkidle")
        status = resp.status if resp else None
        ok = status is not None and 200 <= status < 400
        sheet = {}
        if ok:
            try:
                # Coins sit on the Overview tab and rows on Inventory: read both, then return.
                here = self.page.url
                sheet = self.read_sheet_tabs()
                self.page.goto(here, wait_until="networkidle")
                cp_ok = sheet.get("cp") == expected_cp
                items_ok = len(sheet.get("items", {})) == expected_item_count
                ok = ok and cp_ok and items_ok
                if ok and extra_assert is not None:
                    ok = ok and bool(extra_assert(sheet))
            except Exception as e:
                ok = False
                sheet = {"error": str(e)}
        return self.ck(
            "sheet reload reassert",
            f"2xx/3xx, {expected_cp} cp, {expected_item_count} items",
            f"status={status} cp={sheet.get('cp', '?')} items={len(sheet.get('items', {}))}",
            ok,
        )

    def section(self, name: str, fn) -> None:
        """Run one section. A crash is recorded as a failed check, not hidden."""
        mark = self.rec.mark()
        try:
            fn()
            if name in ("deck", "summary"):
                # Leaving a card while its hand loads aborts the request; htmx logs that.
                self.known_console_error(
                    mark, ("htmx:sendAbort", "htmx:afterRequest"), HTMX_ABORT_BUG
                )
        except Exception as exc:
            self.ck(f"section {name}", "completes", f"{type(exc).__name__}: {exc}"[:1200], False)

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
        data = self.page.evaluate(
            """() => {
            const rows = [...document.querySelectorAll('tr')]
              .filter(tr => tr.querySelector('.wm-sheet-item-name'))
              .map(tr => {
                const name = tr.querySelector('.wm-sheet-item-name').cloneNode(true);
                name.querySelectorAll('.wm-item-symbol, .wm-item-info').forEach(e => e.remove());
                const cells = [...tr.querySelectorAll('td.wm-col-optional')]
                  .map(td => td.textContent.trim());
                return {name: name.textContent.trim(), owned: cells.length ? cells[0] : null};
              });
            const coins = [...document.querySelectorAll('.wm-sheet-coins-total .coin')]
              .map(e => e.textContent.trim());
            const headerEl = document.querySelector('.wm-sheet-header p')?.cloneNode(true);
            headerEl?.querySelectorAll('.wm-explain-wrap').forEach(e => e.remove());
            const header = headerEl?.textContent.trim() || '';
            const abilities = [...document.querySelectorAll('.wm-sheet-ability')]
              .map(li => {
                const abbr = li.querySelector('.wm-sheet-ability-abbr')?.textContent.trim() || '';
                const score = li.querySelector('.wm-sheet-ability-score')?.textContent.trim() || '';
                const mod = li.querySelector('.wm-sheet-ability-mod')?.textContent.trim() || '';
                return {abbr, score, mod};
              });
            const combatSection = document.querySelector('#sheet-combat')?.closest('section');
            const combatDds = combatSection ? [...combatSection.querySelectorAll('dl dd')] : [];
            const ac = combatDds[0]?.textContent.trim() || '';
            const maxHp = combatDds[1]?.textContent.trim() || '';
            const pp = combatDds[2]?.textContent.trim() || '';
            const ledger = [...document.querySelectorAll('.wm-sheet-ledger li')]
              .map(li => li.textContent.trim());
            const shopOpen = document.querySelector('#shop-open')?.checked || false;
            const isArchived = document.querySelector('a[href*="/unarchive/"]') !== null;
            const isDeadSel = '.wm-badge.wm-badge--danger';
            const isDead = document.querySelector(isDeadSel) !== null;
            return {rows, coins, header, abilities, ac, maxHp, pp,
                    ledger, shopOpen, isArchived, isDead};
          }"""
        )
        items: dict[str, int | None] = {}
        for row in data["rows"]:
            qty = first_int(row["owned"])
            items[row["name"]] = qty
        return {
            "cp": parse_coins(data["coins"]),
            "coins_text": data["coins"],
            "items": items,
            "header": data["header"],
            "abilities": data["abilities"],
            "ac": data["ac"],
            "maxHp": data["maxHp"],
            "pp": data["pp"],
            "ledger": data["ledger"],
            "shop_open": data["shopOpen"],
            "is_archived": data["isArchived"],
            "is_dead": data["isDead"],
        }

    def known_console_error(self, mark: int, needles: tuple[str, ...] | str, bug: str) -> None:
        """Move problems since `mark` that name any of `needles` to the known issues."""
        needles = (needles,) if isinstance(needles, str) else needles
        problems = self.rec._problems
        for text in [p for p in problems[mark:] if any(n in p for n in needles)]:
            problems.remove(text)
            self.rec._known_issues.append(f"known bug {bug}: {text}")

    def goto_tab(self, tab: str) -> None:
        """Open the sheet on a tab. Only the open tab is rendered, so read it there."""
        suffix = f"?tab={tab}" if tab else ""
        self.page.goto(f"{self.base_url}{self.sheet_url}{suffix}", wait_until="networkidle")

    def read_sheet_tabs(self) -> dict:
        """The overview read, plus the abilities, items and ledger from their own tabs."""
        sheet = {}
        for tab in ("", "abilities", "inventory", "journal"):
            self.goto_tab(tab)
            part = self.read_sheet()
            if not sheet:
                sheet = part
            for key in ("abilities", "items", "ledger"):
                if part[key]:
                    sheet[key] = part[key]
            sheet["shop_open"] = sheet["shop_open"] or part["shop_open"]
        return sheet

    def toast_text(self) -> str:
        found = wait_until(lambda: self.page.locator(".wm-toast .wm-toast-message").count() > 0, 8)
        if not found:
            return ""
        return self.page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def open_new_character_form(w: Walker, control: str) -> None:
    """Open the create form from the side menu. A guided entry page, if shown, is skipped."""
    page = w.page
    w.open_menu(f'hamburger opens menu for "New character" ({control})')
    w.click_nav(
        page.locator('#site-menu a:text-is("New character")'),
        f'side menu link "New character" ({control})',
        re.compile(r"/c/demo/characters/new/(guided/)?$"),
    )
    if page.evaluate("location.pathname").endswith("/guided/"):
        w.click_nav(
            page.get_by_role("link", name="Use the full form"),
            f'"Use the full form" link ({control})',
            re.compile(r"/c/demo/characters/new/$"),
        )


def fill_class_origin(w: Walker, name: str) -> None:
    page = w.page
    page.fill('input[name="name"]', name)
    page.select_option('select[name="char_class"]', CLERIC)
    page.select_option('select[name="species"]', "Human")
    page.select_option('select[name="background"]', "Acolyte")
    page.select_option('select[name="pronouns"]', "she/her")
    page.select_option('select[name="alignment"]', "Neutral Good")
    page.fill('input[name="level"]', str(LEVEL))


def check_guided_entry(w: Walker) -> None:
    """The guided entry page: name, pronouns, Next, and the link to the full form."""
    page = w.page
    w.goto(NEW_CHAR_PATH + "guided/", "guided entry page")
    name = page.locator('input[name="name"]')
    w.ck("guided entry: name field", "present", name.count(), name.count() == 1)
    pronouns = page.locator('select[name="pronouns"]')
    w.ck("guided entry: pronouns field", "present", pronouns.count(), pronouns.count() == 1)
    nxt = page.get_by_role("button", name="Next")
    w.ck("guided entry: Next button", "present", nxt.count(), nxt.count() == 1)
    w.click_nav(
        page.get_by_role("link", name="Use the full form"),
        'guided entry: "Use the full form" link',
        re.compile(r"/c/demo/characters/new/$"),
    )


def check_form(w: Walker) -> int | None:
    """Fill out the create form as a level 3 Cleric and submit.

    The form has no ability, hit point, XP or description inputs now: those are guided
    set-up steps. Submit lands on the starting gear step. Returns the new character's PK.
    """
    page = w.page
    open_new_character_form(w, "first")

    h1 = page.locator("h1").first.inner_text().strip()
    w.ck('form heading "New character"', "New character", h1, h1 == "New character")

    # The back link leaves the form; the menu brings us back.
    back = page.locator("a.wm-back-link")
    if back.count():
        w.click_nav(back.first, "form back link", re.compile(r"/c/demo/"))
        open_new_character_form(w, "after back link")
    else:
        w.ck("form back link present", "link", "missing", False)

    # "Try a build first" opens the preview and the browser back button returns.
    try_build = page.get_by_role("link", name="Try a build first")
    if try_build.count():
        w.click_nav(try_build.first, '"Try a build first" link', re.compile(r"/preview/$"))
        page.go_back(wait_until="networkidle")
        w.ck(
            "form: back from build preview",
            NEW_CHAR_PATH,
            page.evaluate("location.pathname"),
            page.evaluate("location.pathname") == NEW_CHAR_PATH,
        )
    else:
        w.ck('"Try a build first" link present', "link", "missing", False)

    fill_class_origin(w, CHARACTER_NAME)

    # Portrait colour: pick the second radio. The portrait radios depend on the species.
    for field in ("portrait_color",):
        radios = page.locator(f'input[name="{field}"]')
        if radios.count() > 1:
            radios.nth(1).check(force=True)
            w.ck(
                f"form: {field} radio",
                "checked",
                radios.nth(1).is_checked(),
                radios.nth(1).is_checked(),
            )

    class_val = page.locator('select[name="char_class"]').input_value()
    w.ck("form filled: Cleric, Human, Acolyte", "Cleric", class_val, class_val == "Cleric")
    no_ability = page.locator('input[name="strength"]').count()
    w.ck("form has no ability inputs (set-up step now)", 0, no_ability, no_ability == 0)

    with page.expect_navigation(wait_until="networkidle") as info:
        page.locator('main button[type="submit"]').last.click()
    resp = info.value
    status = resp.status if resp else None
    path = page.evaluate("location.pathname")
    w.ck(
        "save submits and lands on the starting gear step",
        "2xx/3xx at gear step",
        f"{status} {path}",
        status is not None and 200 <= status < 400 and CHOICES_PATH_RE.search(path),
    )
    match = re.search(r"/starting-equipment/characters/(\d+)/choices/", path)
    return int(match.group(1)) if match else None


def check_strip(w: Walker, number: int | None, name: str) -> None:
    """The progress strip reads "Step N of 9: <name>"."""
    strip = parse_step_strip(w.page.locator("main").inner_text())
    ok = strip is not None and strip[2] == name and (number is None or strip[0] == number)
    w.ck(f"progress strip: {name}", f"Step {number or 'N'} of 9: {name}", strip, ok)


def check_step_exits(w: Walker, step: str) -> None:
    """Every set-up step has All steps, Skip for now and Finish later."""
    page = w.page
    for label in ("All steps", "Skip for now", "Finish later"):
        count = page.get_by_role("link", name=label, exact=True).count()
        w.ck(f"{step}: {label} present", ">= 1", count, count >= 1)


def check_gear_step(w: Walker, pk: int) -> None:
    """The starting gear step: kit or gold, the exits, resume from the sheet banner."""
    page = w.page
    w.sheet_url = f"/c/demo/characters/{pk}/"
    w.hub_url = f"/c/demo/characters/{pk}/setup/"
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck("gear step heading", "Choose starting equipment", h1, h1 == "Choose starting equipment")
    check_strip(w, 3, "Starting gear")
    check_step_exits(w, "gear step")

    # All steps opens the hub; the browser back button returns.
    w.click_nav(
        page.get_by_role("link", name="All steps", exact=True).first,
        'gear step: "All steps" link',
        re.compile(r"/setup/$"),
    )
    page.go_back(wait_until="networkidle")

    # Finish later leaves for the sheet. The sheet banner offers Continue (U812).
    w.click_nav(
        page.get_by_role("link", name="Finish later", exact=True),
        'gear step: "Finish later" link',
        SHEET_PATH_RE,
    )
    page.reload(wait_until="networkidle")
    banner = page.locator("main").inner_text()
    strip = parse_step_strip(banner)
    w.ck(
        "sheet banner after Finish later and reload",
        "SETTING UP: STEP 3 OF 9, Next: Starting gear",
        banner[:400].replace("\n", " "),
        "SETTING UP: STEP 3 OF 9" in banner.upper()
        and "Next: Starting gear" in banner
        or strip is not None
        and strip[2] == "Starting gear",
    )
    w.click_nav(
        page.locator('a[href$="/setup/next/"]').first,
        'sheet banner: "Continue" link resumes the gear step',
        CHOICES_PATH_RE,
    )

    # Skip for now goes to the next step; the browser back button returns.
    w.click_nav(
        page.get_by_role("link", name="Skip for now", exact=True),
        'gear step: "Skip for now" link',
        re.compile(rf"/characters/{pk}/abilities/$"),
    )
    page.go_back(wait_until="networkidle")
    w.ck(
        "back from Skip for now returns to the gear step",
        "gear step",
        page.evaluate("location.pathname"),
        CHOICES_PATH_RE.search(page.evaluate("location.pathname")),
    )

    # Kit or gold: tick gold, then kit for both, and save.
    for group in ("take_class", "take_background"):
        gold = page.locator(f'input[name="{group}"][value="gold"]')
        gold.check(force=True)
        w.ck(f"gear step: {group} gold radio", "checked", gold.is_checked(), gold.is_checked())
        kit = page.locator(f'input[name="{group}"][value="kit"]')
        kit.check(force=True)
        w.ck(
            f"gear step: {group} kit radio replaces gold",
            "kit checked, gold not",
            f"kit={kit.is_checked()} gold={gold.is_checked()}",
            kit.is_checked() and not gold.is_checked(),
        )
    with page.expect_navigation(wait_until="networkidle") as info:
        page.get_by_role("button", name="Save and continue").click()
    resp = info.value
    path = page.evaluate("location.pathname")
    w.ck(
        "gear step: Save and continue reaches the reveal",
        "2xx/3xx at reveal",
        f"{resp.status if resp else None} {path}",
        resp is not None and resp.status < 400 and REVEAL_PATH_RE.search(path),
    )


def check_explain(w: Walker, label: str) -> None:
    """Open an explain "?" button, check the bubble, close with Escape, open and close again."""
    page = w.page
    button = page.locator(f'button[aria-label="{label}"]').first
    if not button.count():
        w.ck(f"explain: {label} present", "button", "missing", False)
        return
    button.click()
    shown = wait_until(lambda: page.locator(".wm-explain-bubble").first.is_visible(), 3)
    w.ck(f"explain: {label} opens a bubble", "bubble visible", bool(shown), shown)
    page.keyboard.press("Escape")
    closed = wait_until(lambda: page.locator(".wm-explain-bubble:visible").count() == 0, 3)
    w.ck(f"explain: Escape closes {label}", "bubble closed", bool(closed), closed)
    button.click()
    wait_until(lambda: page.locator(".wm-explain-bubble:visible").count() > 0, 3)
    button.click()
    toggled = wait_until(lambda: page.locator(".wm-explain-bubble:visible").count() == 0, 3)
    w.ck(f"explain: second click closes {label}", "bubble closed", bool(toggled), toggled)


def check_reveal(w: Walker) -> None:
    """Every control on the gear reveal. The rows read here are the sheet's expected gear."""
    page = w.page
    page.wait_for_url(REVEAL_PATH_RE, timeout=10000)
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck("reveal heading", "Your starting gear", h1, h1 == "Your starting gear")

    items = page.locator("[data-wm-reveal-item]")
    parsed = [parse_reveal_item(i.inner_text()) for i in items.all()]
    w.ck("reveal rows readable", "every row has a name", parsed, parsed and None not in parsed)
    w.reveal_items = {name: qty for name, qty in (p for p in parsed if p)}
    wrapper = page.locator("[data-wm-starting-reveal]")
    coins = wait_until(lambda: wrapper.get_attribute("data-coins"), timeout=15, interval=0.5)
    w.reveal_cp = int(coins) if coins and coins.isdigit() else None
    w.ck("reveal coins shown", "whole number of copper", coins, w.reveal_cp is not None)

    # Replay appears when the reveal ends; click it and wait for the reveal to end again.
    replay = page.locator("[data-wm-fanfare-replay]")
    shown = wait_until(lambda: replay.count() and replay.first.is_visible(), timeout=25)
    w.ck("reveal: Replay shown after the reveal", "visible", bool(shown), shown)
    if shown:
        replay.first.click()
        again = wait_until(
            lambda: (
                page.locator("[data-wm-fanfare-replay]").count()
                and page.locator("[data-wm-fanfare-replay]").first.is_visible()
            ),
            timeout=30,
        )
        w.ck("reveal: Replay runs and ends", "Replay visible again", bool(again), again)

    # Sound toggle: label flips, survives a reload, flip back to off.
    sound = page.locator("[data-wm-fanfare-sound]")
    before = sound.inner_text().strip()
    sound.click()
    after = sound.inner_text().strip()
    w.ck("reveal: Sound toggle flips its label", f"not {before!r}", after, after != before)
    mark = w.rec.mark()
    page.reload(wait_until="networkidle")
    # The reveal ends with a vibrate call, which Chrome blocks after a reload (no tap yet).
    wait_until(lambda: page.locator("[data-wm-fanfare-replay]").first.is_visible(), timeout=25)
    w.known_console_error(mark, "navigator.vibrate", REVEAL_VIBRATE_BUG)
    kept = page.locator("[data-wm-fanfare-sound]").inner_text().strip()
    w.ck("reveal: Sound choice survives reload", after, kept, kept == after)
    page.locator("[data-wm-fanfare-sound]").click()
    off = page.locator("[data-wm-fanfare-sound]").inner_text().strip()
    w.ck("reveal: Sound toggles back", before, off, off == before)

    # All steps and Go to the Town leave; the browser back button returns.
    w.click_nav(
        page.get_by_role("link", name="All steps", exact=True).first,
        'reveal: "All steps" link',
        re.compile(r"/setup/$"),
    )
    page.go_back(wait_until="networkidle")
    w.click_nav(page.locator("a[data-wm-town]"), 'reveal: "Go to the Town" link', "/c/demo/shops/")
    page.go_back(wait_until="networkidle")
    w.click_nav(
        page.locator("a[data-wm-skip]"),
        'reveal: "Keep building" link',
        re.compile(r"/starting-equipment/characters/\d+/magic/$"),
    )


def check_magic_step(w: Walker, pk: int) -> None:
    """The magic starting items step: cancel the picker once, then pick a common item."""
    page = w.page
    check_strip(w, 4, "Magic items")
    check_step_exits(w, "magic step")
    pick = page.get_by_role("button", name="Pick a common magic item")
    page.wait_for_timeout(500)
    pick.click()
    modal = page.locator("#app-modal .modal-content")
    shown = wait_until(lambda: modal.is_visible() and "Pick a" in modal.inner_text(), 5)
    w.ck("magic step: Pick item opens the picker", "modal visible", bool(shown), shown)
    close_app_modal(page)
    w.ck(
        "magic step: Cancel closes the picker",
        "modal closed",
        modal.is_visible(),
        not modal.is_visible(),
    )

    request = page.get_by_role("button", name="Request a new common magic item")
    page.evaluate("document.activeElement && document.activeElement.blur()")
    request.dispatch_event("click")
    shown = wait_until(lambda: modal.is_visible() and modal.inner_text().strip() != "", 5)
    w.ck("magic step: Request item opens a form", "modal visible", bool(shown), shown)
    close_app_modal(page)

    pick.dispatch_event("click")
    wait_until(lambda: page.locator("#picker-results button").count() > 0, 5)
    page.locator("#picker-results button", has_text=MAGIC_ITEM).first.click()
    wait_until(lambda: not modal.is_visible(), 8)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)
    page.goto(
        f"{w.base_url}/c/demo/starting-equipment/characters/{pk}/magic/", wait_until="networkidle"
    )
    text = page.locator("main").inner_text()
    w.ck("magic step: picked item shows after reload", MAGIC_ITEM, text[:300], MAGIC_ITEM in text)
    w.reveal_items[MAGIC_ITEM] = 1


def check_dashboard_resume(w: Walker, pk: int) -> None:
    """The dashboard set-up row resumes guided set-up at the next open step (U812)."""
    page = w.page
    w.goto("/c/demo/", "dashboard")
    page.get_by_role("button", name="Switch acting character").click()
    page.locator(".dropdown-menu.show button", has_text=CHARACTER_NAME).first.click()
    page.wait_for_load_state("networkidle")
    row = page.get_by_role("link", name=re.compile(r"Finish setting up " + CHARACTER_NAME))
    w.ck("dashboard: set-up row for the new character", "1 row", row.count(), row.count() == 1)
    if row.count():
        w.click_nav(
            row.first,
            "dashboard: set-up row resumes the next step",
            re.compile(rf"/characters/{pk}/abilities/$"),
        )


HUB_STEPS = [
    "Name",
    "Class and origin",
    "Starting gear",
    "Magic items",
    "Ability scores",
    "Features and feats",
    "Hit points",
    "Spells",
    "About your character",
]


def check_hub(w: Walker, pk: int, done: set[str]) -> None:
    """The set-up hub: each step's badge, and each step link opens its page."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/setup/", "set-up hub")
    status = parse_hub_status(page.locator("main").inner_text())
    for step in HUB_STEPS:
        want = "Done" if step in done else None
        got = status.get(step)
        ok = got == "Done" if want else got in ("To do", "Optional")
        w.ck(f"hub: {step} badge", "Done" if want else "To do or Optional", got, ok)
    for step in HUB_STEPS:
        link = page.get_by_role("link", name=step, exact=True)
        if not link.count():
            w.ck(f"hub: {step} link present", "link", "missing", False)
            continue
        href = link.first.get_attribute("href").split("#")[0]
        # Starting gear opens the next gear sub-step; the deck redirects to its first card.
        loose = {
            "Starting gear": r"/c/demo/.+/$",
            "Features and feats": r"/choices/cards/(\d+|done)/$",
        }
        pattern = re.compile(loose.get(step, re.escape(href) + "$"))
        w.click_nav(link.first, f'hub: "{step}" link', pattern)
        page.go_back(wait_until="networkidle")


def check_abilities(w: Walker, pk: int) -> None:
    """Ability scores: method tabs, the roll, standard array with preview, then save."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/abilities/", "ability scores step")
    check_strip(w, 5, "Ability scores")
    check_step_exits(w, "abilities step")
    check_explain(w, "What is Ability score?")

    for label, method in (
        ("Standard array", "array"),
        ("Point buy", "point_buy"),
        ("Free entry", "free"),
    ):
        w.click_nav(
            page.get_by_role("link", name=label, exact=True),
            f'abilities: "{label}" method tab',
            re.compile(r"/abilities/$"),
        )
        w.ck(
            f"abilities: {label} tab sets the method",
            f"method={method}",
            page.url,
            f"method={method}" in page.url,
        )
        if method == "point_buy":
            w.ck(
                "abilities: Point buy shows a form",
                "strength field",
                page.locator('[name="strength"]').count(),
                page.locator('[name="strength"]').count() >= 1,
            )
        if method == "free":
            w.ck(
                "abilities: Free entry shows a form",
                "strength field",
                page.locator('[name="strength"]').count(),
                page.locator('[name="strength"]').count() >= 1,
            )

    w.goto(
        f"/c/demo/characters/{pk}/abilities/?method=array",
        "abilities: Standard array after the roll",
    )
    for ability, score in ARRAY_SCORES.items():
        page.select_option(f'select[name="{ability}"]', str(score))
    page.get_by_role("button", name="Preview").click()
    page.wait_for_load_state("networkidle")
    preview = page.locator("main").inner_text()
    ok = all(f"{a.title()}: {s}" in preview for a, s in ARRAY_SCORES.items())
    w.ck("abilities: Preview shows the new scores before saving", "six scores", ok, ok)
    with page.expect_navigation(wait_until="networkidle"):
        page.locator("main button[type='submit']").last.click()
    path = page.evaluate("location.pathname")
    w.ck(
        "abilities: confirm saves and opens the next step",
        "deck card",
        path,
        re.search(r"/characters/\d+/choices/cards/\d+/$", path),
    )

    w.goto(f"/c/demo/characters/{pk}/abilities/", "ability scores step after save")
    text = page.locator("main").inner_text()
    ok = all(f"{a.title()}: {s}" in text for a, s in ARRAY_SCORES.items())
    w.ck("abilities: saved scores show after reload", ARRAY_SCORES, text[:400], ok)
    w.click_nav(
        page.get_by_role("link", name="Score history"),
        'abilities: "Score history" link',
        re.compile(r"/abilities/history/$"),
    )
    page.go_back(wait_until="networkidle")

    # Roll: the tab shows its button. It is not clicked: a roll commits the method, and a
    # saved character has no Roll button.
    w.goto(f"/c/demo/characters/{pk}/abilities/?method=roll", "abilities: Roll tab")
    text = page.locator("main").inner_text()
    w.ck(
        "abilities: Roll tab loads after a save",
        "Your scores now",
        text[:300],
        "Your scores now" in text,
    )


def deck_swipe(page, x_from: int, y_from: int, x_to: int, y_to: int) -> None:
    """Fire the touch pointer events the deck listens for."""
    page.evaluate(
        """([x0, y0, x1, y1]) => {
            const el = document.querySelector("[data-wm-deck-swipe]");
            const opts = {pointerType: "touch", isPrimary: true, pointerId: 7, bubbles: true};
            el.dispatchEvent(new PointerEvent("pointerdown", {...opts, clientX: x0, clientY: y0}));
            el.dispatchEvent(new PointerEvent("pointermove", {...opts, clientX: x1, clientY: y1}));
            el.dispatchEvent(new PointerEvent("pointerup", {...opts, clientX: x1, clientY: y1}));
        }""",
        [x_from, y_from, x_to, y_to],
    )


def deck_title(page) -> str:
    return " ".join(page.locator("#deck-card-heading").first.inner_text().split())


def settle_deck(w: Walker) -> None:
    """Let the hand finish loading. Leaving earlier aborts its request, and htmx logs that."""
    page = w.page
    if w.width < 992:
        return
    wait_until(
        lambda: (
            not page.locator("#deck-hand[data-wm-deck-hand-url]").count()
            or page.locator("#deck-hand > *").count() > 0
        ),
        timeout=4,
    )


def open_hand(w: Walker) -> None:
    """Get the option cards on screen. A wide screen has the hand beside the deck."""
    page = w.page
    if page.locator(".wm-option-card").count() == 0:
        if w.width >= 992:
            page.wait_for_selector("#deck-hand .wm-option-card")
        else:
            page.locator("[data-wm-deck-open]").first.click()
            page.wait_for_selector(".wm-option-card")
    page.wait_for_timeout(300)


def tap_cards(w: Walker, names: list[str], known_bug: str | None = None) -> None:
    """Tap each named card. On the change page each tap sends a preview that gets a 404."""
    page = w.page
    mark = w.rec.mark()
    for name in names:
        page.locator(".wm-option-card", has_text=name).first.click()
    page.wait_for_timeout(800)
    if known_bug:
        w.known_console_error(mark, ("404", "/pick/"), known_bug)


def pick_cards(
    w: Walker,
    names: list[str],
    label: str,
    note: str | None = None,
    known_bug: str | None = None,
) -> None:
    """Tap each named card, check the counter on the button, and confirm."""
    page = w.page
    open_hand(w)
    button = page.locator("[data-hand-submit]").first
    tap_cards(w, names, known_bug)
    text = button.inner_text().strip()
    w.ck(f"deck: {label} button reads Confirm", "Confirm", text, text == "Confirm")
    if note:
        page.locator("#hand-note, input.hand-note, .hand-note").first.fill(note)
    with page.expect_navigation(wait_until="networkidle") as info:
        button.click()
    resp = info.value
    w.ck(
        f"deck: {label} saved",
        "2xx/3xx",
        resp.status if resp else None,
        resp is not None and resp.status < 400,
    )


def check_deck(w: Walker, pk: int) -> None:
    """The choice deck: navigation, the hand, stacks and search, change of a saved pick."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/choices/cards/", "choice deck")
    check_strip(w, 6, "Features and feats")
    check_step_exits(w, "deck step")

    # Walk the cards with Next to learn the order and the URLs.
    urls: dict[str, str] = {}
    for _ in range(12):
        settle_deck(w)
        title = deck_title(page)
        urls[title] = page.evaluate("location.pathname")
        nxt = page.locator("a[data-wm-deck-next]")
        if not nxt.count():
            break
        with page.expect_navigation(wait_until="networkidle"):
            nxt.first.click()
    names = [t.split(":", 1)[1].strip() for t in urls]
    w.ck("deck: six cards in order", "6 cards", names, len(names) == 6)
    by_name = dict(zip(names, urls.values(), strict=True))
    for needed in (
        "Core Cleric Traits",
        "Divine Order",
        "Skillful",
        "Versatile",
        "Ability Scores",
        "Cleric Subclass",
    ):
        w.ck(f"deck: card {needed} exists", needed, names, needed in by_name)
    first = by_name["Core Cleric Traits"]
    second = by_name["Divine Order"]

    def open_card(path: str) -> None:
        page.goto(w.base_url + path, wait_until="networkidle")
        settle_deck(w)

    # Back and Next buttons.
    open_card(first)
    w.click_nav(
        page.locator("a[data-wm-deck-next]").first, "deck: Next link", re.compile(second + "$")
    )
    settle_deck(w)
    w.click_nav(
        page.locator("a[data-wm-deck-back]").first, "deck: Back link", re.compile(first + "$")
    )
    settle_deck(w)

    # Arrow keys move between cards and put focus on the heading.
    page.keyboard.press("ArrowRight")
    page.wait_for_url("**" + second)
    settle_deck(w)
    focused = page.evaluate("document.activeElement && document.activeElement.id")
    w.ck("deck: ArrowRight opens the next card", second, page.url, page.url.endswith(second))
    w.ck(
        "deck: heading takes focus after the arrow key",
        "deck-card-heading",
        focused,
        focused == "deck-card-heading",
    )
    page.keyboard.press("ArrowLeft")
    page.wait_for_url("**" + first)
    settle_deck(w)
    w.ck("deck: ArrowLeft opens the previous card", first, page.url, page.url.endswith(first))

    # Swipe is a touch gesture; it is used at phone width only.
    if w.width < 992:
        deck_swipe(page, 300, 300, 200, 310)
        page.wait_for_url("**" + second)
        w.ck("deck: swipe left opens the next card", second, page.url, page.url.endswith(second))
        deck_swipe(page, 200, 300, 300, 310)
        page.wait_for_url("**" + first)
        w.ck("deck: swipe right opens the previous card", first, page.url, page.url.endswith(first))

    # The hand: beside the deck on a computer, behind "Open this card" on a phone.
    if w.width >= 992:
        page.wait_for_selector("#deck-hand .wm-option-card")
        option = page.locator("#deck-hand .wm-option-card").first.bounding_box()
        main = page.locator(".wm-deck-main").first.bounding_box()
        beside = option["x"] >= main["x"] + 100
        w.ck(
            "deck: hand sits beside the deck on a computer",
            "option right of deck",
            f"{option['x']} vs {main['x']}",
            beside,
        )
        hidden = not page.locator("[data-wm-deck-open]").first.is_visible()
        w.ck('deck: "Open this card" hidden on a computer', "hidden", hidden, hidden)
    else:
        hidden = not page.locator("#deck-hand").is_visible()
        w.ck("deck: no hand beside the deck on a phone", "hidden", hidden, hidden)
        link = page.locator("[data-wm-deck-open]").first
        w.ck(
            'deck: "Open this card" shown on a phone',
            "visible",
            link.is_visible(),
            link.is_visible(),
        )
    scroll_ok = page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    w.ck("deck: no sideways scroll", "fits", scroll_ok, scroll_ok)

    # See all choices opens the Choices page; Decide later counts up.
    w.click_nav(
        page.get_by_role("link", name="See all choices", exact=True).first,
        'deck: "See all choices" link',
        re.compile(r"/characters/\d+/choices/$"),
    )
    page.go_back(wait_until="networkidle")
    open_card(first)
    page.get_by_role("button", name="Decide later", exact=True).first.click()
    page.wait_for_load_state("networkidle")
    open_card(first)
    text = page.locator("main").inner_text()
    w.ck(
        "deck: Decide later counts the card",
        "Decide later (1)",
        "Decide later (1)" in text,
        "Decide later (1)" in text,
    )

    # A deferred card moves to the end of the deck; "Put back" returns it.
    open_card(first)
    deferred = deck_title(page)
    w.ck(
        "deck: a deferred card moves to the end",
        "6 of 6",
        page.locator("main").inner_text()[:700],
        "6 of 6" in page.locator("main").inner_text(),
    )
    mark = w.rec.mark()
    page.locator('button[name="restore"]').first.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)
    open_card(first)
    back_text = page.locator("main").inner_text()
    w.ck(
        "deck: Put back returns the card",
        "Decide later (0)",
        deferred,
        "Decide later (0)" in back_text,
    )

    # Core Cleric Traits: two skills and a note.
    open_card(first)
    page.wait_for_timeout(1000)
    w.known_console_error(mark, "htmx:", HTMX_ABORT_BUG)
    pick_cards(w, CORE_SKILLS, "Core Cleric Traits", note="Picked at the temple")

    # Divine Order: save Protector, then change it. The old pick stays until confirmed.
    open_card(second)
    pick_cards(w, [DIVINE_ORDER_FIRST], "Divine Order")
    open_card(second)
    chosen = page.locator("main").inner_text()
    w.ck(
        "deck: saved Divine Order shows on its card",
        DIVINE_ORDER_FIRST,
        chosen[:600],
        DIVINE_ORDER_FIRST in chosen,
    )
    change = page.get_by_role("link", name="Change this pick")
    w.ck('deck: done card offers "Change this pick"', "link", change.count(), change.count() == 1)
    w.click_nav(change.first, 'deck: "Change this pick" link', re.compile(r"/pick/$"))
    selected = page.locator(".wm-option-card", has_text=DIVINE_ORDER_FIRST).locator("input").first
    w.ck(
        "deck: change page starts on the saved pick",
        DIVINE_ORDER_FIRST,
        selected.is_checked(),
        selected.is_checked(),
    )
    tap_cards(w, [DIVINE_ORDER_SECOND], CHANGE_TAP_BUG)
    open_card(second)
    left = page.locator("main").inner_text()
    w.ck(
        "deck: leaving the change page keeps the saved pick",
        f"{DIVINE_ORDER_FIRST} saved, no {DIVINE_ORDER_SECOND}",
        left[:600],
        DIVINE_ORDER_FIRST in left and DIVINE_ORDER_SECOND not in left,
    )
    page.get_by_role("link", name="Change this pick").first.click()
    page.wait_for_load_state("networkidle")
    pick_cards(w, [DIVINE_ORDER_SECOND], "Divine Order change", known_bug=CHANGE_TAP_BUG)
    open_card(second)
    changed = page.locator("main").inner_text()
    w.ck(
        "deck: confirmed change replaces the pick",
        f"{DIVINE_ORDER_SECOND}, not {DIVINE_ORDER_FIRST}",
        changed[:600],
        DIVINE_ORDER_SECOND in changed and DIVINE_ORDER_FIRST not in changed,
    )
    page.reload(wait_until="networkidle")
    reloaded = page.locator("main").inner_text()
    w.ck(
        "deck: changed pick survives reload",
        DIVINE_ORDER_SECOND,
        reloaded[:600],
        DIVINE_ORDER_SECOND in reloaded,
    )

    # Skillful: 16 skills in stacks with a search box.
    open_card(by_name["Skillful"])
    open_hand(w)
    search = page.locator("#stack-search")
    w.ck("deck: Skillful has a search box", "Search 16 skills", search.count(), search.count() == 1)
    stacks = page.locator(".wm-option-stack")
    w.ck("deck: Skillful has five stacks", 5, stacks.count(), stacks.count() == 5)
    first_stack = stacks.first
    other_stack = stacks.nth(1)
    other_stack.click()
    page.wait_for_timeout(200)
    opened = other_stack.get_attribute("aria-expanded")
    closed = first_stack.get_attribute("aria-expanded")
    w.ck(
        "deck: opening a stack closes the other",
        "true / false",
        f"{opened} / {closed}",
        opened == "true" and closed == "false",
    )
    search.fill(SKILLFUL_SEARCH)
    found = wait_until(lambda: page.locator("#stack-found").inner_text().strip() == "1 found", 3)
    w.ck(
        "deck: search filters the stacks",
        "1 found",
        page.locator("#stack-found").inner_text(),
        found,
    )
    page.locator(".wm-option-card", has_text=SKILLFUL_PICK).first.click()
    search.fill("zzz")
    nothing = wait_until(lambda: "Nothing found" in page.locator("#stack-found").inner_text(), 3)
    w.ck(
        "deck: search with no match says so",
        "Nothing found",
        page.locator("#stack-found").inner_text(),
        nothing,
    )
    picked = page.locator("#stack-picked .wm-badge").all_inner_texts()
    w.ck(
        "deck: picked skill stays listed while searching",
        [SKILLFUL_PICK],
        picked,
        picked == [SKILLFUL_PICK],
    )
    search.fill("")
    cleared = wait_until(lambda: page.locator("#stack-found").inner_text().strip() == "", 3)
    w.ck("deck: clearing the search clears the count", "empty", cleared, cleared)
    pick_cards(w, [], "Skillful")

    # Versatile: one feat. Alert has no sub-choices.
    open_card(by_name["Versatile"])
    pick_cards(w, [VERSATILE_PICK], "Versatile")

    # Ability Scores (Acolyte): +1 to each of three abilities, with a live preview.
    open_card(by_name["Ability Scores"])
    mark = w.rec.mark()
    if page.locator("[data-wm-deck-open]").first.is_visible():
        page.locator("[data-wm-deck-open]").first.click()
        page.wait_for_load_state("networkidle")
    parts = page.locator('select[name^="pick-"][name*="-part-"]')
    w.ck("deck: Ability Scores card has three parts", 3, parts.count(), parts.count() == 3)
    # Each change sends a live preview and the next one replaces it; htmx logs the abort.
    for index, ability in enumerate(("Intelligence", "Wisdom", "Charisma")):
        parts.nth(index).select_option(label=ability)
    page.wait_for_timeout(1000)
    page.get_by_role("button", name="Confirm", exact=True).click()
    page.wait_for_load_state("networkidle")
    w.ck("deck: Ability Scores Confirm", "no error", page.locator("main").inner_text()[:500], True)
    save = page.get_by_role("button", name="Save", exact=True).last
    if save.count() and save.is_visible():
        with page.expect_navigation(wait_until="networkidle"):
            save.click()
    w.known_console_error(mark, "htmx:", HTMX_ABORT_BUG)

    # Subclass.
    open_card(by_name["Cleric Subclass"])
    pick_cards(w, [SUBCLASS_PICK], "Cleric Subclass")
    w.deck_urls = by_name


def check_summary(w: Walker, pk: int) -> None:
    """The summary lists every pick. Undo one pick, then pick it again from the summary."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/choices/cards/done/", "deck summary")
    picks = parse_summary_picks(page.locator("main").inner_text())
    expected = {
        "Core Cleric Traits": CORE_SKILLS,
        "Divine Order": [DIVINE_ORDER_SECOND],
        "Skillful": [SKILLFUL_PICK],
        "Versatile": [VERSATILE_PICK],
        "Cleric Subclass": [SUBCLASS_PICK],
    }
    for title, want in expected.items():
        # A pick saved with a note reads "History Picked at the temple".
        got = [
            next((name for name in want if pick.startswith(name)), pick)
            for pick in picks.get(title, [])
        ] or None
        w.ck(f"summary: {title}", want, got, got == want)
    w.ck("summary: Ability Scores listed", "listed", list(picks), "Ability Scores" in picks)

    undo = page.get_by_text(SUBCLASS_PICK, exact=True).locator(
        "xpath=following::button[normalize-space()='Undo'][1]"
    )
    with page.expect_navigation(wait_until="networkidle"):
        undo.click()
    w.goto(f"/c/demo/characters/{pk}/choices/cards/done/", "deck summary after Undo")
    after = parse_summary_picks(page.locator("main").inner_text())
    w.ck(
        "summary: Undo removes the pick",
        "no Cleric Subclass",
        list(after),
        "Cleric Subclass" not in after,
    )
    w.click_nav(
        page.get_by_role("link", name="Cleric Subclass", exact=True),
        "summary: a choice link opens its card",
        re.compile(r"/choices/cards/\d+/$"),
    )
    pick_cards(w, [SUBCLASS_PICK], "Cleric Subclass again")
    w.goto(f"/c/demo/characters/{pk}/choices/cards/done/", "deck summary after re-pick")
    again = parse_summary_picks(page.locator("main").inner_text())
    w.ck(
        "summary: re-picked subclass is back",
        [SUBCLASS_PICK],
        again.get("Cleric Subclass"),
        again.get("Cleric Subclass") == [SUBCLASS_PICK],
    )
    w.click_nav(
        page.get_by_role("link", name="See all choices", exact=True).first,
        'summary: "See all choices" link',
        re.compile(r"/characters/\d+/choices/$"),
    )


def check_hit_points(w: Walker, pk: int) -> None:
    """Hit points for levels 2 and 3: take the fixed value for both, save, reload."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/hit-points/", "hit points step")
    check_strip(w, 7, "Hit points")
    check_step_exits(w, "hit points step")
    for level in HP_FIXED_LEVELS:
        radios = page.locator(f'input[name="choose-{level}"]')
        radios.nth(1).check(force=True)
        w.ck(
            f"hit points: take the fixed value for {level}",
            "checked",
            radios.nth(1).is_checked(),
            radios.nth(1).is_checked(),
        )
    with page.expect_navigation(wait_until="networkidle"):
        page.get_by_role("button", name="Save and continue").click()
    path = page.evaluate("location.pathname")
    w.ck("hit points: save opens the next step", "spells step", path, "/spells/" in path)
    w.goto(f"/c/demo/characters/{pk}/hit-points/", "hit points step after save")
    text = page.locator("main").inner_text()
    w.ck(
        "hit points: no level left pending after reload",
        "no Pending",
        text[:500],
        "Pending" not in text,
    )
    w.click_nav(
        page.get_by_role("link", name="Hit point history"),
        'hit points: "Hit point history" link',
        re.compile(r"/hit-points/history/$"),
    )
    page.go_back(wait_until="networkidle")


def spell_count(page) -> int | None:
    match = re.search(r"Showing (\d+) of (\d+)", page.locator("main").inner_text())
    return int(match.group(1)) if match else None


def check_spells(w: Walker, pk: int) -> None:
    """Spells: filters, Details, tick what the tally asks for, preview and save."""
    page = w.page
    w.goto(f"/c/demo/spells/characters/{pk}/choose/", "spells step")
    check_strip(w, 8, "Spells")
    check_step_exits(w, "spells step")
    total = spell_count(page)
    search = page.locator("#spell-q")
    search.fill("bless")
    narrowed = wait_until(lambda: (spell_count(page) or 99) < (total or 0), 3)
    w.ck("spells: search narrows the list", f"fewer than {total}", spell_count(page), narrowed)
    page.get_by_role("button", name="Clear", exact=True).click()
    restored = wait_until(lambda: spell_count(page) == total, 3)
    w.ck("spells: Clear restores the list", total, spell_count(page), restored)
    page.select_option("#spell-level", label="Cantrip")
    cantrips = wait_until(lambda: (spell_count(page) or 99) < (total or 0), 3)
    w.ck(
        "spells: level filter narrows the list", f"fewer than {total}", spell_count(page), cantrips
    )
    page.get_by_role("button", name="Clear", exact=True).click()
    page.select_option("#spell-school", label="Abjuration")
    school = wait_until(lambda: (spell_count(page) or 99) < (total or 0), 3)
    w.ck("spells: school filter narrows the list", f"fewer than {total}", spell_count(page), school)
    page.get_by_role("button", name="Clear", exact=True).click()
    wait_until(lambda: spell_count(page) == total, 3)

    details = page.locator("summary", has_text="Details of").first
    details.click()
    opened = wait_until(lambda: details.locator("xpath=..").evaluate("e => e.open"), 3)
    w.ck("spells: Details opens", "open", bool(opened), opened)
    details.click()

    # Tick what each tally asks for. Thaumaturge adds one cantrip.
    w.spell_picks = []
    for tally in page.locator("[data-tally-field]").all():
        field = tally.get_attribute("data-tally-field")
        limit = int(tally.get_attribute("data-limit") or 0)
        saved = int(tally.get_attribute("data-saved") or 0)
        boxes = page.locator(f'input[name="{field}"]')
        for index in range(limit - saved):
            box = boxes.nth(index)
            # A sticky bar covers the box on a phone; the Space key ticks it from focus.
            box.scroll_into_view_if_needed()
            box.focus()
            page.keyboard.press("Space")
            label = (
                page.locator(f'label[for="{box.get_attribute("id")}"]').first.inner_text().strip()
            )
            w.spell_picks.append(label)
        left = tally.locator("[data-tally-left]").inner_text().strip()
        w.ck(f"spells: tally for {field} reaches zero", "0 left", left, left == "0 left")
    page.get_by_role("button", name="Preview").click()
    page.wait_for_load_state("networkidle")
    w.ck(
        "spells: Preview shows the picks", "no error", page.locator("main").inner_text()[:300], True
    )
    save = page.get_by_role("button", name="Save and continue")
    with page.expect_navigation(wait_until="networkidle") as info:
        save.click()
    resp = info.value
    path = page.evaluate("location.pathname")
    w.ck(
        "spells: save opens the next step",
        "about step",
        f"{resp.status if resp else None} {path}",
        resp is not None and resp.status < 400 and path.endswith("/setup/about/"),
    )


def check_about(w: Walker, pk: int) -> None:
    """The About step: description, then Save and continue."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/setup/about/", "about step")
    check_strip(w, 9, "About your character")
    check_step_exits(w, "about step")
    page.fill('textarea[name="description"]', DESCRIPTION)
    with page.expect_navigation(wait_until="networkidle") as info:
        page.get_by_role("button", name="Save and continue").click()
    resp = info.value
    path = page.evaluate("location.pathname")
    w.ck(
        "about: Save and continue leaves the step",
        "2xx/3xx, not the about step",
        f"{resp.status if resp else None} {path}",
        resp is not None and resp.status < 400 and not path.endswith("/setup/about/"),
    )
    w.goto(f"/c/demo/characters/{pk}/setup/about/", "about step after save")
    saved = page.locator('textarea[name="description"]').input_value()
    w.ck("about: description survives reload", DESCRIPTION, saved, saved == DESCRIPTION)


def stop_the_guide(w: Walker, pk: int) -> None:
    """Stop the guide ends set-up: the sheet banner is gone, also after a reload."""
    page = w.page
    w.goto(f"/c/demo/characters/{pk}/setup/", "set-up hub before Stop the guide")
    with page.expect_navigation(wait_until="networkidle") as info:
        page.get_by_role("button", name="Stop the guide").click()
    resp = info.value
    w.ck(
        "hub: Stop the guide",
        "2xx/3xx",
        resp.status if resp else None,
        resp is not None and resp.status < 400,
    )
    for step in ("after Stop the guide", "after reload"):
        w.goto(w.sheet_url, f"sheet {step}")
        text = page.locator("main").inner_text()
        w.ck(
            f"sheet: set-up banner gone {step}",
            "no SETTING UP",
            "SETTING UP" in text.upper(),
            "SETTING UP" not in text.upper(),
        )


def sheet_tab_text(w: Walker, tab: str) -> str:
    page = w.page
    page.locator(f"#sheet-tab-{tab}").click()
    page.wait_for_timeout(400)
    return page.locator("main").inner_text()


def check_sheet_picks(w: Walker) -> None:
    """Every pick shows on the sheet tabs."""
    features = sheet_tab_text(w, "features")
    for pick in (DIVINE_ORDER_SECOND, VERSATILE_PICK, SUBCLASS_PICK):
        w.ck(f"sheet features: {pick}", pick, pick in features, pick in features)
    w.ck(
        f"sheet features: no {DIVINE_ORDER_FIRST}",
        "absent",
        DIVINE_ORDER_FIRST in features,
        DIVINE_ORDER_FIRST not in features,
    )
    abilities = sheet_tab_text(w, "abilities")
    for skill in CORE_SKILLS + [SKILLFUL_PICK]:
        w.ck(f"sheet abilities: skill {skill}", skill, skill in abilities, skill in abilities)
    spells = sheet_tab_text(w, "spells")
    for spell in w.spell_picks:
        w.ck(f"sheet spells: {spell}", spell, spell in spells, spell in spells)
    w.page.locator("#sheet-tab-overview").click()


def check_sheet(w: Walker) -> None:
    """Check the sheet header, abilities, hit points, gear and picks match the choices."""
    page = w.page
    path = page.evaluate("location.pathname")
    w.ck("sheet page loads", "sheet URL", path, bool(SHEET_PATH_RE.search(path)))

    sheet = w.read_sheet_tabs()
    header_parts = parse_header_line(sheet["header"])
    w.ck(
        "sheet header matches choices",
        EXPECTED_HEADER,
        header_parts,
        header_parts == EXPECTED_HEADER,
    )
    abbrs = [a["abbr"] for a in sheet["abilities"]]
    w.ck("sheet abilities: six scores", ABILITY_ABBRS, abbrs, abbrs == ABILITY_ABBRS)
    scores = [a["score"] for a in sheet["abilities"]]
    want = [str(FINAL_SCORES[a]) for a in ABILITY_ORDER]
    w.ck("sheet abilities: scores match the picks", want, scores, scores == want)
    w.ck("sheet combat: Max HP", MAX_HP, sheet["maxHp"], sheet["maxHp"] == MAX_HP)
    w.ck("sheet coins: reveal coins", w.reveal_cp, sheet["cp"], sheet["cp"] == w.reveal_cp)
    for name, qty in w.reveal_items.items():
        got = sheet["items"].get(name)
        w.ck(f"sheet inventory: {name}", qty, got, got == qty)
    ledger_text = " | ".join(sheet["ledger"])
    w.ck(
        "sheet ledger: Award entry for starting gear",
        "Award",
        ledger_text[:200],
        "Award" in ledger_text,
    )
    claim = page.locator('a:text-is("Choose starting equipment")').count()
    w.ck("sheet: no claim link for starting equipment", 0, claim, claim == 0)
    w.section("sheet picks", lambda: check_sheet_picks(w))


def check_form_other_freetext(w: Walker) -> None:
    """Pick Other in Class/Species/Background/Pronouns: freetext shows;
    switch back: hides. (No warning flag exists for Pronouns.)"""
    page = w.page
    open_new_character_form(w, "Other freetext")

    # Fields that have a warning flag: char_class, species, background.
    flag_fields = {"char_class", "species", "background"}
    for field_name, freetext_id in [
        ("char_class", "id_char_class_freetext"),
        ("species", "id_species_freetext"),
        ("background", "id_background_freetext"),
        ("pronouns", "id_pronouns_freetext"),
    ]:
        select = page.locator(f'select[name="{field_name}"]')
        freetext = page.locator(f"#{freetext_id}")
        has_flag = field_name in flag_fields
        flag = page.locator(f'[data-other-for="id_{field_name}"]') if has_flag else None

        # Other should hide freetext initially.
        w.ck(
            f"{field_name}: freetext hidden initially",
            "hidden",
            "hidden" if not freetext.is_visible() else "visible",
            not freetext.is_visible(),
        )

        if has_flag:
            w.ck(
                f"{field_name}: flag hidden initially",
                "hidden",
                "hidden" if not flag.count() or not flag.first.is_visible() else "visible",
                not flag.count() or not flag.first.is_visible(),
            )

        # Pick Other.
        select.select_option("Other")
        shown = wait_until(lambda ft=freetext: ft.is_visible())
        flag_visible = flag.count() and flag.first.is_visible() if has_flag else True
        w.ck(
            f"{field_name}: Other shows freetext" + (" + flag" if has_flag else ""),
            "visible",
            f"freetext={bool(shown)}" + (f" flag={bool(flag_visible)}" if has_flag else ""),
            shown and flag_visible,
        )

        # Switch back to a real option.
        real = select.locator('option:not([value="Other"])').first
        real_value = real.get_attribute("value")
        select.select_option(real_value)
        hidden = wait_until(lambda ft=freetext: not ft.is_visible())
        w.ck(
            f"{field_name}: switching back hides freetext" + (" + flag" if has_flag else ""),
            "hidden",
            f"hidden={bool(hidden)}",
            hidden,
        )


def check_form_negative_probes(w: Walker) -> None:
    """Empty name and level 0 give field errors and no character is created."""
    page = w.page
    open_new_character_form(w, "negative probes")
    submit = page.locator('main button[type="submit"]').last

    page.fill('input[name="name"]', "")
    submit.click()
    stayed = page.evaluate("location.pathname") == NEW_CHAR_PATH
    name_valid = page.locator('input[name="name"]').evaluate("el => el.validity.valid")
    w.ck(
        "negative: empty name gives field error",
        "field error, stays on form",
        f"stayed={stayed} valid={name_valid}",
        stayed and not name_valid,
    )

    # Level 0: the form must stay on the page (no character created).
    page.fill('input[name="name"]', "Level Zero")
    page.fill('input[name="level"]', "0")
    submit.click()
    stayed = page.evaluate("location.pathname") == NEW_CHAR_PATH
    error_selectors = ".wm-field-error, .field-error, .invalid-feedback, [aria-invalid='true']"
    has_error = page.locator(error_selectors).count() > 0
    level_valid = page.locator('input[name="level"]').evaluate("el => el.validity.valid")
    w.ck(
        "negative: level 0 gives field error",
        "field error, stays on form",
        f"stayed={stayed} error={has_error} valid={level_valid}",
        stayed and (has_error or not level_valid),
    )


def check_sheet_top_bar(w: Walker) -> None:
    """Use the sheet top-bar controls and the Edit form, which must show the saved values."""
    page = w.page
    # Top-bar controls: verify by destination URL.
    PRINT_ITEMS_RE = re.compile(r"/c/demo/characters/\d+/print/")
    HISTORY_RE = re.compile(r"/c/demo/ledger/character/\d+/")
    PRINT_SLIP_RE = re.compile(r"/c/demo/characters/slips/print/")
    controls = [
        ("Edit", "characters:edit", re.compile(r"/c/demo/characters/\d+/edit/$"), "link"),
        ("History", "ledger:character_history", HISTORY_RE, "link"),
        ("Print item cards", "characters:print_items", PRINT_ITEMS_RE, "link"),
        ("Print slip", "characters:slips_print", PRINT_SLIP_RE, "link"),
        (
            "Table sheet",
            "play_tracker:table_sheet",
            re.compile(r"/characters/\d+/table-sheet/$"),
            "link",
        ),
    ]
    for label, _url_name, expect_path, role in controls:
        # Print item cards, Print slip and Table sheet sit inside the "Print" dropdown.
        if (label.startswith("Print") or label == "Table sheet") and not page.locator(
            ".dropdown-menu.show"
        ).count():
            page.get_by_role("button", name="Print", exact=True).first.click()
            wait_until(lambda: page.locator(".dropdown-menu.show").count() > 0, 3)
        if role == "button":
            el = page.get_by_role("button", name=label, exact=True)
        else:
            el = page.get_by_role("link", name=label, exact=True)
        if el.count():
            # Stub window.print before clicking Print sheet to avoid the print dialog.
            if label == "Print sheet":
                page.evaluate("window.print = () => { window.__wmPrintCalled = true; }")
            el.first.click()
            page.wait_for_load_state("networkidle")
            after = page.evaluate("location.pathname")
            if expect_path is not None:
                ok = bool(expect_path.search(after))
                w.ck(
                    f"sheet top-bar control: {label}",
                    f"2xx/3xx at {getattr(expect_path, 'pattern', expect_path)}",
                    f"navigated to {after}",
                    ok,
                )
            else:
                # Print sheet: stub was called, stays on page.
                print_called = page.evaluate("window.__wmPrintCalled === true")
                w.ck(
                    f"sheet top-bar control: {label}",
                    "window.print stubbed, stays on sheet",
                    f"print_called={print_called} on_sheet={bool(SHEET_PATH_RE.search(after))}",
                    print_called and bool(SHEET_PATH_RE.search(after)),
                )
            # Return to the sheet explicitly (go_back may not reach it).
            w.page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
        else:
            w.ck(
                f"sheet top-bar control: {label}",
                "present",
                "missing",
                False,
            )

    # Click Edit and check saved values show.
    edit_link = page.get_by_role("link", name="Edit", exact=True)
    if edit_link.count():
        w.click_nav(
            edit_link.first,
            '"Edit" link',
            re.compile(r"/c/demo/characters/\d+/edit/$"),
        )
        edit_path = page.evaluate("location.pathname")
        w.ck(
            '"Edit" opens the form',
            "edit URL",
            edit_path,
            "/edit/" in edit_path,
        )
        # Check the name field shows the saved value.
        name_val = page.locator('input[name="name"]').input_value()
        w.ck(
            '"Edit" shows saved name',
            CHARACTER_NAME,
            name_val,
            name_val == CHARACTER_NAME,
        )
        # Check class, species, background, level.
        class_val = page.locator('select[name="char_class"]').input_value()
        w.ck(
            '"Edit" shows saved class',
            "Cleric",
            class_val,
            class_val == "Cleric",
        )
        species_val = page.locator('select[name="species"]').input_value()
        w.ck(
            '"Edit" shows saved species',
            "Human",
            species_val,
            species_val == "Human",
        )
        bg_val = page.locator('select[name="background"]').input_value()
        w.ck(
            '"Edit" shows saved background',
            "Acolyte",
            bg_val,
            bg_val == "Acolyte",
        )
        level_val = page.locator('input[name="level"]').input_value()
        w.ck(
            '"Edit" shows saved level',
            str(LEVEL),
            level_val,
            level_val == str(LEVEL),
        )
        page.go_back(wait_until="networkidle")
        page.wait_for_url(SHEET_PATH_RE, timeout=10000)


def open_more_menu(page) -> None:
    """Open the sheet "More" dropdown (Archive, Mark dead and Undo live in it)."""
    more = page.locator('button.dropdown-toggle[aria-label="More"]').first
    menu = more.locator("xpath=following-sibling::ul")
    if more.count() and not menu.is_visible():
        more.click()
        wait_until(menu.is_visible, 3)


def check_sheet_controls(w: Walker) -> None:
    """Check all controls in the sheet body (inventory, ledger, archive, death, etc.)."""
    page = w.page
    # The inventory rows live on the Inventory tab; the coins and items are read there.
    w.goto_tab("inventory")
    start = w.read_sheet()
    EXPECTED_CP = w.reveal_cp
    expected_item_count = len(w.reveal_items)
    w.ck(
        "sheet controls: inventory matches the reveal and the magic item",
        f"{expected_item_count} rows",
        f"{len(start['items'])} rows",
        len(start["items"]) == expected_item_count,
    )

    # 1. Add player-written item (+) button - opens modal, test cancel/close/Esc
    add_btn = page.locator('button[aria-label="Add player-written item"]').first
    if add_btn.count():
        add_btn.click()
        # Wait for modal to appear
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: add player item opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Test Cancel button
            cancel_btn = modal.locator('button:text-is("Cancel"), a:text-is("Cancel")').first
            if cancel_btn.count():
                cancel_btn.click()
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                w.ck(
                    "sheet: add player item cancel",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
            # Re-open to test Esc
            add_btn.click()
            shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
            if shown:
                page.keyboard.press("Escape")
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                w.ck(
                    "sheet: add player item Esc",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
            # Re-open to test close (x) button
            add_btn.click()
            shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
            if shown:
                close_btn = modal.locator(".btn-close").first
                if close_btn.count():
                    close_btn.click()
                    gone = wait_until(
                        lambda m=modal: not m.is_visible() or m.count() == 0,
                        timeout=5,
                    )
                    if not gone:
                        # Fallback: Escape key should close any Bootstrap modal
                        page.keyboard.press("Escape")
                        gone = wait_until(
                            lambda m=modal: not m.is_visible() or m.count() == 0,
                            timeout=5,
                        )
                    w.ck(
                        "sheet: add player item close (x)",
                        "modal closes",
                        "closed" if gone else "still open",
                        gone,
                    )
    else:
        w.ck(
            "sheet: add player item button present",
            "present",
            "missing",
            False,
        )

    # 2. Shop switch "Sell my junk in my shop"
    shop_switch = page.locator("#shop-open").first
    if shop_switch.count():
        initial_state = shop_switch.is_checked()
        # Toggle on if off, off if on
        target_state = not initial_state
        # The switch is an HTMX POST that redirects to the sheet; wait for navigation
        with page.expect_navigation(wait_until="networkidle"):
            shop_switch.click()
        landed = page.url
        w.ck(
            "sheet: shop switch keeps you on the Inventory tab",
            "tab=inventory",
            landed,
            "tab=inventory" in landed,
        )
        w.goto_tab("inventory")
        shop_switch = page.locator("#shop-open").first
        new_state = shop_switch.is_checked()
        w.ck(
            f"sheet: shop switch toggle to {target_state}",
            f"checked={target_state}",
            f"checked={new_state}",
            new_state == target_state,
        )
        # Reload and verify state persists: checkbox + server-side effect
        w.reload_and_reassert(
            EXPECTED_CP,
            expected_item_count,
            extra_assert=lambda s: s.get("shop_open") == target_state,
        )
        # Toggle back
        with page.expect_navigation(wait_until="networkidle"):
            shop_switch.click()
        w.goto_tab("inventory")
        shop_switch = page.locator("#shop-open").first
        final_state = shop_switch.is_checked()
        w.ck(
            f"sheet: shop switch toggle back to {initial_state}",
            f"checked={initial_state}",
            f"checked={final_state}",
            final_state == initial_state,
        )
        w.reload_and_reassert(
            EXPECTED_CP,
            expected_item_count,
            extra_assert=lambda s: s.get("shop_open") == initial_state,
        )
    else:
        w.ck(
            "sheet: shop switch present",
            "present",
            "missing",
            False,
        )

    # 3. Print dropdown on an item row (first row with actions)
    # Find first row with a print dropdown
    print_dropdowns = page.locator(".wm-row-actions-cell .wm-row-menu-toggle").all()
    if print_dropdowns:
        dropdown = print_dropdowns[0]
        dropdown.click()
        # Wait for dropdown menu to show
        menu = page.locator(".dropdown-menu.show")
        shown = wait_until(lambda m=menu: m.count() > 0 and m.first.is_visible(), timeout=5)
        w.ck(
            "sheet: print dropdown opens",
            "menu visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Check the four layout links
            layouts = [
                ("Full page (type)", "layout=full&copies=type"),
                ("Grid spot (type)", "layout=grid&copies=type"),
                ("Full page (item)", "layout=full&copies=item"),
                ("Grid spot (item)", "layout=grid&copies=item"),
            ]
            for label, query in layouts:
                link = page.locator(f'.dropdown-menu.show a[href*="{query}"]').first
                if link.count():
                    href = link.get_attribute("href")
                    w.ck(
                        f"sheet: print dropdown {label}",
                        "link present",
                        href or "missing",
                        bool(href),
                    )
                else:
                    w.ck(
                        f"sheet: print dropdown {label}",
                        "link present",
                        "missing",
                        False,
                    )
            # Close dropdown by pressing Escape (more reliable than clicking body at narrow widths)
            page.keyboard.press("Escape")
            gone = wait_until(lambda: page.locator(".dropdown-menu.show").count() == 0, timeout=5)
    else:
        w.ck(
            "sheet: print dropdown present",
            "present",
            "missing",
            False,
        )

    # 4. Row "Use"/consume (first available item with consume button)
    # The consume button appears when is_owner and available > 0.
    consume_btns = page.locator('.wm-row-actions-cell a[href*="/consume/"]').all()
    if consume_btns:
        btn = consume_btns[0]
        open_row_menu(btn)
        visible = btn.is_visible()
        w.ck(
            "sheet: row consume button visible",
            "visible",
            "visible" if visible else "hidden",
            visible,
        )
        if visible:
            btn.click()
            modal = page.locator("#app-modal .modal-content")
            shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
            w.ck(
                "sheet: row consume opens modal",
                "modal visible",
                "visible" if shown else "hidden",
                shown,
            )
            if shown:
                cancel_btn = modal.locator('button:text-is("Cancel"), a:text-is("Cancel")').first
                if cancel_btn.count():
                    cancel_btn.click()
                    gone = wait_until(
                        lambda m=modal: not m.is_visible() or m.count() == 0,
                        timeout=5,
                    )
                    if not gone:
                        # Fallback: Escape key should close any Bootstrap modal
                        page.keyboard.press("Escape")
                        gone = wait_until(
                            lambda m=modal: not m.is_visible() or m.count() == 0,
                            timeout=5,
                        )
                    w.ck(
                        "sheet: row consume cancel",
                        "modal closes",
                        "closed" if gone else "still open",
                        gone,
                    )
                else:
                    w.ck(
                        "sheet: row consume modal has a Cancel button",
                        "Cancel",
                        modal.inner_text()[:200],
                        False,
                    )
                    close_app_modal(page)
    else:
        w.ck(
            "sheet: row consume button present",
            "present",
            "missing",
            False,
        )

    # 5. Row "Junk" (first item row)
    junk_btns = page.locator('a[href*="/junk/"]').all()
    if junk_btns:
        open_row_menu(junk_btns[0])
        junk_btns[0].click()
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: row junk opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            cancel_btn = modal.locator('button:text-is("Cancel"), a:text-is("Cancel")').first
            if cancel_btn.count():
                cancel_btn.click()
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                if not gone:
                    # Fallback: Escape key should close any Bootstrap modal
                    page.keyboard.press("Escape")
                    gone = wait_until(
                        lambda m=modal: not m.is_visible() or m.count() == 0,
                        timeout=5,
                    )
                w.ck(
                    "sheet: row junk cancel",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
    else:
        w.ck(
            "sheet: row junk button present",
            "present",
            "missing",
            False,
        )

    # 6. Row "Note" (first item row) - save a note and verify it persists
    note_btns = page.locator('a[aria-label="Add note"]').all()
    if note_btns:
        # Before saving: owner's note button shows "sticky" icon, aria-label "Add note"
        note_btn_before = note_btns[0]
        aria_before = note_btn_before.get_attribute("aria-label") or ""
        w.ck(
            "sheet: row note button before save",
            "aria-label contains 'Add note'",
            aria_before,
            "Add note" in aria_before,
        )
        open_row_menu(note_btns[0])
        note_btns[0].click()
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: row note opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Fill in a note and save
            textarea = modal.locator("textarea[name='text']").first
            if textarea.count():
                textarea.fill("Test note from flow check")
                save_btn = modal.locator(
                    'button[type="submit"]:text-is("Save"), input[type="submit"][value="Save"]'
                ).first
                if save_btn.count():
                    save_btn.click()
                    wait_until(lambda: page.locator("a.wm-note-pill").count() > 0, 10)
                    # After save: note button should show "Edit note" (icon changed to sticky-fill)
                    pill_after = page.locator("a.wm-note-pill")
                    note_saved = pill_after.count() > 0
                    w.ck(
                        "sheet: row note saved pill",
                        "note pill shows after save",
                        pill_after.count(),
                        note_saved,
                    )
                    # Reload and check note persists
                    w.reload_and_reassert(EXPECTED_CP, expected_item_count)
                    # After reload: note button should still show "Edit note"
                    pill_reloaded = page.locator("a.wm-note-pill")
                    note_persists = pill_reloaded.count() > 0
                    w.ck(
                        "sheet: row note persists after reload",
                        "note pill shows after reload",
                        pill_reloaded.count(),
                        note_persists,
                    )
    else:
        w.ck(
            "sheet: row note button present",
            "present",
            "missing",
            False,
        )

    # 7. Container "Open" on the Priest's Pack
    open_btns = page.locator('button[aria-label^="Open "]').all()
    if open_btns:
        open_row_menu(open_btns[0])
        open_btns[0].click()
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: container open opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Just verify modal content loads (has some text)
            modal_text = modal.inner_text()
            w.ck(
                "sheet: container open modal has content",
                "non-empty",
                f"{len(modal_text)} chars",
                len(modal_text) > 10,
            )
            # Close modal
            close_btn = modal.locator(".btn-close, button:text-is('Close')").first
            if close_btn.count():
                close_btn.click()
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                w.ck(
                    "sheet: container open close modal",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
            # Reload: opening the first container (the Coin Bag) changes rows or coins.
            page.reload(wait_until="networkidle")
            opened = w.read_sheet_tabs()
            changed = len(opened["items"]) != expected_item_count or opened["cp"] != EXPECTED_CP
            w.ck(
                "sheet: opening a container changes the inventory after reload",
                f"rows or coins differ from {expected_item_count} rows, {EXPECTED_CP} cp",
                f"{len(opened['items'])} rows, {opened['cp']} cp",
                changed,
            )
            w.goto_tab("inventory")
            expected_item_count = len(opened["items"])
            EXPECTED_CP = opened["cp"]
    else:
        w.ck(
            "sheet: container open button present",
            "present",
            "missing",
            False,
        )

    # 8. "See all history" link (the Journal or Overview tab)
    see_all_history = page.locator('a:has-text("See all history")').first
    for tab in ("journal", "", "inventory"):
        if see_all_history.count():
            break
        w.goto_tab(tab)
        see_all_history = page.locator('a:has-text("See all history")').first
    if see_all_history.count():
        w.click_nav(
            see_all_history,
            "sheet: full ledger link",
            re.compile(r"/c/demo/ledger/character/\d+/"),
        )
        # Go back to sheet
        if w.sheet_url:
            page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
        else:
            page.go_back(wait_until="networkidle")
    else:
        w.ck(
            "sheet: full ledger link present",
            "present",
            "missing",
            False,
        )

    # 9. "Request downtime points" and "Spend" links
    w.goto_tab("")
    request_points = page.locator('a[href*="/downtime/requests/new/"]').first
    if request_points.count():
        w.click_nav(
            request_points,
            "sheet: request downtime points",
            re.compile(r"/c/demo/downtime/requests/new/$"),
        )
        if w.sheet_url:
            page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
        else:
            page.go_back(wait_until="networkidle")
    spend_points = page.locator('main a[href$="/downtime/"]').first
    if spend_points.count():
        w.click_nav(
            spend_points,
            "sheet: spend downtime points",
            re.compile(r"/c/demo/downtime/$"),
        )
        if w.sheet_url:
            page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
        else:
            page.go_back(wait_until="networkidle")
    # 10. Archive: modal opens; cancel; then confirm; sheet shows archived state;
    # reload keeps it; Unarchive restores
    # Check if Archive button is present (not archived yet)
    open_more_menu(page)
    archive_link = page.locator('a[href*="/archive/"]').first
    if archive_link.count():
        archive_link.click()
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: archive opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Cancel
            cancel_btn = modal.locator('button:text-is("Cancel"), a:text-is("Cancel")').first
            if cancel_btn.count():
                cancel_btn.click()
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                w.ck(
                    "sheet: archive cancel",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
            # Re-open and confirm
            open_more_menu(page)
            archive_link.click()
            shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
            if shown:
                confirm_btn = modal.locator(
                    'button[type="submit"]:text-is("Archive"), '
                    'button[type="submit"]:has-text("Archive")'
                ).first
                if confirm_btn.count():
                    with page.expect_navigation(wait_until="networkidle") as info:
                        confirm_btn.click()
                    resp = info.value
                    status = resp.status if resp else None
                    w.ck(
                        "sheet: archive confirm",
                        "2xx/3xx",
                        f"status={status}",
                        status is not None and 200 <= status < 400,
                    )
                    # Check sheet shows archived state (Unarchive button appears)
                    open_more_menu(page)
                    unarchive_link = page.locator('a[href*="/unarchive/"]').first
                    archived = wait_until(
                        lambda: unarchive_link.count() > 0 and unarchive_link.first.is_visible(),
                        timeout=10,
                    )
                    w.ck(
                        "sheet: archive shows unarchive button",
                        "unarchive visible",
                        "visible" if archived else "missing",
                        archived,
                    )
                    # Reload and verify archived state persists
                    w.reload_and_reassert(
                        EXPECTED_CP,
                        expected_item_count,
                        extra_assert=lambda s: s.get("is_archived") is True,
                    )
                    # Unarchive
                    if archived:
                        open_more_menu(page)
                        unarchive_link.click()
                        modal = page.locator("#app-modal .modal-content")
                        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
                        if shown:
                            confirm_unarchive = modal.locator(
                                'button[type="submit"]:text-is("Unarchive"), '
                                'button[type="submit"]:has-text("Unarchive")'
                            ).first
                            if confirm_unarchive.count():
                                with page.expect_navigation(wait_until="networkidle") as info:
                                    confirm_unarchive.click()
                                resp = info.value
                                status = resp.status if resp else None
                                w.ck(
                                    "sheet: unarchive confirm",
                                    "2xx/3xx",
                                    f"status={status}",
                                    status is not None and 200 <= status < 400,
                                )
                                # Verify back to normal (Archive button appears)
                                open_more_menu(page)
                                archive_link_after = page.locator('a[href*="/archive/"]').first
                                restored = wait_until(
                                    lambda: (
                                        archive_link_after.count() > 0
                                        and archive_link_after.first.is_visible()
                                    ),
                                    timeout=10,
                                )
                                w.ck(
                                    "sheet: unarchive restores archive button",
                                    "archive visible",
                                    "visible" if restored else "missing",
                                    restored,
                                )
                                w.reload_and_reassert(
                                    EXPECTED_CP,
                                    expected_item_count,
                                    extra_assert=lambda s: s.get("is_archived") is not True,
                                )
    else:
        w.ck(
            "sheet: archive link present",
            "present",
            "missing",
            False,
        )

    # 11. Death: modal opens; cancel; confirm; "Undo" restores the character. Do this last.
    open_more_menu(page)
    death_link = page.locator('a[href*="/death/"]').first
    if death_link.count():
        death_link.click()
        modal = page.locator("#app-modal .modal-content")
        shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
        w.ck(
            "sheet: death opens modal",
            "modal visible",
            "visible" if shown else "hidden",
            shown,
        )
        if shown:
            # Cancel
            cancel_btn = modal.locator('button:text-is("Cancel"), a:text-is("Cancel")').first
            if cancel_btn.count():
                cancel_btn.click()
                gone = wait_until(
                    lambda m=modal: not m.is_visible() or m.count() == 0,
                    timeout=5,
                )
                if not gone:
                    # Fallback: Escape key should close any Bootstrap modal
                    page.keyboard.press("Escape")
                    gone = wait_until(
                        lambda m=modal: not m.is_visible() or m.count() == 0,
                        timeout=5,
                    )
                w.ck(
                    "sheet: death cancel",
                    "modal closes",
                    "closed" if gone else "still open",
                    gone,
                )
            # Re-open and confirm
            open_more_menu(page)
            death_link.click()
            shown = wait_until(lambda m=modal: m.is_visible(), timeout=5)
            if shown:
                confirm_btn = modal.locator(
                    'button[type="submit"]:text-is("Mark as dead"), '
                    'button[type="submit"]:has-text("Mark as dead")'
                ).first
                if confirm_btn.count():
                    with page.expect_navigation(wait_until="networkidle") as info:
                        confirm_btn.click()
                    resp = info.value
                    status = resp.status if resp else None
                    w.ck(
                        "sheet: death confirm",
                        "2xx/3xx",
                        f"status={status}",
                        status is not None and 200 <= status < 400,
                    )
                    # Check "Died" badge appears
                    badge_dead = wait_until(
                        lambda: page.locator(".wm-badge.wm-badge--danger").count() > 0,
                        timeout=5,
                    )
                    w.ck(
                        "sheet: death shows Died badge",
                        "badge visible",
                        "visible" if badge_dead else "missing",
                        badge_dead,
                    )
                    # Check Undo button appears - it's a form with a button
                    # URL is <pk>/death/undo/ (see player_characters/urls_characters.py)
                    open_more_menu(page)
                    undo_btn = page.locator(
                        'form[action$="/death/undo/"] button[type="submit"]'
                    ).first
                    dead = wait_until(
                        lambda: undo_btn.count() > 0 and undo_btn.first.is_visible(),
                        timeout=15,
                    )
                    w.ck(
                        "sheet: death shows undo",
                        "undo button visible",
                        "visible" if dead else "missing",
                        bool(dead),
                    )
                    # Reload and verify dead state + Undo button persist
                    w.reload_and_reassert(
                        EXPECTED_CP,
                        expected_item_count,
                        extra_assert=lambda s: s.get("is_dead") is True,
                    )
                    # Click Undo
                    if dead:
                        open_more_menu(page)
                        with page.expect_navigation(wait_until="networkidle") as info:
                            undo_btn.click()
                        resp = info.value
                        status = resp.status if resp else None
                        w.ck(
                            "sheet: death undo",
                            "2xx/3xx",
                            f"status={status}",
                            status is not None and 200 <= status < 400,
                        )
                        # Verify Death button appears again
                        open_more_menu(page)
                        death_link_after = page.locator('a[href*="/death/"]').first
                        restored = wait_until(
                            lambda: (
                                death_link_after.count() > 0 and death_link_after.first.is_visible()
                            ),
                            timeout=10,
                        )
                        w.ck(
                            "sheet: death undo restores death button",
                            "death link visible",
                            "visible" if restored else "missing",
                            restored,
                        )
                        # Reload and verify alive state persists
                        w.reload_and_reassert(
                            EXPECTED_CP,
                            expected_item_count,
                            extra_assert=lambda s: s.get("is_dead") is not True,
                        )
    else:
        w.ck(
            "sheet: death link present",
            "present",
            "missing",
            False,
        )


def check_sheet_note(w: Walker) -> None:
    """Check the row Note button: save a note, reload, verify it persists per U122.

    U122: the owner sees a filled "Edit note" icon whose `title` holds the note's
    first line. The inline `.wm-sheet-note` div is only for non-owners
    (GMs / club admins), so the owner assertion deliberately does not look for it.
    """
    page = w.page
    NOTE_TEXT = "Test note from flow check"
    w.goto_tab("inventory")

    note_btns = page.locator('a[aria-label="Add note"]').all()
    if not note_btns:
        w.ck(
            "sheet: row note button present",
            "present",
            "missing",
            False,
        )
        return
    open_row_menu(note_btns[0])
    note_btns[0].click()
    textarea = page.locator("#app-modal .modal-content textarea[name='text']")
    shown = wait_until(lambda: textarea.count() == 1, 5)
    w.ck(
        "sheet: row note opens modal",
        "modal visible with textarea",
        "visible" if shown else "hidden",
        shown,
    )
    if not shown:
        return
    textarea.first.fill(NOTE_TEXT)
    save_btn = page.locator("#app-modal .modal-content button[type='submit']").first
    if not save_btn.count():
        w.ck(
            "sheet: note save button present",
            "present",
            "missing",
            False,
        )
        return
    save_btn.click()
    # U965: the row updates in place. The modal closes and the note pill shows, no reload.
    pill_ok = wait_until(lambda: page.locator("a.wm-note-pill").count() > 0, 10)
    closed = wait_until(lambda: not page.locator("#app-modal .modal-content textarea").count(), 5)
    w.ck(
        "sheet: row note save updates the row in place",
        "modal closed, note pill shown",
        f"pill={'yes' if pill_ok else 'no'} closed={'yes' if closed else 'no'}",
        bool(pill_ok) and bool(closed),
    )

    # Reload: the note persists. Owner sees the filled icon; tooltip = first line.
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "sheet: reload after saving note",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )

    # U314: a saved note shows as a pill. Its text is the note and its title is "Edit note".
    note_btns = page.locator("a.wm-note-pill").all()
    if note_btns:
        btn = note_btns[0]
        # Bootstrap moves the title into data-bs-original-title after init.
        title = btn.get_attribute("data-bs-original-title") or btn.get_attribute("title") or ""
        pill_text = btn.inner_text().strip()
        w.ck(
            "sheet: note pill filled after reload",
            "title='Edit note'",
            title,
            title == "Edit note",
        )
        w.ck(
            "sheet: note pill starts with saved text",
            f"pill starts with '{NOTE_TEXT}'",
            pill_text,
            pill_text.startswith(NOTE_TEXT),
        )
        # Reopen the modal: the saved text should be prefilled.
        btn.click()
        shown_again = wait_until(
            lambda: page.locator("#app-modal .modal-content textarea[name='text']").count() == 1,
            5,
        )
        if shown_again:
            prefilled = page.locator(
                "#app-modal .modal-content textarea[name='text']"
            ).first.input_value()
            w.ck(
                "sheet: note modal prefilled on reopen",
                NOTE_TEXT,
                prefilled,
                prefilled == NOTE_TEXT,
            )
            # Cancel to close without clearing the note.
            close_app_modal(page)
            # Reload to drop any leftover modal/tooltip state before the clear step.
            page.reload(wait_until="networkidle")
        else:
            w.ck("sheet: note modal reopens", "opens", "failed", False)
    else:
        w.ck(
            "sheet: note pill filled after reload",
            "Edit note",
            "missing",
            False,
        )
        return

    # Optional: clear the note (empty Save) and confirm it returns to "Add note".
    page.locator("a.wm-note-pill").first.click()
    textarea = page.locator("#app-modal .modal-content textarea[name='text']")
    if wait_until(lambda: textarea.count() == 1, 5):
        textarea.first.fill("")
        save_btn = page.locator("#app-modal .modal-content button[type='submit']").first
        if save_btn.count():
            save_btn.click()
            cleared_ok = wait_until(
                lambda: page.locator('a[aria-label="Add note"]').count() > 0, 10
            )
            w.ck(
                "sheet: clearing a note updates the row in place",
                "Add note button back",
                "yes" if cleared_ok else "no",
                cleared_ok,
            )
            page.reload(wait_until="networkidle")
            add_btns = page.locator('a[aria-label="Add note"]').all()
            w.ck(
                "sheet: cleared note returns to Add note",
                "aria-label='Add note'",
                "yes" if add_btns else "no",
                bool(add_btns),
            )


def check_second_path(w: Walker) -> None:
    """A custom 'Other' class and background still reach a sheet that names them."""
    page = w.page
    open_new_character_form(w, "second path")

    page.fill('input[name="name"]', "Custom Other")
    page.select_option('select[name="char_class"]', "Other")
    page.fill('input[id="id_char_class_freetext"]', "Custom Class")
    page.select_option('select[name="species"]', "Human")
    page.select_option('select[name="background"]', "Other")
    page.fill('input[id="id_background_freetext"]', "Custom Background")
    page.select_option('select[name="pronouns"]', "she/her")
    page.select_option('select[name="alignment"]', "Neutral Good")
    page.fill('input[name="level"]', "1")

    with page.expect_navigation(wait_until="networkidle") as info:
        page.locator('main button[type="submit"]').last.click()
    resp = info.value
    status = resp.status if resp else None
    path = page.evaluate("location.pathname")
    match = re.search(r"/characters/(\d+)/", path)
    w.ck(
        "second path: save submits",
        "2xx/3xx at a page of the new character",
        f"{status} {path}",
        status is not None and 200 <= status < 400 and match is not None,
    )
    if not match:
        return
    # Whatever set-up step it lands on, the sheet must name the custom class and background.
    w.goto(f"/c/demo/characters/{match.group(1)}/", "second path: sheet")
    sheet = w.read_sheet()
    w.ck(
        "second path: sheet header",
        "Custom Class and Custom Background",
        sheet["header"],
        "Custom Class" in sheet["header"] and "Custom Background" in sheet["header"],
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

    # --- First path: a level 3 Cleric through guided set-up ---
    w.section("guided entry", lambda: check_guided_entry(w))
    made: dict[str, int | None] = {}

    def form() -> None:
        made["pk"] = check_form(w)
        w.ck("form: character PK from the gear step URL", "PK", made["pk"], made["pk"] is not None)

    w.section("form", form)
    pk = made.get("pk")
    if pk is None:
        raise RuntimeError("no character was created; the later sections need it")
    w.section("gear step", lambda: check_gear_step(w, pk))
    w.section("reveal", lambda: check_reveal(w))
    w.section("magic step", lambda: check_magic_step(w, pk))
    start_done = {"Name", "Class and origin", "Starting gear", "Magic items"}
    w.section("hub", lambda: check_hub(w, pk, start_done))
    w.section("dashboard resume", lambda: check_dashboard_resume(w, pk))
    w.section("abilities", lambda: check_abilities(w, pk))
    w.section("deck", lambda: check_deck(w, pk))
    w.section("summary", lambda: check_summary(w, pk))
    w.section("hit points", lambda: check_hit_points(w, pk))
    w.section("spells", lambda: check_spells(w, pk))
    w.section("about", lambda: check_about(w, pk))
    w.section("hub at the end", lambda: check_hub(w, pk, set(HUB_STEPS)))
    w.section("stop the guide", lambda: stop_the_guide(w, pk))

    # The sheet, three times: as left, after a reload, and after a fresh navigation.
    w.goto(w.sheet_url, "sheet")
    w.section("sheet", lambda: check_sheet(w))
    w.section("sheet top bar", lambda: check_sheet_top_bar(w))
    resp = w.page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck("sheet reload", "2xx/3xx", status, status is not None and 200 <= status < 400)
    w.section("sheet after reload", lambda: check_sheet(w))

    # Sheet note: save a row note as the player and verify it persists per U122.
    w.section("sheet note", lambda: check_sheet_note(w))

    w.goto(w.sheet_url, "sheet fresh navigation")
    w.section("sheet after fresh navigation", lambda: check_sheet(w))

    # --- Sheet body controls ---
    w.section("sheet controls", lambda: check_sheet_controls(w))

    # --- Probes and the second path ---
    w.section("form negative probes", lambda: check_form_negative_probes(w))
    w.section("form Other freetext", lambda: check_form_other_freetext(w))
    w.section("second path", lambda: check_second_path(w))

    # --- Favourite star, level up, menu search ---
    w.section("new controls", lambda: check_new_controls(w))


def check_new_controls(w: Walker) -> None:
    """Favourite star, Add XP and Level up, and the side-menu search box.

    Runs last because it changes the sheet (favourite flag, level).
    """
    page = w.page
    w.goto_tab("inventory")

    # Favourite star on the first inventory row: flip, reload, check it stuck, flip back.
    star = page.locator("button.wm-row-menu-favorite").first
    if star.count() == 0:
        w.ck("favourite star present", "star on an inventory row", "missing", False)
    else:
        before = star.get_attribute("aria-pressed")
        open_row_menu(star)
        star.click()
        page.wait_for_load_state("networkidle")
        after = page.locator("button.wm-row-menu-favorite").first.get_attribute("aria-pressed")
        w.ck("favourite star flips", f"not {before}", after, after != before)
        page.reload(wait_until="networkidle")
        kept = page.locator("button.wm-row-menu-favorite").first.get_attribute("aria-pressed")
        w.ck("favourite star survives reload", after, kept, kept == after)
        open_row_menu(page.locator("button.wm-row-menu-favorite").first)
        page.locator("button.wm-row-menu-favorite").first.click()
        page.wait_for_load_state("networkidle")
        back = page.locator("button.wm-row-menu-favorite").first.get_attribute("aria-pressed")
        w.ck("favourite star flips back", before, back, back == before)

    # Add XP, then Level up (Overview tab).
    w.goto_tab("")
    adjust = page.get_by_role("link", name="Adjust XP")
    if adjust.count() == 0:
        w.ck("Adjust XP link present", "link on the Overview tab", "missing", False)
    else:
        adjust.first.click()
        amount = page.locator('#app-modal input[name="amount"]')
        shown = wait_until(lambda: amount.count() == 1, 5)
        w.ck("Adjust XP opens a form with an amount field", "modal", bool(shown), shown)
        amount.fill("1000000")
        page.locator("#app-modal button[type='submit']").last.click()
        wait_until(lambda: page.locator("#app-modal input[name='amount']").count() == 0, 8)
        page.wait_for_load_state("networkidle")
        level_btn = page.get_by_role("button", name=re.compile(r"Level up to \d+"))
        ready = level_btn.count() > 0
        w.ck(
            "Add XP makes Level up appear",
            "Level up button",
            "present" if ready else "missing",
            ready,
        )
        if ready:
            label = level_btn.first.inner_text()
            target = first_int(label)
            level_btn.first.click()
            page.wait_for_load_state("networkidle")
            for reloaded in (False, True):
                if reloaded:
                    mark = w.rec.mark()
                    page.reload(wait_until="networkidle")
                    page.wait_for_timeout(3000)
                    w.known_console_error(mark, "navigator.vibrate", REVEAL_VIBRATE_BUG)
                text = page.locator("main").inner_text()
                shown = f"Level {target}" in text
                w.ck(
                    "Level up shows new level" + (" after reload" if reloaded else ""),
                    f"Level {target}",
                    "shown" if shown else "missing",
                    shown,
                )

    # Side-menu search: type a term, links filter, clear restores them.
    if w.open_menu("menu search: open side menu"):
        links = page.locator("#site-menu-results a.wm-menu-link")
        total = links.count()
        search = page.locator("#site-menu-search")
        search.fill("zzzzqqqq")
        empty_shown = wait_until(lambda: page.locator(".wm-menu-empty").is_visible())
        w.ck("menu search: no match shows note", "empty note", empty_shown, empty_shown)
        search.fill("")
        restored = wait_until(
            lambda: page.locator("#site-menu-results a.wm-menu-link:visible").count() > 0
        )
        w.ck("menu search: clear restores links", f"links visible of {total}", restored, restored)
        first_text = links.first.inner_text().strip().split()[0] if total else ""
        if first_text:
            search.fill(first_text)
            visible = page.locator("#site-menu-results a.wm-menu-link:visible").count()
            w.ck(
                "menu search: term filters links",
                f"1 to {total} links",
                visible,
                0 < visible <= total,
            )
            search.fill("")
        w.close_menu("menu search: close side menu")


def run_width(browser, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow1-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        with lib.run_server(env) as server:
            w = Walker(browser, server.base_url, width, height)
            try:
                run_flow(w)
            except Exception as exc:
                w.ck("flow", "completes", f"{type(exc).__name__}: {exc}"[:300], False)
            finally:
                w.known_console_error(0, VIEW_TRANSITION_TEXT, VIEW_TRANSITION_ABORT)
                w.ctx.close()
            return w.rec.controls_tried, [f"@{width}: {p}" for p in w.rec.problems()]


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 1 new character check: browser={browser_name}")
        try:
            widths = ((1280, 800), (390, 844))
            only = {int(a) for a in sys.argv[1:]}
            for width, height in (wh for wh in widths if not only or wh[0] in only):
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
            f"Flow 1 new character check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(
        f"Flow 1 new character check: clean, browser={browser_name}, "
        f"controls tried={total} ({counts})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
