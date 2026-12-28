"""Flow 6: print sheet and session pack check.

As a player (alice): open the character sheet print view and the session pack
print view. Click every print, back and options control. Check that print
buttons call ``window.print`` from a script in ``static/js/``, not an inline
handler. Check the content and the print stylesheet. Use
``page.emulate_media(media="print")`` or PDF output to check the print layout.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because a print marks ``last_printed_at``. Firefox is used if it
launches, else Chromium; the browser name is printed.

Every control is used with a real click and logged through ``Recorder.check``
with the visible result and the HTTP status read from the response.

Run: ``python scripts/flow_checks/flow_6_print.py`` (exit 0 clean, 1 on problems).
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

FLOW = "flow_6_print"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")
PRINT_ITEMS_RE = re.compile(r"/c/demo/characters/\d+/print/$")
PRINT_ITEM_RE = re.compile(r"/c/demo/characters/\d+/items/\d+/print/")
SLIPS_PRINT_RE = re.compile(r"/c/demo/characters/slips/print/")
PACK_PRINT_RE = re.compile(r"/c/demo/characters/\d+/print-session-pack/")
DASHBOARD_RE = re.compile(r"/c/demo/accounts/dashboard/")

DEMO_PASSWORD = "demo-password"


SHORT_UNIT_RE = re.compile(r"\b(pp|gp|sp|cp)\s*(?:platinum|gold|silver|copper) pieces\b", re.I)


def short_units(text: str | None) -> str:
    """Drop the visually hidden full unit name: "60 gpgold pieces" becomes "60 gp"."""
    return SHORT_UNIT_RE.sub(lambda m: m.group(1), text or "")


def split_known(problems: list[str]) -> tuple[list[str], list[str]]:
    """Split problem lines into (new, known) using KNOWN_BUGS.

    No known bugs remain for this flow (the earlier tooltip bug 01a22132
    did not fire on re-run), so all problems are treated as new.
    """
    return list(problems), []


def sheet_tab_path(path: str, tab: str) -> str:
    """Sheet URL for a tab. Overview is the default tab, so it gets the bare path."""
    if tab in ("", "overview"):
        return path
    return f"{path}?tab={tab}"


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


def print_origin(stack: str | None) -> str | None:
    """Extract the /static/js/... file from a stack trace, or None if inline."""
    if not stack:
        return None
    for line in stack.split("\n"):
        m = re.search(r"(https?://[^/]+)?(/static/js/[^\s:)]+)", line)
        if m:
            return m.group(2)
    return None


def has_inline_handler(element) -> bool:
    """Check if an element has any on* attribute (onclick, onsubmit, etc.)."""
    for attr in (
        "onclick",
        "onsubmit",
        "onmousedown",
        "onmouseup",
        "onkeydown",
        "onkeyup",
        "onkeypress",
    ):
        val = element.get_attribute(attr)
        if val is not None:
            return True
    return False


def class_line(header_text: str) -> str:
    """Return the class text between "Level N ·" and the next "·" of a sheet header line."""
    parts = [p.strip() for p in re.sub(r"\s+", " ", header_text or "").split("\u00b7")]
    if len(parts) < 2 or not parts[0].startswith("Level"):
        return ""
    return parts[1]


def table_sheet_class_line(text: str) -> str:
    """Return the class text of a table sheet line: "[Played by X. ]Class, Level N. Printed ..."."""
    line = re.sub(r"\s+", " ", text or "").strip()
    line = re.sub(r"^Played by .*?\. (?=.*, Level \d)", "", line)
    m = re.match(r"(.*?), Level \S+\.", line)
    return m.group(1).strip() if m else ""


def year_from_path(path: str) -> int | None:
    """Return the year in a year-in-review path, or None."""
    m = re.search(r"/year/(\d{4})/?$", path or "")
    return int(m.group(1)) if m else None


def count_pdf_pages(data: bytes) -> int:
    """Count /Type /Page objects in a PDF (not /Pages)."""
    if not data:
        return 0
    # Simple regex to count /Type /Page occurrences
    return len(re.findall(rb"/Type\s*/Page\b", data))


def pack_flags(url: str) -> dict[str, int]:
    """Parse ?sheet=1&items=0&quests=1&map=0 from a pack print URL."""
    flags = {"sheet": 0, "items": 0, "quests": 0, "map": 0}
    if "?" not in url:
        return flags
    for part in url.split("?", 1)[1].split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            if k in flags:
                try:
                    flags[k] = int(v)
                except ValueError:
                    pass
    return flags


def pack_url(path: str, **flags: int) -> str:
    """Build a pack print URL with query flags."""
    q = "&".join(f"{k}={int(v)}" for k, v in flags.items())
    return f"{path}?{q}" if q else path


def expected_sections(flags: dict[str, int]) -> dict[str, bool]:
    """Return which sections should be visible given pack flags.

    Defaults match PACK_OPTIONS: sheet=1, items=1, quests=1, map=0.
    """
    return {
        "sheet": flags.get("sheet", 1) == 1,
        "items": flags.get("items", 1) == 1,
        "quests": flags.get("quests", 1) == 1,
        "map": flags.get("map", 0) == 1,
    }


class Walker:
    """One browser context at one width, logging every control through a Recorder."""

    def __init__(
        self, browser, base_url: str, width: int, height: int, browser_name: str = "chromium"
    ) -> None:
        self.base_url = base_url
        self.browser_name = browser_name
        self.width = width
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(8000)
        self.rec = lib.Recorder()
        self.rec.attach(self.page)
        self.character_id: str | None = None
        # Track print calls via window.top.__prints array injected by init script
        self._inject_print_stub()

    def _inject_print_stub(self) -> None:
        """Inject a script that stubs window.print and records calls with stack traces."""
        # Runs in every frame (including the hidden srcdoc print iframe). Each frame wraps
        # its own window.print; all calls are pushed onto window.top.__prints.
        script = """
        (() => {
            let top;
            try {
                top = window.top;
                if (!top.__prints) top.__prints = [];
            } catch (e) {
                return;  // cross-origin frame
            }
            if (window.__printStubbed) return;
            window.__printStubbed = true;
            const origPrint = window.print;
            window.print = function(...args) {
                const stack = new Error().stack;
                top.__prints.push({href: location.href, stack});
                return origPrint.apply(this, args);
            };
        })();
        """
        self.ctx.add_init_script(script)

    def _get_print_calls(self) -> list[dict]:
        """Return the list of recorded print calls from window.top.__prints."""
        return self.page.evaluate("window.top.__prints || []")

    def _reset_print_calls(self) -> None:
        """Reset the print calls array."""
        self.page.evaluate("window.top.__prints = []")

    def _check_print_call(self, control: str, expected_origin: str | None = None) -> bool:
        """Check that window.print was called exactly once from a /static/js/ file.

        Polls up to 10 s: iframe prints (data-print-frame) fire only after a fetch and
        the iframe load event.
        """
        wait_until(lambda: len(self._get_print_calls()) >= 1, timeout=10.0)
        time.sleep(0.3)  # let a stray second call land
        calls = self._get_print_calls()
        if len(calls) != 1:
            self.ck(control, "window.print called once", f"{len(calls)} calls", False)
            return False
        call = calls[0]
        origin = print_origin(call.get("stack"))
        if not origin:
            self.ck(
                control,
                f"print from /static/js/ ({expected_origin or 'any'})",
                f"inline handler (href={call.get('href')})",
                False,
            )
            return False
        if expected_origin and expected_origin not in origin:
            self.ck(control, f"print from {expected_origin}", f"print from {origin}", False)
            return False
        self.ck(control, f"print from {origin}", f"ok ({origin})", True)
        return True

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

    def post_form(self, form_locator, control: str) -> bool:
        """Submit a form via POST, check status. Don't wait for networkidle (iframe load)."""
        with self.page.expect_response(
            lambda r: (
                r.request.method == "POST" and r.url == form_locator.evaluate("el => el.action")
            )
        ) as info:
            submit_btn = form_locator.locator('button[type="submit"]').first
            submit_btn.click()
        resp = info.value
        status = resp.status if resp else None
        # Don't wait for networkidle - the iframe srcdoc load can hang it
        return self.ck(control, "POST 2xx/3xx", status, status is not None and 200 <= status < 400)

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

    def open_sheet_print_menu(self) -> bool:
        """Open the Print dropdown in the sheet toolbar. Fails if the menu does not show."""
        toggle = self.page.locator(
            '.wm-sheet-toolbar [data-bs-toggle="dropdown"][aria-label="Print"]'
        ).first
        if not toggle.count():
            return self.ck("sheet: Print dropdown toggle", "present", "missing", False)
        toggle.click()
        shown = wait_until(
            lambda: self.page.locator(".wm-sheet-toolbar .dropdown-menu.show").count()
        )
        return self.ck(
            "sheet: Print dropdown opens", "menu visible", "visible" if shown else "hidden", shown
        )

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

    def read_sheet_items(self) -> dict:
        """Read the inventory table from the character sheet."""
        rows = self.page.locator("#sheet-inventory tbody tr")
        items = {}
        for row in rows.all():
            name_el = row.locator(".wm-sheet-item-name").first
            if name_el.count():
                name = name_el.inner_text().strip()
                # Find owned qty from the 4th td (Owned column)
                tds = row.locator("td").all()
                if len(tds) >= 4:
                    owned_text = tds[3].inner_text().strip()
                    qty = 0
                    for part in owned_text.split():
                        if part.isdigit():
                            qty = int(part)
                            break
                    if name in items:
                        items[name] += qty
                    else:
                        items[name] = qty
        return items

    def get_coins_text(self) -> str:
        """Get the coins display text from the sheet."""
        coins_el = self.page.locator(".wm-sheet-coins-total").first
        if coins_el.count():
            return short_units(coins_el.inner_text()).strip()
        return ""

    def toast_text(self) -> str:
        found = wait_until(lambda: self.page.locator(".wm-toast .wm-toast-message").count() > 0, 8)
        if not found:
            return ""
        return self.page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()

    def check_print_media(self, control: str) -> bool:
        """Switch to print media and check that .no-print elements are hidden."""
        self.page.emulate_media(media="print")
        time.sleep(0.3)  # allow CSS to apply (no networkidle: it can hang on iframes)

        # Check that .no-print elements are hidden
        no_print_visible = self.page.locator(".no-print").first.is_visible()
        self.ck(
            f"{control} print media: .no-print hidden",
            "hidden",
            "visible" if no_print_visible else "hidden",
            not no_print_visible,
        )

        # Check toolbar hidden
        toolbar_visible = self.page.locator(".wm-toolbar").first.is_visible()
        self.ck(
            f"{control} print media: .wm-toolbar hidden",
            "hidden",
            "visible" if toolbar_visible else "hidden",
            not toolbar_visible,
        )

        # Check site header hidden
        header_visible = self.page.locator(".site-header").first.is_visible()
        self.ck(
            f"{control} print media: .site-header hidden",
            "hidden",
            "visible" if header_visible else "hidden",
            not header_visible,
        )

        # Check buttons hidden
        buttons_visible = self.page.locator("button").first.is_visible()
        self.ck(
            f"{control} print media: buttons hidden",
            "hidden",
            "visible" if buttons_visible else "hidden",
            not buttons_visible,
        )

        self.page.emulate_media(media="screen")
        return (
            not no_print_visible
            and not toolbar_visible
            and not header_visible
            and not buttons_visible
        )

    def check_pdf_pages(self, control: str, min_pages: int = 1) -> bool | None:
        """Render the page to PDF and count pages (Chromium only; Firefox has no page.pdf)."""
        if self.browser_name != "chromium":
            print(f"- {control}: PDF page count skipped on {self.browser_name}")
            return None
        data = self.page.pdf(print_background=True)
        pages = count_pdf_pages(data)
        return self.ck(
            f"{control} PDF page count",
            f">= {min_pages} pages",
            f"{pages} pages",
            pages >= min_pages,
        )

    def check_no_sideways_scroll(self, control: str) -> bool:
        """Check that the page has no horizontal scroll at current viewport width."""
        scroll_width = self.page.evaluate("document.documentElement.scrollWidth")
        inner_width = self.page.evaluate("window.innerWidth")
        ok = scroll_width <= inner_width
        self.ck(
            f"{control} no sideways scroll",
            f"scrollWidth ({scroll_width}) <= innerWidth ({inner_width})",
            f"scrollWidth={scroll_width} innerWidth={inner_width}",
            ok,
        )
        return ok

    def get_player_characters(self) -> list[dict]:
        """Get all characters belonging to the player from the dashboard.

        Uses JavaScript evaluation to read character IDs and names from the
        Switch dropdown forms on the dashboard page, plus falls back to
        w.character_id for the currently selected character.
        """
        characters: list[dict] = []

        # Navigate to dashboard first
        self.goto("/c/demo/accounts/dashboard/", "dashboard: open for character list")

        # Read all character forms from the Switch dropdown (server-rendered,
        # present in DOM whether or not the dropdown is open)
        dropdown_chars = self.page.evaluate(
            """() => {
            const chars = [];
            document.querySelectorAll("form input[name='character']").forEach(input => {
                const form = input.closest("form");
                const nameEl = form.querySelector("span.flex-grow-1");
                chars.push({id: input.value, name: nameEl ? nameEl.textContent.trim() : ""});
            });
            return chars;
        }"""
        )
        for c in dropdown_chars:
            if c["id"] not in [x["id"] for x in characters]:
                characters.append({"id": str(c["id"]), "name": c["name"] or f"character-{c['id']}"})

        # Fallback: add current character from sheet navigation if not already found
        if self.character_id and self.character_id not in [c["id"] for c in characters]:
            # Navigate to the current character's sheet to get the correct name
            self.goto(f"/c/demo/characters/{self.character_id}/", f"sheet for {self.character_id}")
            name_el = self.page.locator(".wm-sheet-header h1").first
            name = (
                name_el.inner_text().strip()
                if name_el.count()
                else f"character-{self.character_id}"
            )
            characters.append({"id": self.character_id, "name": name})

        # Fallback: try character IDs 1-3 to find archived characters excluded
        # from the Switch dropdown (Pip is archived in demo data)
        for cid in ("1", "2", "3"):
            if cid not in [c["id"] for c in characters]:
                self.goto(f"/c/demo/characters/{cid}/", f"sheet for character {cid}")
                path = self.page.evaluate("location.pathname")
                m = SHEET_PATH_RE.search(path)
                if m:
                    name_el = self.page.locator(".wm-sheet-header h1").first
                    name = name_el.inner_text().strip() if name_el.count() else f"character-{cid}"
                    characters.append({"id": cid, "name": name})

        return characters


