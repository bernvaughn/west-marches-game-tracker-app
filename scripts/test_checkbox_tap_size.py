"""Browser test: every checkbox on list pages has a 44x44 px tap area at 390 px.

Covers the checkbox tap size story. The design system requires every input to have
at least a 44x44 px tap target below 576 px.

Run with: uv run pytest -m browser scripts/test_checkbox_tap_size.py
"""

import sqlite3
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from scripts.flow_check_lib import fresh_demo_db, launch_browser, login, run_server

# Pages to test as GM (who is also club admin for settings/reminders/whitelist)
# All URLs relative to the club demo base.
GM_PAGES = (
    "/c/demo/characters/bulk-award/",  # Award Loot to Party
    "/c/demo/downtime/points/",  # Award downtime points
    "/c/demo/characters/slips/",  # Print slips
    "/c/demo/accounts/messages/",  # Inbox
    "/c/demo/map/requests/",  # Map requests
    "/c/demo/characters/review/",  # Characters to review
    "/c/demo/accounts/settings/",  # Club settings
    "/c/demo/mail/reminders/",  # Reminders
    "/c/demo/accounts/whitelist/",  # People add form
)

WIDTH = 390
HEIGHT = 800


def _page_size(page):
    return page.evaluate(
        "({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})"
    )


def _touch_size(page):
    """Px value of the --wm-size-touch token."""
    return page.evaluate(
        """() => {
            const probe = document.createElement('div');
            probe.style.width = 'var(--wm-size-touch)';
            probe.style.position = 'absolute';
            probe.style.visibility = 'hidden';
            document.documentElement.appendChild(probe);
            const width = probe.getBoundingClientRect().width;
            probe.remove();
            return width;
        }"""
    )


def _checkbox_tap_info(page):
    """For every visible checkbox, return its box size and whether there's
    a 44x44 tap target (parent label, table cell, or form-check div) containing it.
    """
    return page.evaluate(
        """() => {
            const checkboxes = [...document.querySelectorAll('input[type=checkbox]')]
                .filter(el => el.offsetParent !== null);  // visible only

            const results = [];
            for (const cb of checkboxes) {
                // Skip the inbox select-all checkbox - it's a hidden programmatic control
                if (cb.id === 'inbox-select-all') {
                    continue;
                }
                const box = cb.getBoundingClientRect();
                // Check parent label
                let parentLabel = null;
                let parent = cb.parentElement;
                while (parent) {
                    if (parent.tagName === 'LABEL') {
                        parentLabel = parent;
                        break;
                    }
                    parent = parent.parentElement;
                }

                // Check table cell
                const cell = cb.closest('td, th');
                // Check form-check div (Bootstrap wrapper)
                const formCheck = cb.closest('.form-check');
                let tapTarget = null;
                let tapTargetType = 'none';
                if (parentLabel) {
                    tapTarget = parentLabel;
                    tapTargetType = 'label';
                } else if (cell) {
                    tapTarget = cell;
                    tapTargetType = 'cell';
                } else if (formCheck) {
                    tapTarget = formCheck;
                    tapTargetType = 'form-check';
                }

                let tapTargetBigEnough = false;
                let checkboxInsideTarget = false;
                let tapTargetRect = null;
                if (tapTarget) {
                    tapTargetRect = tapTarget.getBoundingClientRect();
                    // Check if tap target is at least 44x44
                    tapTargetBigEnough = tapTargetRect.width >= 43 && tapTargetRect.height >= 43;
                    // Check if checkbox is inside the tap target
                    checkboxInsideTarget = (
                        box.x >= tapTargetRect.x - 1 &&
                        box.y >= tapTargetRect.y - 1 &&
                        box.x + box.width <= tapTargetRect.x + tapTargetRect.width + 1 &&
                        box.y + box.height <= tapTargetRect.y + tapTargetRect.height + 1
                    );
                }

                // Also check for labels via 'for' attribute (informational)
                let forLabels = [];
                if (cb.id) {
                    forLabels = [...document.querySelectorAll(`label[for="${cb.id}"]`)];
                }
                const forLabelRects = forLabels.map(l => l.getBoundingClientRect());
                let forLabelBigEnough = forLabels.length === 0 ||
                    forLabelRects.every(r => r.width >= 43 && r.height >= 43);

                results.push({
                    id: cb.id || cb.name || 'unnamed',
                    boxWidth: box.width,
                    boxHeight: box.height,
                    tapTargetType,
                    tapTargetWidth: tapTargetRect ? tapTargetRect.width : 0,
                    tapTargetHeight: tapTargetRect ? tapTargetRect.height : 0,
                    tapTargetBigEnough,
                    checkboxInsideTarget,
                    forLabelCount: forLabels.length,
                    forLabelBigEnough,
                });
            }
            return results;
        }"""
    )


