import pytest
from django.urls import reverse
from playwright.sync_api import sync_playwright

pytestmark = [pytest.mark.story("U987"), pytest.mark.browser]

BOXES = [("overview", ".wm-sheet-combat"), ("inventory", "#sheet-inventory")]
REMOVE = "document.querySelectorAll('.wm-explain-wrap').forEach(e => e.remove())"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_sheet_explain_keeps_grid_size(width, scheme, live_server, login, player, club, funded):
    client = login(player)
    base = live_server.url + reverse("characters:detail", args=[club.slug, funded.pk])
    cookie = [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": base}]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(viewport={"width": width, "height": 844}, color_scheme=scheme)
            ctx.add_cookies(cookie)
            page = ctx.new_page()
            for tab, sel in BOXES:
                page.goto(f"{base}?tab={tab}")
                page.wait_for_load_state("networkidle")
                page.evaluate("document.fonts.ready")
                box = page.locator(sel).first
                with_controls = box.bounding_box()["height"]
                if tab == "overview":
                    page.locator(".wm-sheet-combat [data-wm-explain]").first.click()
                    bubble = page.locator(".wm-sheet-combat [role='note']:visible").first
                    rect = bubble.bounding_box()
                    assert rect["x"] >= 0 and rect["x"] + rect["width"] <= width
                    page.emulate_media(media="print")
                    assert page.locator(".wm-explain:visible").count() == 0
                    page.emulate_media(media="screen")
                page.evaluate(REMOVE)
                assert abs(box.bounding_box()["height"] - with_controls) < 1, (tab, sel)
        finally:
            browser.close()