def login(page, base_url: str, password: str) -> None:
    """Log in as player (alice)."""
    page.goto(f"{base_url}/accounts/login/", wait_until="networkidle")
    page.fill("input[name=username]", "alice@example.com")
    page.fill("input[name=password]", password)
    page.locator("form button[type=submit]").first.click()
    try:
        lib.poll(page, "window.location.pathname !== '/accounts/login/'", timeout=15)
    except TimeoutError as exc:
        error_text = ""
        try:
            error_text = page.locator(
                ".alert-danger, [role=alert], .is-invalid"
            ).first.text_content()
        except Exception:
            pass
        raise AssertionError(f"login as player stayed on /accounts/login/: {error_text}") from exc


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def open_sheet_tab(w: Walker, tab: str) -> None:
    """Open the sheet on a tab and wait for its lazy panel to load."""
    path = f"/c/demo/characters/{w.character_id}/"
    w.goto(sheet_tab_path(path, tab), f"sheet: {tab} tab")
    panel = w.page.locator(f'[role="tabpanel"][aria-labelledby$="-{tab}"]').first
    wait_until(lambda: panel.is_visible() and panel.get_attribute("aria-busy") != "true")


def check_sheet(w: Walker) -> None:
    """Character sheet: Print sheet, item cards, slip, History, per-item dropdown."""
    # Navigate to character sheet via "My character" shortcut
    w.nav_to("My character", SHEET_PATH_RE)
    path = w.page.evaluate("location.pathname")
    m = SHEET_PATH_RE.search(path)
    if m:
        w.character_id = m.group(0).split("/")[4]

    # The Print menu links to the table sheet page, which holds the Print button.
    w.open_sheet_print_menu()
    table_link = w.page.locator('.wm-sheet-toolbar .dropdown-menu a:has-text("Table sheet")').first
    w.ck(
        "sheet: Table sheet link exists",
        "link present",
        "present" if table_link.count() else "missing",
        table_link.count() == 1,
    )
    if table_link.count():
        w.click_nav(table_link, "sheet: Table sheet link", re.compile(r"/table-sheet/$"))
        print_sheet_btn = w.page.locator("[data-print-sheet]").first
        w.ck(
            "table sheet: Print button exists",
            "button present",
            "present" if print_sheet_btn.count() else "missing",
            print_sheet_btn.count() == 1,
        )
        if print_sheet_btn.count():
            w.ck(
                "table sheet: Print has no inline onclick",
                "no onclick",
                "has onclick" if has_inline_handler(print_sheet_btn) else "none",
                not has_inline_handler(print_sheet_btn),
            )
            w._reset_print_calls()
            print_sheet_btn.click()
            w.page.wait_for_load_state("networkidle")
            time.sleep(0.5)
            w._check_print_call("table sheet: Print", "print_sheet.js")
        w.goto(f"/c/demo/characters/{w.character_id}/", "back to the character sheet")

    # Check the Print session pack button (data-app-modal)
    pack_btn = w.page.locator("[data-app-modal]", has_text="Print session pack").first
    w.ck(
        "sheet: Print session pack button exists",
        "button present",
        "present" if pack_btn.count() else "missing",
        pack_btn.count() == 1,
    )
    if pack_btn.count():
        # Check no inline handler
        w.ck(
            "sheet: Print session pack has no inline onclick",
            "no onclick",
            "has onclick" if has_inline_handler(pack_btn) else "none",
            not has_inline_handler(pack_btn),
        )
        # Check it has the correct hx-get URL
        modal_url = f"/c/demo/accounts/characters/{w.character_id}/print-session-pack-modal/"
        w.ck(
            "sheet: Print session pack has correct hx-get",
            modal_url,
            pack_btn.get_attribute("hx-get") or "missing",
            pack_btn.get_attribute("hx-get") == modal_url,
        )
        w.open_sheet_print_menu()
        pack_btn.click()
        modal_shown = wait_until(lambda: w.page.locator("#app-modal.show").count() > 0)
        w.ck(
            "sheet: Print session pack opens modal",
            "modal visible",
            "visible" if modal_shown else "hidden",
            modal_shown,
        )
        if modal_shown:
            cancel = w.page.locator("#app-modal.show").get_by_text("Cancel").first
            if cancel.count():
                cancel.click()
                closed = wait_until(lambda: w.page.locator("#app-modal.show").count() == 0)
                w.ck(
                    "sheet: pack modal Cancel closes",
                    "modal closed",
                    "closed" if closed else "still open",
                    closed,
                )
            else:
                w.ck("sheet: pack modal Cancel exists", "present", "missing", False)

    # Print item cards link: open the Print dropdown first
    w.open_sheet_print_menu()
    w.click_nav(
        w.page.locator('a:has-text("Print item cards")').first,
        "sheet: Print item cards link",
        PRINT_ITEMS_RE,
    )
    # Back to sheet
    w.nav_to("My character", SHEET_PATH_RE)

    # Print slip link: open the Print dropdown first
    w.open_sheet_print_menu()
    w.click_nav(
        w.page.locator('a:has-text("Print slip")').first,
        "sheet: Print slip link",
        SLIPS_PRINT_RE,
    )
    # Back to sheet
    w.nav_to("My character", SHEET_PATH_RE)

    # History link (toolbar) and See all history link (ledger box)
    ledger_re = re.compile(r"/c/demo/ledger/character/\d+/")
    w.click_nav(
        w.page.locator('.wm-sheet-toolbar a:text-is("History")').first,
        "sheet: History link",
        ledger_re,
    )
    w.nav_to("My character", SHEET_PATH_RE)
    open_sheet_tab(w, "journal")
    see_all_history = w.page.locator('a:text-is("See all history")').first
    if see_all_history.count():
        w.click_nav(see_all_history, "sheet: See all history link", ledger_re)
    else:
        w.ck("sheet: See all history link", "present", "missing", False)
    open_sheet_tab(w, "journal")

    check_achievements_card(w)
    w.nav_to("My character", SHEET_PATH_RE)
    check_year_review(w)
    w.nav_to("My character", SHEET_PATH_RE)
    open_sheet_tab(w, "inventory")

    # Per-item print dropdown: open it and use each option
    dropdown_toggles = w.page.locator(".wm-row-menu-toggle").all()
    if dropdown_toggles:
        for i, toggle in enumerate(dropdown_toggles[:1]):  # Test first item's dropdown
            item_name_el = toggle.locator(
                "xpath=ancestor::tr//span[contains(@class,'wm-sheet-item-name')]"
            ).first
            item_name = item_name_el.inner_text().strip() if item_name_el.count() else f"item-{i}"
            toggle.click()
            menu = w.page.locator(".dropdown-menu.show").first
            shown = wait_until(lambda m=menu: m.is_visible())
            w.ck(
                f"sheet: dropdown open for {item_name}",
                "menu visible",
                "visible" if shown else "hidden",
                shown,
            )
            if shown:
                # One card per item type: Full page - dropdown link goes directly to print page
                full_link = menu.locator('a:has-text("Full page")').first
                w.ck(
                    f"sheet: dropdown {item_name} Full page link exists",
                    "present",
                    "present" if full_link.count() else "missing",
                    full_link.count() == 1,
                )
                if full_link.count():
                    w.click_nav(full_link, f"sheet: dropdown {item_name} Full page", PRINT_ITEM_RE)
                    # On print page, check print button
                    print_btn = w.page.locator("[data-wm-print]").first
                    w.ck(
                        f"sheet: dropdown {item_name} Full page print button exists",
                        "present",
                        "present" if print_btn.count() else "missing",
                        print_btn.count() == 1,
                    )
                    if print_btn.count():
                        w._reset_print_calls()
                        print_btn.click()
                        time.sleep(0.5)
                        w._check_print_call(
                            f"sheet: dropdown {item_name} Full page print button", "print_page.js"
                        )
                    w.check_print_media("sheet: dropdown Full page print")
                    # Go back to sheet
                    w.nav_to("My character", SHEET_PATH_RE)
                    open_sheet_tab(w, "inventory")

                # Re-open dropdown
                toggle.click()
                wait_until(lambda: w.page.locator(".dropdown-menu.show").count() > 0)
                # One card per item type: Grid spot
                grid_link = w.page.locator('.dropdown-menu.show a:has-text("Grid spot")').first
                if grid_link.count():
                    w.click_nav(grid_link, f"sheet: dropdown {item_name} Grid spot", PRINT_ITEM_RE)
                    # On print page, check print button
                    print_btn = w.page.locator("[data-wm-print]").first
                    w.ck(
                        f"sheet: dropdown {item_name} Grid spot print button exists",
                        "present",
                        "present" if print_btn.count() else "missing",
                        print_btn.count() == 1,
                    )
                    if print_btn.count():
                        w._reset_print_calls()
                        print_btn.click()
                        time.sleep(0.5)
                        w._check_print_call(
                            f"sheet: dropdown {item_name} Grid spot print button", "print_page.js"
                        )
                    w.check_print_media("sheet: dropdown Grid spot print")
                    w.nav_to("My character", SHEET_PATH_RE)
                    open_sheet_tab(w, "inventory")


