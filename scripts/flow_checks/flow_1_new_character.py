"""Flow 1: new character flow check.

As a player (alice): create a new character, make each choice, watch the gear
reveal, and open the sheet. Check the sheet matches the choices after a reload.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because character creation changes state. Firefox is used if it
launches, else Chromium; the browser name is printed.

Every control is used with a real click and logged through Recorder.check
with the visible result and the HTTP status read from the response. Reload
after each state change and confirm it stuck.

Run: ``python scripts/flow_checks/flow_1_new_character.py`` (exit 0 clean, 1 on problems).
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

# A class with four choice groups, good for non-default picks.
CLERIC = "Cleric"

# Non-default picks for Cleric's four groups.
# Group slugs: armor, melee_weapon, pack, ranged.
NON_DEFAULT_PICKS = {
    "armor": "Leather Armor",
    "melee_weapon": "Warhammer",
    "pack": "Explorer's Pack",
    "ranged": "Shortbow",
}

# Fixed gear granted to every Cleric (class non-choice lines).
CLERIC_CLASS_FIXED = ["Crossbow Bolts", "Shield", "Amulet (Holy Symbol)"]
# Background (Acolyte) non-choice lines.
CLERIC_BACKGROUND_FIXED = ["Prayer Book", "Incense (5 sticks)", "Vestments", "Common Clothes"]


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
        self.choices_sheet_url: str | None = None
        self.confirm_button_checked = False

    # -- logging ---------------------------------------------------------

    def ck(self, control: str, expected, actual, ok) -> bool:
        self.rec.check(FLOW, self.page.url, f"{control} @{self.width}", expected, actual, bool(ok))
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
                sheet = self.read_sheet()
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

    def toast_text(self) -> str:
        found = wait_until(lambda: self.page.locator(".wm-toast .wm-toast-message").count() > 0, 8)
        if not found:
            return ""
        return self.page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def check_form(w: Walker) -> int | None:
    """Fill out the new character form as Cleric and submit.

    Returns the new character's PK extracted from the choices URL, or None.
    """
    page = w.page

    # Open the new character form from the side menu.
    w.open_menu('hamburger opens menu for "New character"')
    w.click_nav(
        page.locator('#site-menu a:text-is("New character")'),
        'side menu link "New character"',
        re.compile(r"/c/demo/characters/new/$"),
    )

    h1 = page.locator("h1").first.inner_text().strip()
    w.ck('form heading "New character"', "New character", h1, h1 == "New character")

    # Cancel link goes back.
    cancel_link = page.locator('a.btn.btn-outline-secondary:text-is("Cancel")')
    if cancel_link.count():
        w.click_nav(
            cancel_link.first,
            '"Cancel" link',
            re.compile(r"/c/demo/(characters/\d+/$|accounts/mine/$)"),
        )
        # Re-open form after Cancel.
        w.open_menu('hamburger opens menu for "New character"')
        w.click_nav(
            page.locator('#site-menu a:text-is("New character")'),
            'side menu link "New character" (after Cancel)',
            re.compile(r"/c/demo/characters/new/$"),
        )

    # Fill out the form as Cleric.
    page.fill('input[name="name"]', "Test Cleric")
    page.select_option('select[name="char_class"]', CLERIC)
    page.select_option('select[name="species"]', "Human")
    page.select_option('select[name="background"]', "Acolyte")
    page.select_option('select[name="pronouns"]', "she/her")
    page.select_option('select[name="alignment"]', "Neutral Good")
    page.fill('input[name="level"]', "1")
    for ability in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"):
        page.fill(f'input[name="{ability}"]', "10")
    page.fill('input[name="armor_class"]', "10")
    page.fill('input[name="max_hp"]', "8")
    page.fill('input[name="xp"]', "0")
    page.fill('input[name="carrying_capacity_lb"]', "40")
    page.fill('textarea[name="description"]', "A test cleric.")

    # Verify a field value to confirm form is filled.
    class_val = page.locator('select[name="char_class"]').input_value()
    w.ck(
        "form filled: Cleric, Human, Acolyte",
        "Cleric",
        class_val,
        class_val == "Cleric",
    )

    # Submit.
    with page.expect_navigation(wait_until="networkidle") as info:
        page.locator('button.btn.btn-primary[type="submit"]').click()
    resp = info.value
    status = resp.status if resp else None
    path = page.evaluate("location.pathname")
    w.ck(
        "save submits",
        "2xx/3xx at choices or reveal or sheet",
        f"{status} {path}",
        status is not None and 200 <= status < 400,
    )

    # Extract character PK from choices URL.
    m = re.search(r"/c/demo/starting-equipment/characters/(\d+)/choices/", path)
    return int(m.group(1)) if m else None


def check_form_other_freetext(w: Walker) -> None:
    """Pick Other in Class/Species/Background/Pronouns: freetext shows;
    switch back: hides. (No warning flag exists for Pronouns.)"""
    page = w.page
    # Re-open form (go back to new character).
    w.open_menu('hamburger opens menu for "New character"')
    w.click_nav(
        page.locator('#site-menu a:text-is("New character")'),
        'side menu link "New character"',
        re.compile(r"/c/demo/characters/new/$"),
    )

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
    """Empty name, level 0, ability 31 give field errors and no character is created."""
    page = w.page
    w.open_menu('hamburger opens menu for "New character"')
    w.click_nav(
        page.locator('#site-menu a:text-is("New character")'),
        'side menu link "New character"',
        re.compile(r"/c/demo/characters/new/$"),
    )

    # Empty name.
    page.fill('input[name="name"]', "")
    page.locator('button.btn.btn-primary[type="submit"]').click()
    stayed = page.evaluate("location.pathname") == NEW_CHAR_PATH
    name_valid = page.locator('input[name="name"]').evaluate("el => el.validity.valid")
    w.ck(
        "negative: empty name gives field error",
        "field error, stays on form",
        f"stayed={stayed} valid={name_valid}",
        stayed and not name_valid,
    )

    # Level 0: form must stay on the page (no character created).
    page.fill('input[name="name"]', "Level Zero")
    page.fill('input[name="level"]', "0")
    page.locator('button.btn.btn-primary[type="submit"]').click()
    stayed = page.evaluate("location.pathname") == NEW_CHAR_PATH
    # Server rejects level 0; check for field error message.
    error_selectors = ".wm-field-error, .field-error, .invalid-feedback, [aria-invalid='true']"
    error_el = page.locator(error_selectors)
    has_error = error_el.count() > 0
    w.ck(
        "negative: level 0 gives field error",
        "field error, stays on form",
        f"stayed={stayed} error={has_error}",
        stayed and has_error,
    )

    # Ability 31.
    page.fill('input[name="name"]', "Ability 31")
    page.fill('input[name="level"]', "1")
    page.fill('input[name="strength"]', "31")
    page.locator('button.btn.btn-primary[type="submit"]').click()
    stayed = page.evaluate("location.pathname") == NEW_CHAR_PATH
    ability_valid = page.locator('input[name="strength"]').evaluate("el => el.validity.valid")
    w.ck(
        "negative: ability 31 gives field error",
        "field error, stays on form",
        f"stayed={stayed} valid={ability_valid}",
        stayed and not ability_valid,
    )


def submit_choices_form(w: Walker) -> None:
    """Click "Confirm choices". If the button is missing, record it and submit by script.

    The button is hidden for a new character while the choices-page bug is open. The
    fallback lets the flow reach the reveal and the sheet. It uses `requestSubmit`,
    so browser required validation still runs.
    """
    page = w.page
    button = page.locator('button.btn.btn-primary[type="submit"]')
    present = button.count() > 0
    if not w.confirm_button_checked:
        w.confirm_button_checked = True
        w.ck(
            "Confirm choices button present",
            "visible submit button",
            "present" if present else "missing",
            present,
        )
    if present:
        button.first.click()
    else:
        page.evaluate("document.querySelector('.wm-form-actions').closest('form').requestSubmit()")


def check_choices(w: Walker) -> str | None:
    """Use every control on the starting equipment choices page.

    Returns the path after confirmation (reveal URL), or None.
    """
    page = w.page
    page.wait_for_url(CHOICES_PATH_RE, timeout=10000)
    path = page.evaluate("location.pathname")
    pk_match = re.search(r"/characters/(\d+)/choices/", path)
    if pk_match:
        w.choices_sheet_url = f"/c/demo/characters/{pk_match.group(1)}/"
    w.ck(
        "choices page loads",
        "2xx/3xx at choices URL",
        f"200 {path}",
        bool(CHOICES_PATH_RE.search(path)),
    )

    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        "choices heading",
        "Choose starting equipment",
        h1,
        h1 == "Choose starting equipment",
    )

    # "Back to sheet" link from page header.
    back_link = page.locator('a.wm-back-link:has-text("Back to sheet")')
    if back_link.count():
        w.click_nav(
            back_link.first,
            '"Back to sheet" link',
            SHEET_PATH_RE,
        )
        # Navigate to choices via "Choose starting equipment" on sheet.
        claim_btn = page.locator('a:has-text("Choose starting equipment")')
        if claim_btn.count():
            w.click_nav(
                claim_btn.first,
                '"Choose starting equipment" button (after Back to sheet)',
                CHOICES_PATH_RE,
            )
        else:
            w.ck(
                '"Choose starting equipment" button present',
                "button on sheet",
                "missing",
                False,
            )
            return None
    else:
        w.ck(
            '"Back to sheet" link present',
            "back link on choices page",
            "missing",
            False,
        )

    # Submit with no picks: browser required blocks (stays on choices page).
    submit_choices_form(w)
    still_choices = CHOICES_PATH_RE.search(page.evaluate("location.pathname")) is not None
    w.ck(
        "choices: missing groups triggers required validation",
        "stays on choices page",
        still_choices,
        still_choices,
    )

    # Tick a non-default radio in every group. Groups may be in any order;
    # search every fieldset for the radio whose label contains the pick name.
    group_fields = page.locator(".wm-sheet-box fieldset")
    group_count = group_fields.count()
    w.ck(
        "choice groups present",
        f"{len(NON_DEFAULT_PICKS)} groups",
        group_count,
        group_count == len(NON_DEFAULT_PICKS),
    )

    for slug, pick_name in NON_DEFAULT_PICKS.items():
        picked = False
        matched_group = ""
        for gi in range(group_count):
            fieldset = group_fields.nth(gi)
            legend = fieldset.locator("legend").inner_text().strip()
            radios = fieldset.locator('input[type="radio"]')
            labels = fieldset.locator("label").all_inner_texts()
            for i in range(radios.count()):
                label_text = labels[i] if i < len(labels) else ""
                if pick_name in label_text:
                    radios.nth(i).click()
                    picked = True
                    matched_group = legend
                    break
            if picked:
                break
        w.ck(
            f"choices: pick {pick_name} in {slug}",
            f"selected {pick_name}",
            f"picked={picked} group={matched_group[:40]}",
            picked,
        )

    # "Finish later" goes to the sheet, character unclaimed.
    w.click_nav(
        page.get_by_role("link", name="Finish later"),
        '"Finish later" link',
        SHEET_PATH_RE,
    )
    sheet_path = page.evaluate("location.pathname")
    w.ck(
        '"Finish later" reaches the sheet',
        "sheet URL",
        sheet_path,
        bool(SHEET_PATH_RE.search(sheet_path)),
    )
    # Capture sheet URL as fallback for later navigation.
    if not w.sheet_url and SHEET_PATH_RE.search(sheet_path):
        w.sheet_url = sheet_path
    # Reload to confirm state stuck.
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "sheet reload after finish later",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )

    # Go back to choices via "Choose starting equipment" button on the sheet.
    claim_btn = page.locator('a:text-is("Choose starting equipment")')
    if claim_btn.count():
        w.click_nav(
            claim_btn.first,
            '"Choose starting equipment" button',
            CHOICES_PATH_RE,
        )
    else:
        w.ck(
            '"Choose starting equipment" button present',
            "button on sheet",
            "missing",
            False,
        )
        return None

    # Re-pick non-default options (form is unbound after server re-render).
    group_fields = page.locator(".wm-sheet-box fieldset")
    for _slug, pick_name in NON_DEFAULT_PICKS.items():
        for gi in range(group_fields.count()):
            fieldset = group_fields.nth(gi)
            radios = fieldset.locator('input[type="radio"]')
            labels = fieldset.locator("label").all_inner_texts()
            for i in range(radios.count()):
                label_text = labels[i] if i < len(labels) else ""
                if pick_name in label_text:
                    radios.nth(i).click()
                    break

    # Confirm choices (all groups picked).
    submit_choices_form(w)
    reveal_path = wait_until(lambda: REVEAL_PATH_RE.search(page.evaluate("location.pathname")), 10)
    path = page.evaluate("location.pathname")
    w.ck(
        "choices: confirm choices submits",
        "2xx/3xx at reveal URL",
        f"200 {path}" if reveal_path else f"no nav {path}",
        reveal_path is not None,
    )
    return path


def check_reveal(w: Walker) -> None:
    """Use every control on the starting gear reveal page."""
    page = w.page
    page.wait_for_url(REVEAL_PATH_RE, timeout=10000)
    path = page.evaluate("location.pathname")
    w.ck(
        "reveal page loads",
        "2xx/3xx at reveal URL",
        f"200 {path}",
        bool(REVEAL_PATH_RE.search(path)),
    )

    h1 = page.locator("h1").first.inner_text().strip()
    w.ck(
        "reveal heading",
        "Your starting gear",
        h1,
        h1 == "Your starting gear",
    )

    # Check reveal rows match the picks plus fixed gear.
    items = page.locator("[data-wm-reveal-item]")
    item_count = items.count()
    expected_count = len(NON_DEFAULT_PICKS) + len(CLERIC_CLASS_FIXED) + len(CLERIC_BACKGROUND_FIXED)
    w.ck(
        "reveal rows: count",
        f"{expected_count} rows",
        item_count,
        item_count == expected_count,
    )

    labels = [i.inner_text().strip() for i in items.all()]
    for pick_name in NON_DEFAULT_PICKS.values():
        w.ck(
            f"reveal row contains pick {pick_name}",
            pick_name,
            labels,
            any(pick_name in label for label in labels),
        )
    for fixed_name in CLERIC_CLASS_FIXED + CLERIC_BACKGROUND_FIXED:
        w.ck(
            f"reveal row contains fixed {fixed_name}",
            fixed_name,
            labels,
            any(fixed_name in label for label in labels),
        )

    # Coins display: wait for animation to complete and read final value from
    # data-coins attribute on the reveal wrapper (coins animate up from 0).
    # data-coins is on the wrapper [data-wm-starting-reveal] and returns "2000" (integer).
    reveal_wrapper = page.locator("[data-wm-starting-reveal]")
    coins_final = wait_until(
        lambda: reveal_wrapper.get_attribute("data-coins"),
        timeout=15,
        interval=0.5,
    )
    coins_text = coins_final or ""
    # data-coins returns "2000" (number), not "2000 cp".
    w.ck(
        "reveal coins shown",
        "2000",
        coins_text,
        coins_text == "2000",
    )

    # "Back to <name>" link from page header.
    back_link = page.locator('a.wm-back-link:has-text("Back to Test Cleric")')
    if back_link.count():
        with page.expect_navigation(wait_until="networkidle") as info:
            back_link.first.click()
        resp = info.value
        status = resp.status if resp else None
        sheet_path = page.evaluate("location.pathname")
        w.ck(
            '"Back to Test Cleric" link',
            "2xx/3xx at sheet URL",
            f"{status} {sheet_path}",
            status is not None and 200 <= status < 400 and SHEET_PATH_RE.search(sheet_path),
        )
        # Capture sheet URL as fallback (in case Skip button path is lost).
        if not w.sheet_url and sheet_path:
            w.sheet_url = sheet_path
        # Return to reveal page via browser back.
        page.go_back(wait_until="networkidle")
        page.wait_for_url(REVEAL_PATH_RE, timeout=10000)
    else:
        w.ck(
            '"Back to Test Cleric" link present',
            "back link on reveal page",
            "missing",
            False,
        )

    # Click cancel auto-advance: click on the chest area to stop auto-advance.
    chest = page.locator(".wm-chest")
    if chest.count():
        chest.first.click()
        time.sleep(1)
        w.ck(
            "reveal click cancels auto-advance",
            "page stays on reveal",
            "stayed",
            REVEAL_PATH_RE.search(page.evaluate("location.pathname")) is not None,
        )

    # Skip button goes to sheet.
    w.click_nav(
        page.locator("a[data-wm-skip]"),
        '"Skip" button',
        SHEET_PATH_RE,
    )
    sheet_path = page.evaluate("location.pathname")
    w.sheet_url = sheet_path
    w.ck(
        '"Skip" reaches the sheet',
        "sheet URL",
        sheet_path,
        bool(SHEET_PATH_RE.search(sheet_path)),
    )

    # Go back to reveal to test the rest.
    page.go_back(wait_until="networkidle")
    page.wait_for_url(REVEAL_PATH_RE, timeout=10000)

    # "Go to character sheet" button.
    w.click_nav(
        page.locator("a.btn-primary"),
        '"Go to character sheet" button',
        SHEET_PATH_RE,
    )
    sheet_path = page.evaluate("location.pathname")
    w.ck(
        '"Go to character sheet" reaches the sheet',
        "sheet URL",
        sheet_path,
        bool(SHEET_PATH_RE.search(sheet_path)),
    )

    # Go back to reveal to test Replay.
    page.go_back(wait_until="networkidle")
    page.wait_for_url(REVEAL_PATH_RE, timeout=10000)

    # Reveal button: hidden until the reveal ends, then visible. Click it and
    # verify the replay animation runs and ends on the final state.
    replay = page.locator("[data-wm-replay]")
    w.ck(
        "reveal Replay button present in DOM",
        "1 button",
        replay.count(),
        replay.count() == 1,
    )
    if replay.count():
        replay_hidden = replay.first.get_attribute("hidden") is not None
        w.ck(
            "reveal Replay button hidden during reveal",
            "hidden",
            replay_hidden,
            replay_hidden,
        )
        # Wait for reveal to finish (item reveal ~600ms each + coins 2s + auto-advance 2.5s).
        time.sleep(10)
        replay_still_hidden = replay.first.get_attribute("hidden") is not None
        w.ck(
            "reveal Replay button shown after reveal ends",
            "visible",
            "hidden" if replay_still_hidden else "visible",
            not replay_still_hidden,
        )
        # Click Replay and verify the animation re-runs.
        if not replay_still_hidden:
            replay.first.click()
            time.sleep(1)  # Let replay start
            # Verify Replay button hides immediately after click (synchronous in resetForRun).
            replay_hidden_immediate = replay.first.get_attribute("hidden") is not None
            w.ck(
                "reveal RePlay button hides immediately on click",
                "hidden",
                replay_hidden_immediate,
                replay_hidden_immediate,
            )
            # Verify items start hiding immediately after click.
            # Items should lose is-revealed class immediately in resetForRun.
            items_hidden = page.locator("[data-wm-reveal-item].is-revealed").count()
            items_some_hidden = items_hidden < 11
            w.ck(
                "reveal RePlay click starts hiding items",
                "< 11 items with is-revealed class",
                items_hidden,
                items_some_hidden,
            )
            # Verify coins display resets to 0 immediately.
            coins_display = page.locator("[data-wm-coins-display]")
            coins_during = short_units(coins_display.inner_text()).strip()
            coins_reset = coins_during == "0 cp"
            w.ck(
                "reveal RePlay resets coins display to 0",
                "0 cp",
                coins_during,
                coins_reset,
            )
            # Wait for replay to complete (reveal ~8s, coins 2s, auto-advance 2.5s).
            time.sleep(15)
            # Check if still on reveal page or auto-advanced to sheet.
            path = page.evaluate("location.pathname")
            on_sheet = SHEET_PATH_RE.search(path) is not None
            if not on_sheet:
                # Still on reveal page, verify replay completed properly.
                # Verify all items are shown again (is-revealed class present).
                items_shown = page.locator("[data-wm-reveal-item].is-revealed").count()
                w.ck(
                    "reveal Replay items shown again",
                    "11 items with is-revealed class",
                    items_shown,
                    items_shown == 11,
                )
                # Verify coins display shows final value (2000 cp).
                coins_display = page.locator("[data-wm-coins-display]")
                coins_final = short_units(coins_display.inner_text()).strip()
                w.ck(
                    "reveal RePlay coins return to 2000 cp",
                    "2000 cp",
                    coins_final,
                    coins_final == "2000 cp",
                )
                # Verify Replay button shows again.
                replay_after_count = page.locator("[data-wm-replay]").count()
                if replay_after_count:
                    replay_after_hidden = replay.first.get_attribute("hidden") is not None
                    w.ck(
                        "reveal Replay button shows after replay",
                        "visible",
                        replay_after_hidden,
                        not replay_after_hidden,
                    )
            else:
                # Auto-advanced to sheet; replay completed.
                w.ck(
                    "reveal RePlay auto-advanced to sheet",
                    "on sheet",
                    on_sheet,
                    on_sheet,
                )


def check_sheet(
    w: Walker, expected_header_parts: list[str], expected_items: dict[str, int]
) -> None:
    """Check the sheet header, abilities, and gear match the choices."""
    page = w.page
    path = page.evaluate("location.pathname")
    w.ck(
        "sheet page loads",
        "2xx/3xx at sheet URL",
        f"200 {path}",
        bool(SHEET_PATH_RE.search(path)),
    )

    sheet = w.read_sheet()
    header_parts = parse_header_line(sheet["header"])
    w.ck(
        "sheet header matches choices",
        f"{expected_header_parts}",
        header_parts,
        header_parts == expected_header_parts,
    )

    # Abilities: all 10.
    abbrs = [a["abbr"] for a in sheet["abilities"]]
    w.ck(
        "sheet abilities: six scores",
        "STR DEX CON INT WIS CHA",
        abbrs,
        abbrs == ["STR", "DEX", "CON", "INT", "WIS", "CHA"],
    )
    all_ten = all(a["score"] == "10" for a in sheet["abilities"])
    w.ck(
        "sheet abilities: all scores 10",
        "all 10",
        all_ten,
        all_ten,
    )

    # Combat: AC 10, Max HP 8, Passive Perception 12 (text may include breakdown).
    w.ck(
        "sheet combat: AC 10",
        "10",
        sheet["ac"],
        sheet["ac"] == "10",
    )
    w.ck(
        "sheet combat: Max HP 8",
        "8",
        sheet["maxHp"],
        sheet["maxHp"] == "8",
    )
    w.ck(
        "sheet combat: Passive Perception 12",
        "contains 12",
        sheet["pp"],
        "12" in sheet["pp"],
    )

    # Coins: sheet shows the character's total coin balance (2000 cp in demo).
    w.ck(
        "sheet coins: 2000 cp",
        "2000 cp",
        sheet["cp"],
        sheet["cp"] == 2000,
    )

    # Inventory items match choices.
    for name, expected_qty in expected_items.items():
        got = sheet["items"].get(name)
        w.ck(
            f"sheet inventory: {name}",
            f"{expected_qty}",
            got,
            got == expected_qty,
        )

    # Ledger has "Award" entry for starting equipment with expected items.
    ledger_text = " | ".join(sheet["ledger"])
    ledger_ok = "Award" in ledger_text and "Leather Armor" in ledger_text
    w.ck(
        "sheet ledger: Starting equipment Award entry",
        "Award entry with gear items",
        ledger_ok,
        ledger_ok,
    )

    # Starting equipment claim banner is gone (claimed already).
    banner = page.locator(".wm-sheet-notice")
    w.ck(
        "sheet: no starting equipment claim banner",
        "banner absent",
        banner.count(),
        banner.count() == 0,
    )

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
            re.compile(r"/c/demo/characters/\d+/table-sheet/$"),
            "link",
        ),
    ]
    for label, _url_name, expect_path, role in controls:
        # Print item cards, Print slip and Table sheet sit inside the "Print" dropdown.
        if label.startswith("Print") and not page.locator(".dropdown-menu.show").count():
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
            "Test Cleric",
            name_val,
            name_val == "Test Cleric",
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
            "1",
            level_val,
            level_val == "1",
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
    # Expected state: 2000 cp, 11 inventory items
    EXPECTED_CP = 2000
    expected_item_count = 11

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
        btn.scroll_into_view_if_needed()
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
            "sheet: row consume button present",
            "present",
            "missing",
            False,
        )

    # 5. Row "Junk" (first item row)
    junk_btns = page.locator('a[href*="/junk/"]').all()
    if junk_btns:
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
                    with page.expect_navigation(wait_until="networkidle") as info:
                        save_btn.click()
                    resp = info.value
                    status = resp.status if resp else None
                    w.ck(
                        "sheet: row note save",
                        "2xx/3xx",
                        f"status={status}",
                        status is not None and 200 <= status < 400,
                    )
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

    # 7. Container "Open" on Explorer's Pack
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
            # Reload and verify container contents added to inventory (Explorer's Pack adds 7 items)
            w.reload_and_reassert(
                EXPECTED_CP, 18, extra_assert=lambda s: "Bedroll" in s.get("items", {})
            )
            expected_item_count = 18
    else:
        w.ck(
            "sheet: container open button present",
            "present",
            "missing",
            False,
        )

    # 8. "See all history" link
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
    request_points = page.locator('a[href*="downtime:request_new"]').first
    if request_points.count():
        w.click_nav(
            request_points,
            "sheet: request downtime points",
            re.compile(r"/c/demo/downtime/request/new/"),
        )
        if w.sheet_url:
            page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
        else:
            page.go_back(wait_until="networkidle")
    spend_points = page.locator('a[href*="downtime:play"]').first
    if spend_points.count():
        w.click_nav(
            spend_points,
            "sheet: spend downtime points",
            re.compile(r"/c/demo/downtime/play/"),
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
    # HTMX redirects to the sheet after saving; wait for the sheet URL.
    on_sheet = wait_until(
        lambda: SHEET_PATH_RE.search(page.evaluate("location.pathname")) is not None,
        10,
    )
    # The save confirmation is rendered as a .wm-alert (not a .wm-toast), since
    # the view queues a plain messages.success().
    alert_ok = wait_until(
        lambda: any("Saved note" in el.inner_text() for el in page.locator(".wm-alert").all()),
        10,
    )
    w.ck(
        "sheet: row note save",
        "2xx/3xx back on sheet + 'Saved note' alert",
        f"on_sheet={bool(on_sheet)} alert={'yes' if alert_ok else 'no'}",
        bool(on_sheet) and bool(alert_ok),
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
            wait_until(
                lambda: SHEET_PATH_RE.search(page.evaluate("location.pathname")) is not None,
                10,
            )
            cleared_ok = wait_until(
                lambda: any(
                    "Cleared note" in el.inner_text() or "Saved note" in el.inner_text()
                    for el in page.locator(".wm-alert").all()
                ),
                10,
            )
            w.ck(
                "sheet: clear note alert",
                "'Cleared note' alert",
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
    """A custom 'Other' class/background has no choice groups: goes straight to sheet."""
    page = w.page
    w.open_menu('hamburger opens menu for "New character"')
    w.click_nav(
        page.locator('#site-menu a:text-is("New character")'),
        'side menu link "New character" (second path)',
        re.compile(r"/c/demo/characters/new/$"),
    )

    page.fill('input[name="name"]', "Custom Other")
    page.select_option('select[name="char_class"]', "Other")
    page.fill('input[id="id_char_class_freetext"]', "Custom Class")
    page.select_option('select[name="species"]', "Human")
    page.select_option('select[name="background"]', "Other")
    page.fill('input[id="id_background_freetext"]', "Custom Background")
    page.select_option('select[name="pronouns"]', "she/her")
    page.select_option('select[name="alignment"]', "Neutral Good")
    page.fill('input[name="level"]', "1")
    for ability in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"):
        page.fill(f'input[name="{ability}"]', "10")
    page.fill('input[name="armor_class"]', "10")
    page.fill('input[name="max_hp"]', "8")
    page.fill('input[name="xp"]', "0")
    page.fill('input[name="carrying_capacity_lb"]', "40")
    page.fill('textarea[name="description"]', "A custom character.")

    with page.expect_navigation(wait_until="networkidle") as info:
        page.locator('button.btn.btn-primary[type="submit"]').click()
    resp = info.value
    status = resp.status if resp else None
    path = page.evaluate("location.pathname")
    w.ck(
        "second path: save submits",
        "2xx/3xx at sheet (no choices)",
        f"{status} {path}",
        status is not None and 200 <= status < 400 and SHEET_PATH_RE.search(path),
    )

    # Sheet loads without starting equipment claim banner.
    sheet = w.read_sheet()
    w.ck(
        "second path: sheet header",
        "Custom Class · Custom Background",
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

    # --- First path: Cleric with choice groups ---
    w.section("form", lambda: _run_form(w))
    w.section("choices", lambda: _run_choices(w))
    w.section("reveal", lambda: check_reveal(w))

    # Navigate to sheet using the URL captured from the reveal's Skip button.
    # If the reveal never loaded, use the id from the choices URL so the walk reaches
    # the new character, not Aria.
    if not w.sheet_url:
        w.sheet_url = w.choices_sheet_url
    if w.sheet_url:
        w.page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
    else:
        w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet_path = w.page.evaluate("location.pathname")
    m = re.search(r"/c/demo/characters/(\d+)/$", sheet_path)
    _character_pk = int(m.group(1)) if m else 0

    expected_header = ["Level 1", "Cleric", "Human", "Acolyte", "she/her", "Neutral Good"]
    expected_items = {
        "Leather Armor": 1,
        "Warhammer": 1,
        "Explorer's Pack": 1,
        "Shortbow": 1,
        "Crossbow Bolts": 20,
        "Shield": 1,
        "Amulet (Holy Symbol)": 2,
        "Prayer Book": 1,
        "Incense (5 sticks)": 5,
        "Vestments": 1,
        "Common Clothes": 1,
    }
    w.section("sheet", lambda: check_sheet(w, expected_header, expected_items))

    # Reload and confirm it stuck.
    resp = w.page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "sheet reload",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    w.section(
        "sheet after reload",
        lambda: check_sheet(w, expected_header, expected_items),
    )

    # Sheet note: save a row note as the player and verify it persists per U122.
    w.section("sheet note", lambda: check_sheet_note(w))

    # Fresh navigation to sheet URL (not via Alice's selected character).
    if w.sheet_url:
        w.page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")
    else:
        w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet_path = w.page.evaluate("location.pathname")
    w.ck(
        "sheet fresh navigation reaches sheet",
        "sheet URL",
        sheet_path,
        bool(SHEET_PATH_RE.search(sheet_path)),
    )
    w.section(
        "sheet after fresh navigation",
        lambda: check_sheet(w, expected_header, expected_items),
    )

    # --- Sheet body controls ---
    w.section("sheet controls", lambda: check_sheet_controls(w))

    # --- Negative probes ---
    w.section("form negative probes", lambda: check_form_negative_probes(w))

    # --- Other freetext toggles ---
    w.section("form Other freetext", lambda: check_form_other_freetext(w))

    # --- Second path: custom Other class/background ---
    w.section("second path", lambda: check_second_path(w))

    # --- Favourite star, level up, menu search ---
    w.section("new controls", lambda: check_new_controls(w))


def check_new_controls(w: Walker) -> None:
    """Favourite star, Add XP and Level up, and the side-menu search box.

    Runs last because it changes the sheet (favourite flag, level).
    """
    page = w.page
    if w.sheet_url:
        page.goto(f"{w.base_url}{w.sheet_url}", wait_until="networkidle")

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

    # Add XP, then Level up.
    xp_input = page.locator('input[name="xp"]').first
    if xp_input.count() == 0:
        w.ck("Add XP field present", "XP form on sheet", "missing", False)
    else:
        xp_input.fill("1000000")
        page.get_by_role("button", name="Add XP").click()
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
                    page.reload(wait_until="networkidle")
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


def _run_form(w: Walker) -> None:
    result = check_form(w)
    if result is None:
        w.ck("form: character PK extracted", "PK from choices URL", "None", False)


def _run_choices(w: Walker) -> None:
    path = check_choices(w)
    if path is None:
        w.ck("choices: confirm path", "reveal URL", "None", False)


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
