"""Browser test: the buy sheet on a phone and on a desktop, in light and dark.

At 390 px the sheet sits at the bottom and is only as tall as its content, the
stepper buttons are 44 px or more, and nothing scrolls sideways. At 1280 px the
dialog is centred. Run with ``-m browser``.
"""

import pytest

from ledger.services import Line, record
from shops.tests.test_shop_buy_button_browser import _make_shop, _session_id


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U686")
@pytest.mark.story("U687")
@pytest.mark.story("U688")
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_buy_sheet_layout(live_server, scheme):
    from playwright.sync_api import sync_playwright

    club, user, shop = _make_shop()
    record(club.characters.get(), "award", [Line(coins=100000)])
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width, height in ((390, 844), (1280, 800)):
                context = browser.new_context(
                    color_scheme=scheme, viewport={"width": width, "height": height}
                )
                context.add_cookies(
                    [{"name": "sessionid", "value": session_id, "url": live_server.url}]
                )
                page = context.new_page()
                try:
                    page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/?view=table")
                    page.wait_for_load_state("networkidle")
                    page.locator("td.actions a.btn").first.click()
                    page.wait_for_selector("#app-modal.show .wm-qty-stepper")
                    page.wait_for_timeout(500)
                    before = page.locator("#buy-summary .wm-buy-total").inner_text()
                    page.locator('#app-modal [data-wm-step="1"]').click()
                    page.wait_for_function(
                        "(b) => document.querySelector('#buy-summary .wm-buy-total')"
                        ".textContent.trim() !== b",
                        arg=before.strip(),
                    )
                    assert page.locator("#app-modal input[name=quantity]").input_value() == "2"
                    for sel in ('[data-wm-step="1"]', '[data-wm-step="-1"]'):
                        box = page.locator(f"#app-modal {sel}").bounding_box()
                        assert box["width"] >= 44 and box["height"] >= 44, box
                    details = page.locator("#app-modal details.wm-price-details")
                    assert details.get_attribute("open") is None
                    content = page.locator("#app-modal .modal-content").bounding_box()
                    if width == 390:
                        assert abs(content["y"] + content["height"] - height) <= 1, content
                        assert content["height"] < height, content
                    else:
                        assert content["y"] > 0 and content["y"] + content["height"] < height
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                finally:
                    context.close()
        finally:
            browser.close()