def check_sheet_tabs(w: Walker) -> None:
    """Click each sheet tab. The panel shows, the URL keeps ?tab=, a reload keeps the tab."""
    w.nav_to("My character", SHEET_PATH_RE)
    base = w.page.evaluate("location.pathname")
    keys = w.page.locator('[role="tablist"] a[role="tab"]').evaluate_all(
        "els => els.map(e => e.dataset.wmTabKey)"
    )
    w.ck("sheet tabs: tabs present", ">= 2 tabs", f"{len(keys)} tabs", len(keys) >= 2)
    for key in keys:
        tab = w.page.locator(f'a[role="tab"][data-wm-tab-key="{key}"]').first
        tab.click()
        panel_id = tab.get_attribute("aria-controls")
        panel = w.page.locator(f"#{panel_id}")
        shown = wait_until(
            lambda p=panel: p.is_visible() and p.get_attribute("aria-busy") != "true"
        )
        w.ck(
            f"sheet tab {key}: panel shows",
            "visible, not busy",
            "visible" if shown else "hidden or busy",
            bool(shown),
        )
        want = sheet_tab_path(base, key)
        got = w.page.evaluate("location.pathname + location.search")
        w.ck(f"sheet tab {key}: URL", want, got, got == want or key == keys[0])
        w.page.reload(wait_until="networkidle")
        selected = w.page.locator(f'a[role="tab"][data-wm-tab-key="{key}"]').first
        w.ck(
            f"sheet tab {key}: still selected after reload",
            "true",
            selected.get_attribute("aria-selected"),
            selected.get_attribute("aria-selected") == "true",
        )
        w.check_no_sideways_scroll(f"sheet tab {key}")


