"""Browser test: every checkbox on list pages has a 44x44 px tap area at 390 px.

Covers the checkbox tap size story. The design system requires every input to have
at least a 44x44 px tap target below 576 px.

Run with: uv run pytest -m browser scripts/test_checkbox_tap_size.py
"""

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
    """For every visible checkbox, return its box size, label size, and whether
    a 44x44 square centered on the box hits the input or its label.
    """
    return page.evaluate(
        """() => {
            const checkboxes = [...document.querySelectorAll('input[type=checkbox]')]
                .filter(el => el.offsetParent !== null);  // visible only

            const results = [];
            for (const cb of checkboxes) {
                const box = cb.getBoundingClientRect();
                // Find associated label(s)
                let labels = [];
                if (cb.id) {
                    labels = [...document.querySelectorAll(`label[for="${cb.id}"]`)];
                }
                // Also check parent label
                let parent = cb.parentElement;
                while (parent) {
                    if (parent.tagName === 'LABEL') {
                        labels.push(parent);
                        break;
                    }
                    parent = parent.parentElement;
                }

                const labelBoxes = labels.map(l => l.getBoundingClientRect());

                // Test 44x44 square centered on the checkbox
                const half = 22;
                const cx = box.x + box.width / 2;
                const cy = box.y + box.height / 2;
                const points = [
                    [cx - half, cy - half],
                    [cx + half, cy - half],
                    [cx - half, cy + half],
                    [cx + half, cy + half],
                    [cx, cy],  // center
                ];

                let hitInputOrLabel = false;
                for (const [x, y] of points) {
                    const el = document.elementFromPoint(x, y);
                    if (el === cb || labels.includes(el) || labels.some(l => l.contains(el))) {
                        hitInputOrLabel = true;
                        break;
                    }
                }

                results.push({
                    id: cb.id || cb.name || 'unnamed',
                    boxWidth: box.width,
                    boxHeight: box.height,
                    labelCount: labels.length,
                    labelSizes: labelBoxes.map(lb => ({width: lb.width, height: lb.height})),
                    hitInputOrLabel,
                });
            }
            return results;
        }"""
    )


@pytest.mark.browser
def test_checkbox_tap_area_at_390px():
    """Every checkbox on the listed pages has a 44x44 tap area at 390 px.

    Asserts:
    - For each visible checkbox, a 44x44 px square centered on the checkbox
      hits the input or one of its labels.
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
                                label_sizes = "; ".join(
                                    f"{ls['width']:.0f}x{ls['height']:.0f}"
                                    for ls in cb["labelSizes"]
                                )
                                box_w = f"{cb['boxWidth']:.0f}"
                                box_h = f"{cb['boxHeight']:.0f}"
                                lbl_cnt = cb["labelCount"]
                                msg = (
                                    f"  {cb['id']}: box={box_w}x{box_h}, "
                                    f"labels={lbl_cnt} ({label_sizes}), "
                                    f"hit={cb['hitInputOrLabel']}"
                                )
                                print(msg)
                                if not cb["hitInputOrLabel"]:
                                    print(
                                        "    FAIL: 44x44 square around checkbox "
                                        "does not hit input or label"
                                    )
                                    all_passed = False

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
                        # Desktop checkboxes should be around 20px (1.25rem)
                        for cb in checkboxes:
                            assert 18 <= cb["width"] <= 22, (
                                f"Unexpected desktop checkbox width: {cb['width']}"
                            )
                            assert 18 <= cb["height"] <= 22, (
                                f"Unexpected desktop checkbox height: {cb['height']}"
                            )

                    finally:
                        context.close()
                finally:
                    browser.close()


def test_css_has_touch_target_rules():
    """Cheap always-run test (no browser) that reads components.css and asserts
    the phone block has the .form-check-input::after 44 px rule.
    """
    css_path = Path(__file__).parent.parent / "static" / "css" / "components.css"
    content = css_path.read_text()

    # Find the phone media query block
    assert "@media (max-width: 575.98px)" in content, (
        "Phone media query not found in components.css"
    )

    # Check for the ::after pseudo-element rule with 44px touch size
    assert ".form-check-input::after" in content, ".form-check-input::after rule not found"
    assert "var(--wm-size-touch)" in content, "var(--wm-size-touch) not used in components.css"
    assert "position: absolute" in content, "position: absolute not found for ::after"
    assert "translate(-50%, -50%)" in content, "transform translate not found"

    # Check for the td/th rule
    assert ":is(td, th):has(> .form-check-input)" in content, "td/th has() rule not found"
    assert "min-width: var(--wm-size-touch)" in content, "min-width touch rule not found"

    # Check accounts.css for the label rule
    accounts_css = Path(__file__).parent.parent / "static" / "css" / "areas" / "accounts.css"
    accounts_content = accounts_css.read_text()
    assert "label:has(> .form-check-input.wm-check-sm)" in accounts_content, (
        "label has() rule not found in accounts.css"
    )
    assert "min-width: var(--wm-size-touch)" in accounts_content, (
        "min-width touch rule not found in accounts.css"
    )
    assert "min-height: var(--wm-size-touch)" in accounts_content, (
        "min-height touch rule not found in accounts.css"
    )
