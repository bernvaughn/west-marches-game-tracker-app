import pytest
from django.urls import reverse

from items.tests.factories import make_item_tag
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry
from shops.seeding import seed_default_general_store
from tests.browser import open_page, session_cookie

pytestmark = [pytest.mark.story("U1766"), pytest.mark.browser]


def test_general_store_on_phone(live_server, club, club_admin):
    from playwright.sync_api import expect, sync_playwright

    seed_default_general_store(club)
    shop = Shop.objects.get(club=club, name="General Store")
    ShopBuyEntry.objects.create(shop=shop, item=shop.stock.first().item)
    ShopBuyTagEntry.objects.create(shop=shop, tag=make_item_tag(club, name="Silverware"))
    url = reverse("shops:manage_edit", args=[club.slug, shop.pk])
    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, url, width=375)
        try:
            opened = page.locator(
                "[data-wm-phone-fold-group] [aria-expanded=true].wm-phone-fold-toggle"
            )
            expect(opened).to_have_count(1)
            expect(opened).to_contain_text("Stock")
            expect(page.locator(".wm-fold-summary:visible")).to_have_count(6)
            height = page.evaluate("document.documentElement.scrollHeight")
            assert height < 3000, height
            rows = page.locator("#stock-rows tr:visible")
            expect(rows).to_have_count(20)
            for width in (320, 375, 414):
                page.set_viewport_size({"width": width, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                small = page.locator("#stock :is(a,button,input):visible").evaluate_all(
                    "els => els.filter(e => e.offsetHeight < 44).map(e => e.outerHTML)"
                )
                assert not small, small

                for fold in page.locator(".wm-phone-fold-toggle").all():
                    fold.click()
                    expect(opened).to_have_count(1)
                    assert page.evaluate("document.documentElement.scrollWidth") <= width
                page.locator("#stock .wm-phone-fold-toggle").click()
            last = page.locator("#stock-rows tr").last.get_attribute("data-wm-filter-text")
            search = page.get_by_label("Search stock")
            search.fill(last.upper())
            assert 0 < rows.count() < 20
            assert all(last in text for text in rows.all_text_contents())
            search.fill("no such gear")
            expect(page.get_by_text("No lines match.")).to_be_visible()
            search.fill("")
            assert rows.count() > 20
            page.locator("#shop-look .wm-phone-fold-toggle").click()
            expect(opened).to_have_count(1)
            expect(opened).to_contain_text("Look")
            page.locator("#shop-look button[type=submit]").click()
            page.wait_for_url("**/#shop-look")
            expect(opened).to_contain_text("Look")
            page.goto(live_server.url + url + "#buy-list")
            expect(opened).to_contain_text("Buy list")
            page.get_by_label("Search buy list").fill("silverware")
            expect(page.locator("#buy-items tr")).to_be_hidden()
            expect(page.locator("#buy-tags tr")).to_be_visible()
            page.locator("#stock .wm-phone-fold-toggle").click()
            rows.first.locator(".wm-row-menu-toggle").click()
            expect(rows.first.get_by_text("Remove", exact=True)).to_be_visible()
            rows.first.get_by_text("Edit", exact=True).click()
            page.get_by_role("button", name="Save", exact=True).click()
            page.wait_for_url("**/#stock")
            expect(opened).to_contain_text("Stock")

            page.set_viewport_size({"width": 1280, "height": 800})
            expect(page.locator(".wm-phone-fold-toggle")).to_have_count(0)
            expect(page.locator("#stock .wm-row-menu-toggle").first).to_be_hidden()
            expect(rows.first.get_by_text("Edit", exact=True)).to_be_visible()
            expect(rows.first.get_by_text("Remove", exact=True)).to_be_visible()
            expect(page.locator(".wm-shop-editor .wm-section:visible")).to_have_count(6)
            page.set_viewport_size({"width": 320, "height": 800})
            create = reverse("shops:manage_create", args=[club.slug])
            page.goto(live_server.url + create)
            expect(opened).to_contain_text("Details")
            page.locator("#shop-look .wm-phone-fold-toggle").click()
            page.locator("#shop-look button[type=submit]").click()
            expect(page.locator("#shop-details input[name=name]")).to_be_focused()
        finally:
            browser.close()