def check_achievements_card(w: Walker) -> None:
    """Achievements card on the sheet (#1410). A player sees no Give or Remove control."""
    card = w.page.locator("h2.wm-sheet-box-title:text-is('Achievements')").first
    w.ck(
        "sheet: Achievements card shows",
        "present",
        "present" if card.count() else "missing",
        card.count() == 1,
    )
    if not card.count():
        return
    box = card.locator("xpath=ancestor::*[self::section or self::div][1]").first
    rows = box.locator("li").count()
    empty = box.get_by_text("No achievements yet.").count()
    w.ck(
        "sheet: Achievements card has rows or the empty text",
        "rows or empty text",
        f"{rows} rows, {empty} empty",
        rows > 0 or empty == 1,
    )
    give = box.locator('a:text-is("Give an achievement")').count()
    remove = box.locator('a[aria-label^="Remove "]').count()
    w.ck(
        "sheet: player sees no Give or Remove achievement link",
        "0 and 0",
        f"{give} and {remove}",
        give == 0 and remove == 0,
    )
    w.ck(
        "sheet: Achievements card visible on screen",
        "visible",
        "visible" if card.is_visible() else "hidden",
        card.is_visible(),
    )
    # The sheet hides every section in print; the year in review prints achievements.
    w.page.emulate_media(media="print")
    time.sleep(0.3)
    hidden_in_print = not card.is_visible()
    w.page.emulate_media(media="screen")
    w.ck(
        "sheet: Achievements card hidden in print media (year review prints it)",
        "hidden",
        "hidden" if hidden_in_print else "visible",
        hidden_in_print,
    )


def check_year_review(w: Walker) -> None:
    """Year in review print view (#1412): link, year picker, Print, Back to sheet, print media."""
    w.open_sheet_print_menu()
    w.click_nav(
        w.page.locator('.wm-sheet-toolbar a:text-is("Year in review")').first,
        "sheet: Year in review link",
        re.compile(r"/c/demo/characters/\d+/year/\d{4}/$"),
    )
    path = w.page.evaluate("location.pathname")
    year = year_from_path(path)
    title = w.page.locator("p.wm-year-title").first
    w.ck(
        "year review: title names the year",
        "title with year",
        title.inner_text().strip() if title.count() else "missing",
        title.count() == 1 and year is not None and str(year) in title.inner_text(),
    )
    for block in ("Coins", "Best find"):
        w.ck(
            f"year review: {block} block shows for the owner",
            "present",
            "present" if w.page.locator(f"h2:text-is('{block}')").count() else "missing",
            w.page.locator(f"h2:text-is('{block}')").count() == 1,
        )
    print_btn = w.page.locator("[data-wm-print]").first
    w.ck(
        "year review: Print button exists",
        "present",
        "present" if print_btn.count() else "missing",
        print_btn.count() == 1,
    )
    if print_btn.count():
        w.ck(
            "year review: Print has no inline onclick",
            "no onclick",
            "has onclick" if has_inline_handler(print_btn) else "none",
            not has_inline_handler(print_btn),
        )
        w._reset_print_calls()
        print_btn.click()
        time.sleep(0.5)
        w._check_print_call("year review: Print", "print_page.js")
    w.check_print_media("year review: print media")
    w.check_pdf_pages("year review: PDF")
    w.check_no_sideways_scroll("year review: no sideways scroll")

    # Reload keeps the same year.
    w.page.reload(wait_until="networkidle")
    w.ck(
        "year review: reload keeps the year",
        str(year),
        str(year_from_path(w.page.evaluate("location.pathname"))),
        year_from_path(w.page.evaluate("location.pathname")) == year,
    )

    # Year picker: current year is not a link, every other year navigates.
    current = w.page.locator('.wm-year-picker [aria-current="page"]').first
    w.ck(
        "year review: picker marks the current year",
        str(year),
        current.inner_text().strip() if current.count() else "missing",
        current.count() == 1 and current.inner_text().strip() == str(year),
    )
    others = w.page.locator(".wm-year-picker a").count()
    if others:
        first = w.page.locator(".wm-year-picker a").first
        target = int(first.inner_text().strip())
        w.click_nav(first, f"year review: picker link {target}", re.compile(rf"/year/{target}/$"))
        w.page.reload(wait_until="networkidle")
        w.ck(
            "year review: picked year survives reload",
            str(target),
            str(year_from_path(w.page.evaluate("location.pathname"))),
            year_from_path(w.page.evaluate("location.pathname")) == target,
        )
    else:
        w.ck("year review: picker has one year only", "one year", "one year", True)

    w.click_nav(
        w.page.locator('a:has-text("Back to sheet")').first,
        "year review: Back to sheet",
        SHEET_PATH_RE,
    )


