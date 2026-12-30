"""Browser check: lowering the quantity enables the Buy button without a reload."""

import pytest

from shops.tests.test_stall_buy_sheet_browser import _make_stall, _open_sheet
from tests.browser import context_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U2402")]


def test_stall_buy_button_follows_quantity(live_server):
    from playwright.sync_api import sync_playwright

    club, user, seller = _make_stall(100)
    session_id = session_cookie(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id, width=375, height=812)
            _open_sheet(page, live_server, club, seller)
            page.locator('#app-modal [data-wm-step="1"]').click()
            page.wait_for_selector("#buy-short:not([hidden])")
            assert page.locator("#buy-submit").is_disabled()
            page.locator('#app-modal [data-wm-step="-1"]').click()
            page.wait_for_selector("#buy-short[hidden]", state="attached")
            assert page.locator("#buy-submit").is_enabled()
            page.context.close()
        finally:
            browser.close()
