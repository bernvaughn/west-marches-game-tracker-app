import pytest
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U822")
@pytest.mark.story("U823")
@pytest.mark.story("U824")
def test_sheet_tabs_phone_and_desktop(live_server, login, player, club, character):
    client = login(player)
    url = live_server.url + reverse("characters:detail", args=[club.slug, character.pk])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.context.add_cookies(
            [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
        )
        page.goto(url)
        tabs = page.get_by_role("tablist", name="Sheet sections").get_by_role("tab")
        panels = page.locator(".wm-sheet-tabpanel")
        expect(tabs).to_have_count(5)
        expect(panels.locator("visible=true")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        tabs.nth(4).click()
        expect(page.locator("#sheet-ledger")).to_be_visible()
        expect(page.locator("#sheet-combat")).to_be_hidden()
        assert page.url.endswith("?tab=journal")
        page.reload()
        expect(page.locator("#sheet-ledger")).to_be_visible()

        tabs.nth(4).focus()
        page.keyboard.press("Home")
        expect(tabs.first).to_be_focused()
        expect(page.locator("#sheet-combat")).to_be_visible()
        page.keyboard.press("ArrowRight")
        expect(page.locator("#sheet-abilities")).to_be_visible()

        page.goto(f"{url}#sheet-inventory")
        expect(page.locator("#sheet-inventory")).to_be_visible()
        expect(page.locator("#sheet-tab-inventory")).to_have_attribute("aria-selected", "true")
        expect(page.get_by_role("toolbar", name="Sheet actions")).to_be_visible()

        page.set_viewport_size({"width": 1280, "height": 900})
        page.goto(url)
        strip = page.get_by_role("tablist", name="Sheet sections")
        assert page.evaluate("(el) => el.scrollWidth <= el.clientWidth", strip.element_handle())
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U980")
def test_sheet_loads_a_tab_on_tap_and_every_tab_before_print(
    live_server, login, player, club, character
):
    client = login(player)
    url = live_server.url + reverse("characters:detail", args=[club.slug, character.pk])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.context.add_cookies(
            [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
        )
        page.goto(url)
        expect(page.locator("#sheet-ledger")).to_have_count(0)
        page.get_by_role("tab", name="Journal").click()
        expect(page.locator("#sheet-ledger")).to_be_visible()
        assert page.url.endswith("?tab=journal")

        page.goto(url)
        expect(page.locator("#sheet-inventory")).to_have_count(0)
        page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        expect(page.locator("[data-wm-lazy-panel]")).to_have_count(0)
        expect(page.locator("#sheet-inventory")).to_be_hidden()
        expect(page.locator("#sheet-combat")).to_be_visible()

        page.goto(f"{url}#sheet-armor-class")
        expect(page.locator("#sheet-armor-class")).to_be_visible()
        expect(page.locator("#sheet-tab-abilities")).to_have_attribute("aria-selected", "true")
        assert errors == []
        browser.close()