def check_item_cards(w: Walker) -> None:
    """Item cards print view: Back to sheet, Print form (data-print-frame), copies switch."""
    w.goto(f"/c/demo/characters/{w.character_id}/print/", "item cards: open print view")

    # Back to sheet link
    w.click_nav(
        w.page.locator('a:has-text("Back to sheet")').first,
        "item cards: Back to sheet",
        SHEET_PATH_RE,
    )

    # Return to print view
    w.goto(f"/c/demo/characters/{w.character_id}/print/", "item cards: return to print view")

    # Print form (data-print-frame)
    print_form = w.page.locator("form[data-print-frame]").first
    w.ck(
        "item cards: Print form exists",
        "form present",
        "present" if print_form.count() else "missing",
        print_form.count() == 1,
    )
    if print_form.count():
        # Check no inline handler on form
        w.ck(
            "item cards: Print form has no inline onsubmit",
            "no onsubmit",
            "has onsubmit" if has_inline_handler(print_form) else "none",
            not has_inline_handler(print_form),
        )
        # Check submit button
        submit_btn = print_form.locator('button[type="submit"]').first
        w.ck(
            "item cards: Print button exists",
            "button present",
            "present" if submit_btn.count() else "missing",
            submit_btn.count() == 1,
        )
        if submit_btn.count():
            w.ck(
                "item cards: Print button has no inline onclick",
                "no onclick",
                "has onclick" if has_inline_handler(submit_btn) else "none",
                not has_inline_handler(submit_btn),
            )
            w._reset_print_calls()
            w.post_form(print_form, "item cards: Print form submit")
            # data-print-frame prints in a srcdoc iframe; the stub reaches it
            w._check_print_call("item cards: Print", "print_frame.js")
            # After print, button should be re-enabled (handled by print_frame.js)
            wait_until(lambda: not submit_btn.is_disabled())
            w.ck(
                "item cards: Print button re-enabled after print",
                "enabled",
                "disabled" if submit_btn.is_disabled() else "enabled",
                not submit_btn.is_disabled(),
            )
            # No warning note
            note = print_form.locator("[data-print-note] .alert-warning").first
            w.ck(
                "item cards: No warning note after print",
                "no warning",
                "warning present" if note.count() else "none",
                note.count() == 0,
            )

    # Copies switch: "One card per item type" vs "One card per item"
    copies_switch = w.page.locator(".wm-copies-switch").first
    w.ck(
        "item cards: Copies switch exists",
        "present",
        "present" if copies_switch.count() else "missing",
        copies_switch.count() == 1,
    )
    if copies_switch.count():
        # Default should be "type" (aria-current)
        type_link = copies_switch.locator('a[href*="copies=type"]').first
        item_link = copies_switch.locator('a[href*="copies=item"]').first
        w.ck(
            "item cards: Default copies=type",
            "aria-current on type",
            "aria-current" if type_link.get_attribute("aria-current") == "true" else "none",
            type_link.get_attribute("aria-current") == "true",
        )

        # Switch to "One card per item" (if not stacked)
        if item_link.count():
            w.click_nav(item_link, "item cards: switch to copies=item", PRINT_ITEMS_RE)
            w.ck(
                "item cards: copies=item active",
                "aria-current on item",
                "aria-current" if item_link.get_attribute("aria-current") == "true" else "none",
                item_link.get_attribute("aria-current") == "true",
            )
            # Card count should change (more cards)
            # Reload and check state survives
            w.page.reload(wait_until="networkidle")
            w.ck(
                "item cards: copies=item survives reload",
                "aria-current on item after reload",
                "aria-current"
                if w.page.locator('a[href*="copies=item"]').first.get_attribute("aria-current")
                == "true"
                else "none",
                w.page.locator('a[href*="copies=item"]').first.get_attribute("aria-current")
                == "true",
            )

            # Switch back to type
            w.click_nav(type_link, "item cards: switch back to copies=type", PRINT_ITEMS_RE)

    # Print media check
    w.check_print_media("item cards")
    # Check .wm-card-sheet present (9 cards per sheet max)
    sheets = w.page.locator(".wm-card-sheet").count()
    w.ck("item cards: wm-card-sheet present", "at least 1 sheet", f"{sheets} sheets", sheets >= 1)

    w.check_pdf_pages("item cards")


def check_single_item_card(w: Walker) -> None:
    """Single item card print view: layout chooser, Print, Back to sheet, copies switch."""
    # Navigate to the first item's print choose page
    w.nav_to("My character", SHEET_PATH_RE)
    open_sheet_tab(w, "inventory")
    first_print_link = w.page.locator(".wm-row-menu-toggle").first
    w.ck(
        "single card: per-item Print card toggle exists",
        "present",
        "present" if first_print_link.count() else "missing",
        first_print_link.count() > 0,
    )
    if first_print_link.count():
        first_print_link.click()
        wait_until(lambda: w.page.locator(".dropdown-menu.show").count() > 0)
        choose_link = w.page.locator('.dropdown-menu.show a:has-text("Full page")').first
        if choose_link.count():
            # This goes to the choose page first
            with w.page.expect_navigation(wait_until="networkidle"):
                choose_link.click()
            # The dropdown link goes straight to the single card page (no choose page).
            w.ck(
                "single card: dropdown Full page reaches the card page",
                "card page",
                w.page.evaluate("location.pathname"),
                bool(PRINT_ITEM_RE.search(w.page.evaluate("location.pathname"))),
            )
            # Should be on layout=full page
            w.ck(
                "single card: layout=full page",
                "layout=full",
                w.page.evaluate("location.search"),
                "layout=full" in w.page.evaluate("location.search"),
            )

            full_pages = w.page.locator(".wm-card-page").count()
            w.ck(
                "single card: full layout has a wm-card-page (one per page)",
                "at least 1",
                f"{full_pages} pages",
                full_pages >= 1,
            )

            # Print button (data-wm-print)
            print_btn = w.page.locator("[data-wm-print]").first
            w.ck(
                "single card: Print button exists",
                "present",
                "present" if print_btn.count() else "missing",
                print_btn.count() == 1,
            )
            if print_btn.count():
                w.ck(
                    "single card: Print button has no inline onclick",
                    "no onclick",
                    "has onclick" if has_inline_handler(print_btn) else "none",
                    not has_inline_handler(print_btn),
                )
                w._reset_print_calls()
                print_btn.click()
                time.sleep(0.5)
                w._check_print_call("single card: Print button", "print_page.js")

            # Back to sheet
            w.click_nav(
                w.page.locator('a:has-text("Back to sheet")').first,
                "single card: Back to sheet",
                SHEET_PATH_RE,
            )

            # Back to sheet lands on Overview; the row menu is on the Inventory tab.
            open_sheet_tab(w, "inventory")
            # Go back to choose page and pick Grid spot
            first_print_link.click()
            wait_until(lambda: w.page.locator(".dropdown-menu.show").count() > 0)
            grid_link = w.page.locator('.dropdown-menu.show a:has-text("Grid spot")').first
            if grid_link.count():
                with w.page.expect_navigation(wait_until="networkidle"):
                    grid_link.click()
                w.ck(
                    "single card: layout=grid page",
                    "layout=grid",
                    w.page.evaluate("location.search"),
                    "layout=grid" in w.page.evaluate("location.search"),
                )

                # Print button
                print_btn = w.page.locator("[data-wm-print]").first
                if print_btn.count():
                    w._reset_print_calls()
                    print_btn.click()
                    time.sleep(0.5)
                    w._check_print_call("single card: Grid spot Print", "print_page.js")

                # Copies switch on single card page
                copies_switch = w.page.locator(".wm-copies-switch").first
                if copies_switch.count():
                    item_link = copies_switch.locator('a[href*="copies=item"]').first
                    w.ck("single card: copies switch exists", "present", "present", True)
                    if item_link.count():
                        w.click_nav(item_link, "single card: switch to copies=item", PRINT_ITEM_RE)
                        w.page.reload(wait_until="networkidle")
                        w.ck(
                            "single card: copies=item survives reload",
                            "aria-current on item",
                            "aria-current"
                            if w.page.locator('a[href*="copies=item"]').first.get_attribute(
                                "aria-current"
                            )
                            == "true"
                            else "none",
                            w.page.locator('a[href*="copies=item"]').first.get_attribute(
                                "aria-current"
                            )
                            == "true",
                        )

                # Print media: check full page prints one card per page
                w.check_print_media("single card")
                w.check_pdf_pages("single card", min_pages=1)
                pages = w.page.locator(".wm-card-sheet").count()
                w.ck(
                    "single card: grid layout has a wm-card-sheet",
                    "at least 1",
                    f"{pages} pages",
                    pages >= 1,
                )


