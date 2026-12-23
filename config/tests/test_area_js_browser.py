"""Browser test: pages load only the scripts they need, and the item picker still works (U972)."""

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from scripts.screenshot_pages import (
    MODAL_OPENERS,
    MODAL_SELECTORS,
    PAGES,
    ROLES,
    demo_objects,
    extra_fixtures,
)

pytestmark = [pytest.mark.story("U972"), pytest.mark.browser]

BY_NAME = {p.name: p for p in PAGES}
VIEWPORTS = [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]


def _session_id(email):
    client = Client()
    client.force_login(User.objects.get(email=email))
    return client.cookies["sessionid"].value


def _open(browser, viewport, live_server, session_id, errors):
    context = browser.new_context(viewport=viewport)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def _goto(page, live_server, url):
    page.goto(live_server.url + url)
    page.wait_for_load_state("networkidle")


def _pick(page, root):
    box = page.locator(f"{root} input[type='search'][name='q']").first
    box.fill("a")
    results = page.locator(f"{root} .wm-item-picker-result")
    results.first.wait_for()
    results.first.click()
    assert page.locator(
        f"{root} .wm-item-picker-chip, {root} [data-item-picker] input[type=hidden]"
    )


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["wide", "phone"])
def test_scripts_load_where_needed(viewport, transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    extra_fixtures()
    demo = demo_objects()
    sessions = {role: _session_id(ROLES[role]) for role in ("gm", "alice")}
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            errors = []
            gm = _open(browser, viewport, live_server, sessions["gm"], errors)
            _goto(gm, live_server, BY_NAME["shops-stock-add"].url(demo))
            _pick(gm, "main")

            inbox = BY_NAME["inbox-give-items-modal"]
            _goto(gm, live_server, inbox.url(demo))
            gm.locator(MODAL_OPENERS["give_items_modal"]).first.click()
            gm.locator(MODAL_SELECTORS["give_items_modal"]).first.click()
            gm.wait_for_selector("#app-modal.show [data-item-picker]")
            _pick(gm, "#app-modal")

            alice = _open(browser, viewport, live_server, sessions["alice"], errors)
            for name in ("club-home-alice", "shops-detail-caravan"):
                _goto(alice, live_server, BY_NAME[name].url(demo))
                assert alice.locator('script[src*="item_picker"]').count() == 0, name
            _goto(alice, live_server, BY_NAME["characters-detail-alice"].url(demo))
            assert alice.locator('script[src*="container_open"]').count() == 1
            assert errors == []
        finally:
            browser.close()
