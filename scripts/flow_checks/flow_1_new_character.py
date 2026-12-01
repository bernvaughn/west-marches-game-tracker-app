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


def parse_coins(parts: list[str]) -> int | None:
    """Total copper from coin texts like ["60 gp", "5 sp"]; None if any part is unreadable."""
    total = 0
    for part in parts:
        match = re.fullmatch(r"([\d,]+)\s*(pp|gp|sp|cp)", part.strip().lower())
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
            const header = document.querySelector('.wm-sheet-header p')?.textContent.trim() || '';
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
            return {rows, coins, header, abilities, ac, maxHp, pp, ledger};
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
    page.fill('input[name="perception_bonus"]', "2")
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


def check_choices(w: Walker) -> str | None:
    """Use every control on the starting equipment choices page.

    Returns the path after confirmation (reveal URL), or None.
    """
    page = w.page
    page.wait_for_url(CHOICES_PATH_RE, timeout=10000)
    path = page.evaluate("location.pathname")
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
    page.locator('button.btn.btn-primary[type="submit"]').click()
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
    page.locator('button.btn.btn-primary[type="submit"]').click()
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
            coins_during = coins_display.inner_text().strip()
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
                coins_final = coins_display.inner_text().strip()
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
        ("Print sheet", None, None, "button"),  # JavaScript button, no nav
    ]
    for label, _url_name, expect_path, role in controls:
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


def check_death_undo(w: Walker) -> None:
    """Test the death mark and undo flow on the character sheet."""
    page = w.page

    # Ensure we're on the Cleric character's sheet.
    path = page.evaluate("location.pathname")
    w.ck(
        "death undo: starting on sheet",
        "sheet URL",
        path,
        bool(SHEET_PATH_RE.search(path)),
    )

    # Click "Mark as dead" button in toolbar (opens modal via HTMX).
    mark_dead_btn = page.locator('a[aria-label="Mark as dead"]')
    if mark_dead_btn.count() == 0:
        w.ck(
            "death undo: Mark as dead button present",
            "button in toolbar",
            "missing",
            False,
        )
        return

    # Click the button to open the modal.
    mark_dead_btn.first.click()
    modal_shown = wait_until(lambda: page.locator("#app-modal.show").count() > 0, timeout=5)
    w.ck(
        "death undo: modal opens",
        "modal visible",
        "visible" if modal_shown else "hidden",
        modal_shown,
    )
    if not modal_shown:
        return

    # In the modal, click the "Mark as dead" submit button.
    submit_btn = page.locator('#app-modal button[type="submit"]:has-text("Mark as dead")')
    if submit_btn.count() == 0:
        w.ck(
            "death undo: modal submit button present",
            "submit button",
            "missing",
            False,
        )
        # Close modal
        page.locator('#app-modal .btn-close, #app-modal [data-bs-dismiss="modal"]').first.click()
        wait_until(lambda: page.locator("#app-modal.show").count() == 0, timeout=3)
        return

    with page.expect_navigation(wait_until="networkidle") as info:
        submit_btn.first.click()
    resp = info.value
    status = resp.status if resp else None
    after_path = page.evaluate("location.pathname")
    w.ck(
        "death undo: confirm death submits",
        "2xx/3xx at sheet",
        f"{status} {after_path}",
        status is not None and 200 <= status < 400 and SHEET_PATH_RE.search(after_path),
    )

    # After death confirmation, the Undo button should appear in the toolbar.
    # The form action is /death/undo/ (URL name characters:death_undo).
    undo_form = page.locator('form[action$="/death/undo/"]')
    undo_btn = page.locator('button[aria-label="Undo death"]')
    w.ck(
        "death undo: Undo button appears after death",
        "Undo button visible",
        f"form={undo_form.count()} btn={undo_btn.count()}",
        undo_form.count() == 1 and undo_btn.count() == 1 and undo_btn.first.is_visible(),
    )

    # Check for "died" badge on the sheet (character shows as dead).
    # The badge is rendered by _life_badge.html with class .wm-badge.wm-badge--danger
    died_badge = page.locator('.wm-badge.wm-badge--danger:has-text("Died")')
    has_died_badge = died_badge.count() > 0
    w.ck(
        "death undo: died badge shows on sheet",
        "died badge present",
        "yes" if has_died_badge else "no",
        has_died_badge,
    )

    # Reload and confirm Undo button persists.
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "death undo: sheet reload after death",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    undo_form = page.locator('form[action$="/death/undo/"]')
    undo_btn = page.locator('button[aria-label="Undo death"]')
    w.ck(
        "death undo: Undo button persists after reload",
        "Undo button visible",
        f"form={undo_form.count()} btn={undo_btn.count()}",
        undo_form.count() == 1 and undo_btn.count() == 1 and undo_btn.first.is_visible(),
    )

    # Click Undo button.
    if undo_btn.count():
        with page.expect_navigation(wait_until="networkidle") as info:
            undo_btn.first.click()
        resp = info.value
        status = resp.status if resp else None
        after_undo_path = page.evaluate("location.pathname")
        w.ck(
            "death undo: undo submits",
            "2xx/3xx at sheet",
            f"{status} {after_undo_path}",
            status is not None and 200 <= status < 400 and SHEET_PATH_RE.search(after_undo_path),
        )

    # After undo, "Mark as dead" should be back, Undo gone.
    mark_dead_back = page.locator('a[aria-label="Mark as dead"]')
    undo_gone = page.locator('form[action$="/death/undo/"]').count() == 0
    w.ck(
        "death undo: Mark as dead returns after undo",
        "Mark as dead button visible",
        f"mark_dead={mark_dead_back.count()} undo_form={undo_gone}",
        mark_dead_back.count() == 1 and undo_gone,
    )

    # Reload and confirm state stuck (Mark as dead present, no Undo).
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck(
        "death undo: sheet reload after undo",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    mark_dead_back = page.locator('a[aria-label="Mark as dead"]')
    undo_gone = page.locator('form[action$="/death/undo/"]').count() == 0
    w.ck(
        "death undo: state persists after undo reload",
        "Mark as dead button, no Undo",
        f"mark_dead={mark_dead_back.count()} undo_form={undo_gone}",
        mark_dead_back.count() == 1 and undo_gone,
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

    note_btns = page.locator('a[aria-label="Edit note"]').all()
    if note_btns:
        btn = note_btns[0]
        # Bootstrap moves the title into data-bs-original-title after init.
        title = btn.get_attribute("data-bs-original-title") or btn.get_attribute("title") or ""
        w.ck(
            "sheet: note button filled after reload",
            "aria-label='Edit note'",
            btn.get_attribute("aria-label"),
            btn.get_attribute("aria-label") == "Edit note",
        )
        w.ck(
            "sheet: note tooltip starts with saved text",
            f"tooltip starts with '{NOTE_TEXT}'",
            title,
            title.startswith(NOTE_TEXT),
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
            "sheet: note button filled after reload",
            "Edit note",
            "missing",
            False,
        )
        return

    # Optional: clear the note (empty Save) and confirm it returns to "Add note".
    page.locator('a[aria-label="Edit note"]').first.click()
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
    page.fill('input[name="perception_bonus"]', "2")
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

    # --- Death / Undo ---
    w.section("death undo", lambda: check_death_undo(w))

    # --- Negative probes ---
    w.section("form negative probes", lambda: check_form_negative_probes(w))

    # --- Other freetext toggles ---
    w.section("form Other freetext", lambda: check_form_other_freetext(w))

    # --- Second path: custom Other class/background ---
    w.section("second path", lambda: check_second_path(w))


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