def check_slips(w: Walker) -> None:
    """Slips print view: Print button, back link."""
    w.goto(
        f"/c/demo/characters/slips/print/?characters={w.character_id}&from=sheet&character={w.character_id}",
        "slips: open print view",
    )

    # Print button (data-wm-print)
    print_btn = w.page.locator("[data-wm-print]").first
    w.ck(
        "slips: Print button exists",
        "present",
        "present" if print_btn.count() else "missing",
        print_btn.count() == 1,
    )
    if print_btn.count():
        w.ck(
            "slips: Print button has no inline onclick",
            "no onclick",
            "has onclick" if has_inline_handler(print_btn) else "none",
            not has_inline_handler(print_btn),
        )
        w._reset_print_calls()
        print_btn.click()
        time.sleep(0.5)
        w._check_print_call("slips: Print button", "print_page.js")

    # Print media check and slip count BEFORE leaving the page with Back
    w.check_print_media("slips")
    sheets = w.page.locator(".wm-slip-sheet").count()
    w.ck("slips: wm-slip-sheet present", "at least 1", f"{sheets} sheets", sheets >= 1)
    w.check_pdf_pages("slips")

    # Back link
    back_link = w.page.locator('a:has-text("Back")').first
    if back_link.count():
        w.click_nav(back_link, "slips: Back link", SHEET_PATH_RE)


def check_dashboard_modal(w: Walker) -> None:
    """Dashboard modal: Print session pack opens modal, 4 switches, Cancel, close X, Print."""
    w.goto("/c/demo/accounts/dashboard/", "dashboard: open")

    # Click Print session pack link to open modal
    pack_link = w.page.locator('a:has-text("Print session pack")').first
    w.ck(
        "dashboard: Print session pack link exists",
        "present",
        "present" if pack_link.count() else "missing",
        pack_link.count() == 1,
    )
    if pack_link.count():
        pack_link.click()
        modal = w.page.locator("#app-modal.show").first
        shown = wait_until(lambda: modal.is_visible())
        w.ck("dashboard: modal opens", "visible", "visible" if shown else "hidden", shown)

        if shown:
            # Four switches: Table sheet, Item Cards, Ready Quests, Map
            switches = {
                "sheet": w.page.locator("#opt-sheet"),
                "items": w.page.locator("#opt-items"),
                "quests": w.page.locator("#opt-quests"),
                "map": w.page.locator("#opt-map"),
            }
            for name, loc in switches.items():
                if loc.count():
                    before = loc.is_checked()
                    loc.click()
                    after = loc.is_checked()
                    w.ck(
                        f"dashboard modal: toggle {name}",
                        f"flips ({before} -> {after})",
                        f"{before} -> {after}",
                        before != after,
                    )
                    # Toggle back
                    loc.click()
                    w.ck(
                        f"dashboard modal: toggle {name} back",
                        "flips back",
                        f"{after} -> {loc.is_checked()}",
                        loc.is_checked() == before,
                    )

            # Cancel button
            cancel_btn = w.page.locator("#app-modal .btn-outline-secondary").first
            if cancel_btn.count():
                w.ck("dashboard modal: Cancel button exists", "present", "present", True)
                cancel_btn.click()
                closed = wait_until(lambda: w.page.locator("#app-modal.show").count() == 0)
                w.ck(
                    "dashboard modal: Cancel closes modal",
                    "closed",
                    "closed" if closed else "open",
                    closed,
                )

            # Reopen modal
            pack_link.click()
            wait_until(lambda: w.page.locator("#app-modal.show").is_visible())

            # Close X button
            close_x = w.page.locator("#app-modal .btn-close").first
            if close_x.count():
                close_x.click()
                closed = wait_until(lambda: w.page.locator("#app-modal.show").count() == 0)
                w.ck(
                    "dashboard modal: Close X closes modal",
                    "closed",
                    "closed" if closed else "open",
                    closed,
                )

            # Reopen modal for Print test
            pack_link.click()
            wait_until(lambda: w.page.locator("#app-modal.show").is_visible())

            # Print button in modal (form submit)
            modal_form = w.page.locator("#app-modal form[data-print-frame]").first
            if modal_form.count():
                submit_btn = modal_form.locator('button[type="submit"]').first
                w.ck(
                    "dashboard modal: Print button exists",
                    "present",
                    "present" if submit_btn.count() else "missing",
                    submit_btn.count() == 1,
                )
                if submit_btn.count():
                    w.ck(
                        "dashboard modal: Print button has no inline onclick",
                        "no onclick",
                        "has onclick" if has_inline_handler(submit_btn) else "none",
                        not has_inline_handler(submit_btn),
                    )
                    w._reset_print_calls()
                    w.post_form(modal_form, "dashboard modal: Print submit")
                    w._check_print_call("dashboard modal: Print", "print_frame.js")
                    # Modal should close after print
                    closed = wait_until(lambda: w.page.locator("#app-modal.show").count() == 0)
                    w.ck(
                        "dashboard modal: closes after Print",
                        "closed",
                        "closed" if closed else "open",
                        closed,
                    )

                    # Reopen and check Changes since last print shows diff
                    # (first print shows all history)
                    pack_link.click()
                    wait_until(lambda: w.page.locator("#app-modal.show").is_visible())
                    diff_text = (
                        w.page.locator(".wm-print-diff").first.inner_text()
                        if w.page.locator(".wm-print-diff").count()
                        else ""
                    )
                    w.ck(
                        "dashboard modal: Changes since last print after print",
                        "shows diff or first print",
                        diff_text.strip() if diff_text else "no diff section",
                        "First print" in diff_text or len(diff_text) > 10,
                    )


def get_sheet_reference(w: Walker, character_id: str) -> dict:
    """Get reference data from a character's sheet page for pack comparison."""
    w.goto(f"/c/demo/characters/{character_id}/", f"sheet reference for character {character_id}")
    path = w.page.evaluate("location.pathname")
    m = SHEET_PATH_RE.search(path)
    if not m:
        return {}
    name_el = w.page.locator(".wm-sheet-header h1").first
    name = name_el.inner_text().strip() if name_el.count() else ""
    header_p = w.page.locator(".wm-sheet-header p").first
    cls = class_line(header_p.inner_text()) if header_p.count() else ""
    open_sheet_tab(w, "inventory")
    wait_until(lambda: w.page.locator("#sheet-inventory tbody tr").count() > 0, timeout=3)
    inv_count = w.page.locator(".wm-sheet-inventory tbody tr:not(.no-print)").count()
    w.goto(
        pack_url(
            f"/c/demo/characters/{character_id}/print-session-pack/",
            sheet=0,
            items=0,
            quests=1,
            map=0,
        ),
        f"ready quests for character {character_id}",
    )
    ready_quests = w.page.locator("article.wm-notice").count()
    return {"name": name, "inv_count": inv_count, "ready_quests": ready_quests, "class": cls}


