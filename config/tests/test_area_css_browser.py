"""Browser test: pages stay styled when each area loads only its own style file (U972)."""

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from scripts.screenshot_pages import PAGES, ROLES, demo_objects, extra_fixtures

pytestmark = [pytest.mark.story("U972"), pytest.mark.browser]

BY_NAME = {p.name: p for p in PAGES}
VIEWPORTS = [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]

# page name, selector, CSS property, expected value test. Each rule is in a different style file.
CHECKS = [
    ("shops-detail-caravan", ".wm-shops-panel", "backgroundImage", lambda v: v != "none"),
    ("characters-detail-alice", ".wm-sheet-header", "display", lambda v: v != "inline"),
    ("characters-detail-alice", ".wm-favorite-form", "marginTop", lambda v: v == "0px"),
    ("club-home-alice", ".wm-dashboard-grid", "display", lambda v: v == "grid"),
]

BY_NAME_USED = {c[0] for c in CHECKS}


def _session_id(email):
    client = Client()
    client.force_login(User.objects.get(email=email))
    return client.cookies["sessionid"].value


def _style(page, selector, prop):
    return page.evaluate(
        """([sel, prop]) => {
          const el = document.querySelector(sel);
          return el ? getComputedStyle(el)[prop] : null;
        }""",
        [selector, prop],
    )


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["wide", "phone"])
def test_areas_keep_their_styles(viewport, transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    extra_fixtures()
    demo = demo_objects()
    session_id = _session_id(ROLES["alice"])
    urls = {name: live_server.url + BY_NAME[name].url(demo) for name in BY_NAME_USED}
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport=viewport)
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            for name, selector, prop, ok in CHECKS:
                tab = "?tab=inventory" if selector == ".wm-favorite-form" else ""
                page.goto(urls[name] + tab)
                page.wait_for_load_state("networkidle")
                value = _style(page, selector, prop)
                assert value is not None and ok(value), (name, selector, prop, value)
            # The item details modal opens on the sheet. Its catalogue styles must apply.
            page.goto(urls["characters-detail-alice"] + "?tab=inventory")
            page.wait_for_load_state("networkidle")
            page.locator("a.wm-item-info[data-app-modal]").first.dispatch_event("click")
            page.wait_for_selector(
                "#app-modal.show .wm-ledger, #app-modal.show .wm-theme-catalogue"
            )
            value = _style(page, "#app-modal .wm-ledger, #app-modal .wm-theme-catalogue", "color")
            assert value and value != "rgb(33, 37, 41)", value
        finally:
            browser.close()
