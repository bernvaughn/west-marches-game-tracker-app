"""Browser test: one axe-core sweep over every named page and rule.

Run with: uv run pytest -m browser scripts/test_axe_sweep.py

Seeds the demo database once, logs in as player and GM (two logins in
total), then runs each named axe rule on each named page at 390 px and
1280 px, in light and dark colour schemes. Axe stays silent when a rule
matches no nodes, so every row also asserts an anchor element before the
rule runs and a rule can never look like a clean pass on an empty page.
The run fails once with every failing page, rule and node.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import sync_playwright

from scripts.flow_check_lib import fresh_demo_db, launch_browser, login, run_server
from tests.axe import axe_violations

pytestmark = [pytest.mark.browser, pytest.mark.story("U893")]

WIDTHS = (390, 1280)
SCHEMES = ("light", "dark")
HEIGHT = 844

# (url, role, rules, setup, anchor)
# setup(page, width) runs after the page loads; None means no setup.
# anchor is a CSS selector that must exist before axe runs, so axe's
# silence on a rule with no matching nodes can never look like a pass.


def open_town_filters(page, width):
    """Open the town filters on the shops index at phone width."""
    if width < 768:
        page.click(".wm-town-filter-toggle")
        page.wait_for_selector("#wm-town-filters.show")


def open_buy_modal(page, _width):
    """Open the buy pop-up from the first shop row."""
    page.locator('a[data-app-modal][hx-get*="/buy/"]').first.click()
    page.wait_for_selector("#app-modal.show .modal-title")


CHECKS = [
    ("/c/demo/shops/", "player", ("aria-allowed-attr",), open_town_filters, "#wm-town-filters"),
    ("/c/demo/accounts/dashboard/", "player", ("color-contrast",), None, "main"),
    ("/c/demo/shops/1/?view=table", "player", ("target-size",), None, "table"),
    (
        "/c/demo/characters/1/",
        "player",
        ("heading-order", "landmark-unique"),
        None,
        "#sheet-tab-overview-panel:not([hidden])",
    ),
    (
        "/c/demo/characters/1/?tab=abilities",
        "player",
        ("heading-order", "landmark-unique"),
        None,
        "#sheet-tab-abilities-panel:not([hidden])",
    ),
    (
        "/c/demo/characters/1/?tab=features",
        "player",
        ("heading-order", "landmark-unique"),
        None,
        "#sheet-tab-features-panel:not([hidden])",
    ),
    (
        "/c/demo/characters/1/?tab=spells",
        "player",
        ("heading-order", "landmark-unique"),
        None,
        "#sheet-tab-spells-panel:not([hidden])",
    ),
    (
        "/c/demo/characters/1/?tab=inventory",
        "player",
        ("heading-order", "landmark-unique", "scrollable-region-focusable", "target-size"),
        None,
        "#sheet-tab-inventory-panel:not([hidden])",
    ),
    ("/c/demo/characters/1/choices/", "player", ("target-size",), None, "form"),
    ("/c/demo/items/", "gm", ("target-size",), None, "table"),
    ("/c/demo/ledger/", "gm", ("target-size",), None, "table"),
    ("/c/demo/characters/bulk-award/", "gm", ("target-size",), None, "table"),
    ("/c/demo/shops/1/", "player", ("aria-dialog-name",), open_buy_modal, "#app-modal"),
]


@pytest.fixture(scope="module")
def sweep():
    """Seed once, start the server and browser, and log in as both roles."""
    with tempfile.TemporaryDirectory(prefix="axe-sweep-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                pages = {}
                try:
                    for role in ("player", "gm"):
                        context = browser.new_context(
                            viewport={"width": WIDTHS[0], "height": HEIGHT}
                        )
                        page = context.new_page()
                        login(page, server.base_url, role, env.get("DEMO_PASSWORD"))
                        pages[role] = (context, page)
                    yield server.base_url, pages
                finally:
                    for context, _page in pages.values():
                        context.close()
                    browser.close()


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("scheme", SCHEMES)
def test_axe_sweep(sweep, width, scheme):
    """Every named rule is clean on every named page at this width and scheme."""
    base_url, pages = sweep
    for _context, page in pages.values():
        page.set_viewport_size({"width": width, "height": HEIGHT})
        page.emulate_media(color_scheme=scheme)

    failures = []
    for url, role, rules, setup, anchor in CHECKS:
        context, page = pages[role]
        try:
            response = page.goto(f"{base_url}{url}", wait_until="networkidle")
            assert response is not None and response.status == 200, (
                f"{url}: HTTP {response.status if response else None}"
            )
            assert urlparse(page.url).path == urlparse(url).path, f"{url}: redirected to {page.url}"
            if setup:
                setup(page, width)
            if anchor:
                assert page.locator(anchor).count() > 0, f"{url}: anchor {anchor} missing"
        except AssertionError as exc:
            failures.append(f"{width} {scheme} {url} SETUP {exc}")
            continue
        for violation in axe_violations(page, rules):
            rule = violation["id"]
            for node in violation["nodes"]:
                target = " ".join(str(t) for t in node["target"])
                failures.append(f"{width} {scheme} {url} {rule} {target} {node['html']}")

    if failures:
        pytest.fail("axe violations:\n" + "\n".join(failures), pytrace=False)