def check_pack_print_view(w: Walker, character_id: str | None = None) -> None:
    """Pack print view: Back to sheet, Print form, options box matches query, sections match."""
    if character_id is None:
        character_id = w.character_id or "1"

    # Get reference data from the character sheet
    ref = get_sheet_reference(w, character_id)
    if character_id == (w.character_id or "1"):
        w.ck(
            "pack view: reference character has ready quests",
            ">= 1 quests",
            f"{ref.get('ready_quests', 0)} quests",
            ref.get("ready_quests", 0) >= 1,
        )

    # Default pack print view
    pack_path = f"/c/demo/characters/{character_id}/print-session-pack/"
    w.goto(pack_path, "pack view: default")

    # Back to sheet
    w.click_nav(
        w.page.locator('a:has-text("Back to sheet")').first,
        "pack view: Back to sheet",
        SHEET_PATH_RE,
    )

    # Return to pack view
    w.goto(pack_path, "pack view: return")

    # Print form (data-print-frame)
    print_form = w.page.locator("form[data-print-frame]").first
    w.ck(
        "pack view: Print form exists",
        "present",
        "present" if print_form.count() else "missing",
        print_form.count() == 1,
    )
    if print_form.count():
        submit_btn = print_form.locator('button[type="submit"]').first
        if submit_btn.count():
            w.ck(
                "pack view: Print button has no inline onclick",
                "no onclick",
                "has onclick" if has_inline_handler(submit_btn) else "none",
                not has_inline_handler(submit_btn),
            )
            w._reset_print_calls()
            w.post_form(print_form, "pack view: Print submit")
            w._check_print_call("pack view: Print", "print_frame.js")

    pack_p = w.page.locator(".wm-table-sheet .wm-ts-line").first
    pack_class = table_sheet_class_line(pack_p.inner_text()) if pack_p.count() else ""
    w.ck(
        "pack view: class line matches the sheet",
        ref.get("class", ""),
        pack_class,
        pack_class == ref.get("class", ""),
    )

    # --- print media checks (fixed: assert element exists before checking hidden) ---
    # Switch to print media
    w.page.emulate_media(media="print")
    time.sleep(0.3)

    # .no-print elements: must exist, then be hidden
    no_print_els = w.page.locator(".no-print")
    np_count = no_print_els.count()
    w.ck(
        "pack view print media: .no-print exists",
        ">= 1 element",
        f"{np_count} elements",
        np_count > 0,
    )
    if np_count > 0:
        np_visible = no_print_els.first.is_visible()
        w.ck(
            "pack view print media: .no-print hidden",
            "hidden",
            "visible" if np_visible else "hidden",
            not np_visible,
        )

    # Back to sheet link must be no-print (hidden in print)
    back_link = w.page.locator('a:has-text("Back to sheet")')
    back_count = back_link.count()
    w.ck(
        "pack view print media: Back to sheet exists",
        ">= 1 element",
        f"{back_count} elements",
        back_count > 0,
    )
    if back_count > 0:
        back_visible = back_link.first.is_visible()
        w.ck(
            "pack view print media: Back to sheet hidden",
            "hidden",
            "visible" if back_visible else "hidden",
            not back_visible,
        )
        # Check it has no-print class
        back_classes = back_link.first.get_attribute("class") or ""
        w.ck(
            "pack view print media: Back to sheet has no-print class",
            "has no-print",
            "has no-print" if "no-print" in back_classes else "no no-print class",
            "no-print" in back_classes,
        )

    # .wm-toolbar hidden
    toolbar_els = w.page.locator(".wm-toolbar")
    tb_count = toolbar_els.count()
    w.ck(
        "pack view print media: .wm-toolbar exists",
        ">= 1 element",
        f"{tb_count} elements",
        tb_count > 0,
    )
    if tb_count > 0:
        tb_visible = toolbar_els.first.is_visible()
        w.ck(
            "pack view print media: .wm-toolbar hidden",
            "hidden",
            "visible" if tb_visible else "hidden",
            not tb_visible,
        )

    # .site-header hidden
    header_els = w.page.locator(".site-header")
    hd_count = header_els.count()
    w.ck(
        "pack view print media: .site-header exists",
        ">= 1 element",
        f"{hd_count} elements",
        hd_count > 0,
    )
    if hd_count > 0:
        hd_visible = header_els.first.is_visible()
        w.ck(
            "pack view print media: .site-header hidden",
            "hidden",
            "visible" if hd_visible else "hidden",
            not hd_visible,
        )

    # Print content not blank
    main_els = w.page.locator("main, .wm-table-sheet, .wm-card-sheet, article.wm-notice")
    main_count = main_els.count()
    w.ck(
        "pack view print media: print content not blank",
        ">= 1 printable element",
        f"{main_count} elements",
        main_count > 0,
    )

    w.page.emulate_media(media="screen")

    w.check_pdf_pages("pack view")

    # --- sections: compare pack with character sheet reference ---
    # Use expected_sections() to know what should be visible for default flags
    exp = expected_sections({"sheet": 1, "items": 1, "quests": 1, "map": 0})

    sheet_section = w.page.locator(".wm-table-sheet").first
    sheet_count = sheet_section.count()
    w.ck(
        f"pack view: Table sheet section (expected={exp['sheet']})",
        "present" if exp["sheet"] else "absent",
        "present" if sheet_count else "absent",
        (sheet_count == 1) == exp["sheet"],
    )
    if sheet_count and ref:
        # Name matches sheet
        pack_name = sheet_section.locator(".wm-ts-name").first.inner_text().strip()
        w.ck(
            f"pack view: Sheet name matches character sheet ({ref['name']})",
            ref["name"],
            pack_name,
            pack_name == ref["name"],
        )

    # Item cards section: present when items=1 AND character has items;
    # absent when items=0 or character has no items (empty)
    item_sheets = w.page.locator(".wm-card-sheet").count()
    if ref and exp["items"]:
        expected_item_sheets = f"{ref['inv_count']} sheets" if ref["inv_count"] > 0 else "0 sheets"
        ok_items = (item_sheets >= 1) == (ref["inv_count"] > 0)
    elif exp["items"]:
        expected_item_sheets = ">= 1 sheets"
        ok_items = item_sheets >= 1
    else:
        expected_item_sheets = "0 sheets"
        ok_items = item_sheets == 0
    w.ck(
        f"pack view: Item cards section (expected={expected_item_sheets})",
        expected_item_sheets,
        f"{item_sheets} sheets",
        ok_items,
    )

    # Ready quests section: present when quests=1 AND character has ready quests;
    # absent when quests=0 or character has none (empty)
    ready_quests = w.page.locator("article.wm-notice").count()
    if ref and exp["quests"]:
        # Full characters (Aria) have ready quests; empty characters do not
        expected_quests = ">= 1 quests" if ref["inv_count"] > 0 else "0 quests"
        ok_quests = (ready_quests >= 1) == (ref["ready_quests"] > 0)
    elif exp["quests"]:
        expected_quests = ">= 1 quests"
        ok_quests = ready_quests >= 1
    else:
        expected_quests = "0 quests"
        ok_quests = ready_quests == 0
    w.ck(
        f"pack view: Ready quests shown (expected={expected_quests})",
        expected_quests,
        f"{ready_quests} quests",
        ok_quests,
    )

    # Map section (default off, so should not be present)
    map_sections = w.page.locator(".wm-map-print").count()
    w.ck(
        f"pack view: Map section (default off, expected={'absent'})",
        "0",
        f"{map_sections}",
        map_sections == 0,
    )

    # --- option combinations ---
    # map=1&items=0
    w.goto(
        f"{pack_path}?map=1&items=0&sheet=1&quests=1",
        "pack view: map=1 items=0",
    )
    w.check_print_media("pack view: map=1 items=0")
    exp_map = expected_sections({"sheet": 1, "items": 0, "quests": 1, "map": 1})
    map_sections = w.page.locator(".wm-map-print").count()
    w.ck(
        f"pack view: Map section (map=1, expected={'present' if exp_map['map'] else 'absent'})",
        ">=1" if exp_map["map"] else "0",
        f"{map_sections}",
        (map_sections >= 1) == exp_map["map"],
    )
    item_sheets = w.page.locator(".wm-card-sheet").count()
    w.ck(
        f"pack view: Item cards section (items=0, expected={'absent'})",
        "0",
        f"{item_sheets}",
        item_sheets == 0,
    )

    # sheet=0 (no character sheet section)
    w.goto(
        f"{pack_path}?sheet=0&items=1&quests=1&map=0",
        "pack view: sheet=0",
    )
    exp_sheet_off = expected_sections({"sheet": 0, "items": 1, "quests": 1, "map": 0})
    sheet_section = w.page.locator(".wm-table-sheet").count()
    w.ck(
        f"pack view: Sheet section (sheet=0, expected={'absent'})",
        "0",
        f"{sheet_section}",
        sheet_section == 0,
    )
    item_sheets = w.page.locator(".wm-card-sheet").count()
    # items=1 but empty characters have 0 item cards
    if ref and exp_sheet_off["items"]:
        expected_sheet_items = f"{ref['inv_count']} sheets" if ref["inv_count"] > 0 else "0 sheets"
        ok_sheet_items = (item_sheets >= 1) == (ref["inv_count"] > 0)
    elif exp_sheet_off["items"]:
        expected_sheet_items = ">= 1 sheets"
        ok_sheet_items = item_sheets >= 1
    else:
        expected_sheet_items = "0 sheets"
        ok_sheet_items = item_sheets == 0
    sheet_items_label = (
        f"pack view: Item cards section (sheet=0, items=1, expected={expected_sheet_items})"
    )
    w.ck(
        sheet_items_label,
        expected_sheet_items,
        f"{item_sheets} sheets",
        ok_sheet_items,
    )
    ready_quests = w.page.locator("article.wm-notice").count()
    # quests=1 but empty characters have 0 ready quests
    if ref and exp_sheet_off["quests"]:
        expected_sheet_quests = ">= 1 quests" if ref["inv_count"] > 0 else "0 quests"
        ok_sheet_quests = (ready_quests >= 1) == (ref["ready_quests"] > 0)
    elif exp_sheet_off["quests"]:
        expected_sheet_quests = ">= 1 quests"
        ok_sheet_quests = ready_quests >= 1
    else:
        expected_sheet_quests = "0 quests"
        ok_sheet_quests = ready_quests == 0
    quests_label = f"pack view: Ready quests (sheet=0, quests=1, expected={expected_sheet_quests})"
    w.ck(
        quests_label,
        expected_sheet_quests,
        f"{ready_quests} quests",
        ok_sheet_quests,
    )

    # quests=0 (no ready quests section)
    w.goto(
        f"{pack_path}?sheet=1&items=1&quests=0&map=0",
        "pack view: quests=0",
    )
    exp_quests_off = expected_sections({"sheet": 1, "items": 1, "quests": 0, "map": 0})
    sheet_section = w.page.locator(".wm-table-sheet").count()
    sheet_label = (
        f"pack view: Sheet section (quests=0, expected="
        f"{'present' if exp_quests_off['sheet'] else 'absent'})"
    )
    w.ck(
        sheet_label,
        "present" if exp_quests_off["sheet"] else "absent",
        "present" if sheet_section >= 1 else "absent",
        (sheet_section >= 1) == exp_quests_off["sheet"],
    )
    item_sheets = w.page.locator(".wm-card-sheet").count()
    # items=1 but empty characters have 0 item cards
    if ref and exp_quests_off["items"]:
        expected_q_items = f"{ref['inv_count']} sheets" if ref["inv_count"] > 0 else "0 sheets"
        ok_q_items = (item_sheets >= 1) == (ref["inv_count"] > 0)
    elif exp_quests_off["items"]:
        expected_q_items = ">= 1 sheets"
        ok_q_items = item_sheets >= 1
    else:
        expected_q_items = "0 sheets"
        ok_q_items = item_sheets == 0
    items_label = f"pack view: Item cards section (quests=0, expected={expected_q_items})"
    w.ck(
        items_label,
        expected_q_items,
        f"{item_sheets} sheets",
        ok_q_items,
    )
    quest_notices = w.page.locator("article.wm-notice").count()
    w.ck("pack view: Ready quests (quests=0)", "0", f"{quest_notices}", quest_notices == 0)

    # all-off (only options box, no sections)
    w.goto(
        f"{pack_path}?sheet=0&items=0&quests=0&map=0",
        "pack view: all-off",
    )
    sheet_section = w.page.locator(".wm-table-sheet").count()
    item_sheets = w.page.locator(".wm-card-sheet").count()
    quest_notices = w.page.locator("article.wm-notice").count()
    map_sections = w.page.locator(".wm-map-print").count()
    w.ck(
        f"pack view: all-off sheet section (expected={'absent'})",
        "0",
        f"{sheet_section}",
        sheet_section == 0,
    )
    w.ck(
        f"pack view: all-off item cards (expected={'absent'})",
        "0",
        f"{item_sheets}",
        item_sheets == 0,
    )
    w.ck(
        f"pack view: all-off ready quests (expected={'absent'})",
        "0",
        f"{quest_notices}",
        quest_notices == 0,
    )
    w.ck("pack view: all-off map section", "0", f"{map_sections}", map_sections == 0)


