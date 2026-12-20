from urllib.parse import urlsplit

import pytest
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright


@pytest.mark.django_db
@pytest.mark.story("U824")
def test_design_tabs_render_selected_panel(client, django_user_model):
    admin = django_user_model.objects.create_superuser(email="tabs@example.com")
    client.force_login(admin)

    response = client.get(reverse("site_design"), {"tab": "b"})

    assert response.status_code == 200
    html = response.content.decode()
    assert 'role="tablist" aria-label="Sample panels"' in html
    assert html.count('role="tab" id="design-tab-') == 3
    assert html.count('role="tabpanel" id="design-tab-') == 3
    assert 'aria-controls="design-tab-b-panel" aria-selected="true" tabindex="0"' in html
    assert 'aria-labelledby="design-tab-b" tabindex="0" data-wm-tabpanel>' in html
    assert 'aria-labelledby="design-tab-a" tabindex="0" data-wm-tabpanel hidden>' in html
    assert 'aria-labelledby="design-tab-c" tabindex="0" data-wm-tabpanel hidden>' in html


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U824")
@pytest.mark.story("U823")
def test_design_tabs_keyboard_links_layout_and_print(client, django_user_model, live_server):
    admin = django_user_model.objects.create_superuser(email="tabs@example.com")
    client.force_login(admin)
    url = live_server.url + reverse("site_design")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.context.add_cookies(
            [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
        )
        page.goto(f"{url}?sort=name#component-tabs")
        sample = page.locator("#component-tabs")
        strip = sample.get_by_role("tablist")
        tabs = strip.get_by_role("tab")
        panels = sample.locator("[data-wm-tabpanel]")
        expect(tabs).to_have_count(3)

        def expect_active(index):
            expect(tabs.nth(index)).to_have_attribute("aria-selected", "true")
            expect(strip.locator('[tabindex="0"]')).to_have_count(1)
            expect(tabs.nth(index)).to_have_attribute("tabindex", "0")
            expect(panels.nth(index)).to_be_visible()
            expect(sample.get_by_role("tabpanel")).to_have_count(1)

        expect_active(0)
        tabs.first.focus()
        for key, index in [
            ("ArrowLeft", 2),
            ("ArrowRight", 0),
            ("ArrowRight", 1),
            ("End", 2),
            ("Home", 0),
        ]:
            page.keyboard.press(key)
            expect_active(index)
            expect(tabs.nth(index)).to_be_focused()
        assert urlsplit(page.url).query == "sort=name"

        page.evaluate("history.replaceState({ sample: true }, '')")
        tabs.nth(1).click()
        expect_active(1)
        assert page.evaluate("history.state.sample")
        assert urlsplit(page.url).query == "sort=name&tab=b"
        assert urlsplit(page.url).fragment == "component-tabs"
        page.reload()
        expect_active(1)

        page.evaluate("location.hash = 'design-tab-c-content'")
        expect_active(2)
        expect(page.locator("#design-tab-c-content")).to_be_in_viewport()
        page.goto(f"{url}?tab=b#design-tab-c-content")
        expect_active(2)
        expect(page.locator("#design-tab-c-content")).to_be_in_viewport()

        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        width, scroll_width, scroll_left = strip.evaluate(
            "el => [el.clientWidth, el.scrollWidth, el.scrollLeft]"
        )
        assert scroll_width > width
        assert scroll_left > 0
        box = tabs.last.bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= 390
        page.set_viewport_size({"width": 1280, "height": 800})
        assert strip.evaluate("el => el.scrollWidth === el.clientWidth")

        tabs.nth(0).click()
        expect_active(0)
        page.evaluate(
            "document.body.dispatchEvent("
            "new CustomEvent('htmx:load', {bubbles: true, detail: {elt: document.body}}))"
        )
        expect_active(0)

        page.emulate_media(media="print")
        expect(strip).to_be_hidden()
        for panel in panels.all():
            expect(panel).to_be_visible()