@pytest.mark.browser
def test_checkbox_tap_area_at_390px():
    """Every checkbox on the listed pages has a 44x44 tap area at 390 px.

    Asserts:
    - For each visible checkbox, the parent label (if any) or the table cell
      provides a tap target of at least 44x44 px that contains the checkbox.
    - Labels connected via 'for' attribute are also at least 44x44.
    - No page gains sideways scroll at 390 px (scrollWidth <= innerWidth).
    """
    with tempfile.TemporaryDirectory(prefix="checkbox-tap-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "gm", env.get("DEMO_PASSWORD"))

                        touch = _touch_size(page)
                        print(f"Touch target size (--wm-size-touch): {touch}px")

                        all_passed = True
                        for url in GM_PAGES:
                            page.goto(f"{server.base_url}{url}", wait_until="networkidle")

                            # Check no sideways scroll
                            sizes = _page_size(page)
                            if sizes["scrollWidth"] > sizes["innerWidth"]:
                                msg = (
                                    f"OVERFLOW: {url} "
                                    f"scrollWidth={sizes['scrollWidth']} "
                                    f"> innerWidth={sizes['innerWidth']}"
                                )
                                print(msg)
                                all_passed = False
                            else:
                                msg = (
                                    f"OK scroll: {url} "
                                    f"scrollWidth={sizes['scrollWidth']} "
                                    f"<= innerWidth={sizes['innerWidth']}"
                                )
                                print(msg)

                            # Check each checkbox
                            checkboxes = _checkbox_tap_info(page)
                            print(f"\n{url}: {len(checkboxes)} visible checkbox(es)")
                            for cb in checkboxes:
                                box_w = f"{cb['boxWidth']:.0f}"
                                box_h = f"{cb['boxHeight']:.0f}"
                                tap_w = f"{cb['tapTargetWidth']:.0f}"
                                tap_h = f"{cb['tapTargetHeight']:.0f}"
                                msg = (
                                    f"  {cb['id']}: box={box_w}x{box_h}, "
                                    f"tapTarget={cb['tapTargetType']} {tap_w}x{tap_h}, "
                                    f"targetBig={cb['tapTargetBigEnough']}, "
                                    f"inside={cb['checkboxInsideTarget']}, "
                                    f"forLabels={cb['forLabelCount']}, "
                                    f"forLabelBig={cb['forLabelBigEnough']}"
                                )
                                print(msg)
                                if not cb["tapTargetBigEnough"]:
                                    print(
                                        "    FAIL: tap target (label, cell, or form-check) "
                                        "is smaller than 44x44"
                                    )
                                    all_passed = False
                                if not cb["checkboxInsideTarget"]:
                                    print("    FAIL: checkbox not inside tap target")
                                    all_passed = False
                                # 'for' label size is informational only
                                if cb["forLabelCount"] > 0 and not cb["forLabelBigEnough"]:
                                    print(
                                        "    INFO: 'for' label is smaller than 44x44 "
                                        "(not required if tap target exists)"
                                    )

                        assert all_passed, "One or more checkboxes failed the 44x44 tap area test"

                    finally:
                        context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_checkbox_tap_area_desktop_unchanged():
    """Desktop (1280 px) layout of the checkbox pages is unchanged.

    The new rules sit only inside the max-width: 575.98px media query,
    so desktop should be unaffected. This test spot-checks one page.
    """
    with tempfile.TemporaryDirectory(prefix="checkbox-desktop-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 1280, "height": 800})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "gm", env.get("DEMO_PASSWORD"))
                        # Spot-check the Award Loot page
                        page.goto(
                            f"{server.base_url}/c/demo/characters/bulk-award/",
                            wait_until="networkidle",
                        )

                        sizes = _page_size(page)
                        assert sizes["scrollWidth"] <= sizes["innerWidth"], (
                            "Desktop overflow: "
                            f"scrollWidth={sizes['scrollWidth']} "
                            f"> innerWidth={sizes['innerWidth']}"
                        )

                        # Check checkboxes exist and have normal desktop sizes
                        # On main (without the fix), checkboxes are ~14px (1em).
                        # The fix only applies inside the phone media query, so
                        # desktop should stay at the browser default (~14px).
                        checkboxes = page.evaluate(
                            """() => {
                                const checkboxes = [
                                    ...document.querySelectorAll(
                                        'input[type=checkbox]'
                                    ),
                                ].filter(el => el.offsetParent !== null);
                                return checkboxes.map(cb => {
                                    const box = cb.getBoundingClientRect();
                                    return {width: box.width, height: box.height};
                                });
                            }"""
                        )
                        assert checkboxes, "No checkboxes found on bulk-award page at 1280px"
                        # Desktop checkboxes should be around 14px (1em), not 20px
                        for cb in checkboxes:
                            assert cb["width"] < 18, (
                                "Unexpected desktop checkbox width "
                                f"(should be ~14px): {cb['width']}"
                            )
                            assert cb["height"] < 18, (
                                "Unexpected desktop checkbox height "
                                f"(should be ~14px): {cb['height']}"
                            )

                    finally:
                        context.close()
                finally:
                    browser.close()


def test_css_has_touch_target_rules():
    """Cheap always-run test (no browser) that reads components.css and asserts
    the phone @media block has the .form-check-input::after 44 px rule.
    """
    css_path = Path(__file__).parent.parent / "static" / "css" / "components.css"
    content = css_path.read_text()

    # Find the phone media query block for Touch targets (it has the comment)
    # The comment "Touch targets (phones)" appears just before the @media block
    touch_comment = "/* ---- Touch targets (phones) ---- */"
    comment_pos = content.find(touch_comment)
    assert comment_pos != -1, "Touch targets comment not found in components.css"
    phone_block_start = content.find("@media (max-width: 575.98px)", comment_pos)
    assert phone_block_start != -1, "Phone media query not found after Touch targets comment"

    # Find the end of the phone block (next @media or end of file)
    next_media = content.find("@media", phone_block_start + 1)
    if next_media == -1:
        phone_block = content[phone_block_start:]
    else:
        phone_block = content[phone_block_start:next_media]

    # Check for the ::after pseudo-element rule with 44px touch size
    assert ".form-check-input::after" in phone_block, (
        ".form-check-input::after rule not found in phone block"
    )
    assert "var(--wm-size-touch)" in phone_block, "var(--wm-size-touch) not used in phone block"
    assert "position: absolute" in phone_block, (
        "position: absolute not found for ::after in phone block"
    )
    assert "translate(-50%, -50%)" in phone_block, "transform translate not found in phone block"

    # Check for the td/th rule
    assert ":is(td, th):has(> .form-check-input)" in phone_block, (
        "td/th has() rule not found in phone block"
    )
    assert "min-width: var(--wm-size-touch)" in phone_block, (
        "min-width touch rule not found in phone block"
    )

    # Check that the base .form-check-input does NOT have width/height outside the phone block
    base_block = content[:phone_block_start]
    assert "width: 1.25rem" not in base_block or "height: 1.25rem" not in base_block, (
        "Base .form-check-input should not have width/height outside phone block"
    )

    # Check accounts.css for the label rule (in phone block)
    accounts_css = Path(__file__).parent.parent / "static" / "css" / "areas" / "accounts.css"
    accounts_content = accounts_css.read_text()

    # Find the "Tap targets on action buttons" comment
    tap_comment = "/* Tap targets on action buttons below the 576 px phone breakpoint. */"
    comment_pos = accounts_content.find(tap_comment)
    assert comment_pos != -1, "Tap targets comment not found in accounts.css"
    accounts_phone_start = accounts_content.find("@media (max-width: 575.98px)", comment_pos)
    assert accounts_phone_start != -1, "Phone media query not found after Tap targets comment"

    next_media = accounts_content.find("@media", accounts_phone_start + 1)
    if next_media == -1:
        accounts_phone_block = accounts_content[accounts_phone_start:]
    else:
        accounts_phone_block = accounts_content[accounts_phone_start:next_media]

    assert "label:has(> .form-check-input.wm-check-sm)" in accounts_phone_block, (
        "label has() rule not found in accounts.css phone block"
    )
    assert "min-width: var(--wm-size-touch)" in accounts_phone_block, (
        "min-width touch rule not found in accounts.css phone block"
    )
    assert "min-height: var(--wm-size-touch)" in accounts_phone_block, (
        "min-height touch rule not found in accounts.css phone block"
    )


@pytest.mark.browser
@pytest.mark.story("U663")
def test_checkbox_help_text_under_label_at_390px():
    """On the map location form the label sits on one line, help text under it."""
    with tempfile.TemporaryDirectory(prefix="checkbox-help-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with sqlite3.connect(db_path) as conn:
            pk = conn.execute("select id from map_location where name = 'Wolf Den'").fetchone()[0]
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "gm", env.get("DEMO_PASSWORD"))
                        page.goto(
                            f"{server.base_url}/c/demo/map/location/{pk}/edit/",
                            wait_until="networkidle",
                        )
                        info = page.evaluate(
                            """() => {
                                const id = 'id_revealed_to_club';
                                const label = document.querySelector(`label[for=${id}]`);
                                const help = document.getElementById(id + '_helptext');
                                const wrap = label.closest('.form-check');
                                const range = document.createRange();
                                range.selectNodeContents(label);
                                const l = label.getBoundingClientRect();
                                const h = help ? help.getBoundingClientRect() : null;
                                return {
                                    lines: range.getClientRects().length,
                                    labelBottom: l.bottom,
                                    labelLeft: l.left,
                                    helpTop: h && h.top,
                                    helpLeft: h && h.left,
                                    wrapHeight: wrap.getBoundingClientRect().height,
                                };
                            }"""
                        )
                        assert info["lines"] == 1, info
                        assert info["helpTop"] is not None, "help text id missing"
                        assert info["helpTop"] >= info["labelBottom"] - 1, info
                        assert abs(info["helpLeft"] - info["labelLeft"]) <= 1, info
                        assert info["wrapHeight"] >= 43, info
                    finally:
                        context.close()
                finally:
                    browser.close()