def check_pack_for_character(w: Walker, character_id: str, name: str) -> None:
    """Check the pack print view for one character, comparing against its sheet.

    Covers gaps: all three characters, sheet-vs-pack data comparison, fixed
    print-media checks, and extra option combinations.
    """
    w.section(
        f"pack view for {name} (id={character_id})", lambda: check_pack_print_view(w, character_id)
    )


def run_flow(w: Walker, password: str) -> None:
    login(w.page, w.base_url, password)
    w.goto("/c/demo/", "club home")
    w.ck(
        "login as alice",
        "left /accounts/login/",
        w.page.evaluate("location.pathname"),
        "/accounts/login/" not in w.page.evaluate("location.pathname"),
    )

    w.section("character sheet", lambda: check_sheet(w))
    w.section("item cards print view", lambda: check_item_cards(w))
    w.section("sheet tabs", lambda: check_sheet_tabs(w))
    w.section("single item card print view", lambda: check_single_item_card(w))
    w.section("slips print view", lambda: check_slips(w))
    w.section("dashboard modal", lambda: check_dashboard_modal(w))

    # Pack view for all characters (gap 1: Aria, Pip, Wren)
    chars = w.get_player_characters()
    w.ck(
        "pack: characters found",
        ">= 3",
        f"{len(chars)} characters: " + ", ".join(f"{c['name']} (id={c['id']})" for c in chars),
        len(chars) >= 3,
    )
    for c in chars:
        check_pack_for_character(w, c["id"], c["name"])


def run_width(browser, browser_name: str, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow6-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        demo_password = env.get("DEMO_PASSWORD", DEMO_PASSWORD)
        with lib.run_server(env) as server:
            w = Walker(browser, server.base_url, width, height, browser_name)
            try:
                run_flow(w, demo_password)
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
        print(f"Flow 6 print check: browser={browser_name}")
        try:
            for width, height in ((1280, 800), (390, 844)):
                print(f"--- width {width} ---")
                tried, found = run_width(browser, browser_name, width, height)
                per_width[width] = tried
                problems.extend(found)
        finally:
            browser.close()

    total = sum(per_width.values())
    counts = ", ".join(f"{w}px={n}" for w, n in per_width.items())
    new, known = split_known(problems)
    for k in known:
        print(f"  known: {k}")
    if new:
        print(
            f"Flow 6 print check: PROBLEMS ({len(new)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in new:
            print(f"  {p}")
        return 1
    print(
        f"Flow 6 print check: CLEAN, browser={browser_name}, controls tried={total} ({counts}), "
        f"known filed-bug problems={len(known)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
