"""Phone shop page: department chips and short header (U927)."""

import re
from collections import Counter

import pytest
from django.urls import reverse

from shops.tests.test_shelf_accessibility_browser import _make_user, _seed_shop, _session_id


@pytest.fixture
def seeded(club):
    user = _make_user(club, "buyer@example.com")
    shop = _seed_shop(club, user)
    return user, shop


@pytest.mark.django_db
@pytest.mark.story("U927")
def test_chip_row_links_each_department(client, club, seeded):
    user, shop = seeded
    client.force_login(user)
    html = client.get(reverse("shops:detail", args=[club.slug, shop.id])).content.decode()
    assert "wm-shelf-chips-nav" in html
    hrefs = re.findall(r'class="wm-shelf-chip" href="#(shelf-[^"]+)"', html)
    assert len(hrefs) == 5
    for target in hrefs:
        assert f'id="{target}"' in html


@pytest.mark.django_db
@pytest.mark.story("U927")
def test_no_chip_row_without_departments(client, club):
    from datetime import date

    from items.models import Item
    from shops.models import Rotation, Shop, ShopStock

    user = _make_user(club, "plain@example.com")
    shop = Shop.objects.create(club=club, name="Plain", keeper_name="Pat")
    rotation = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rotation.shops.add(shop)
    ShopStock.objects.create(
        shop=shop, item=Item.objects.create(club=club, name="Rope", value_cp=100), quantity=1
    )
    client.force_login(user)
    html = client.get(reverse("shops:detail", args=[club.slug, shop.id])).content.decode()
    assert "wm-shelf-chips-nav" not in html
    assert 'id="shelf-plain"' in html


def _open(pw, live_server, session_id, url, width):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 844})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + url)
    page.wait_for_load_state("networkidle")
    return browser, page


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U927")
def test_phone_layout_and_chip_jump(live_server, login, club, seeded):
    from playwright.sync_api import sync_playwright

    user, shop = seeded
    url = reverse("shops:detail", args=[club.slug, shop.id])
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, 390)
        try:
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
            tops = page.evaluate(
                "Array.from(document.querySelectorAll('#stock .wm-shelf-item'))"
                ".map(el => Math.round(el.getBoundingClientRect().top))"
            )
            assert Counter(tops[:2]).most_common(1)[0][1] == 2
            assert Counter(tops)[tops[0]] == 2
            assert page.evaluate(
                "(() => { const r = document.querySelector('.wm-shelf-chips');"
                " return r.scrollWidth > r.clientWidth; })()"
            )
            assert page.evaluate(
                "(() => { const n = document.querySelector('.wm-shop-keeper-name');"
                " const b = document.querySelector('.wm-shop-iconbar');"
                " return n.getBoundingClientRect().right <= b.getBoundingClientRect().left + 1;"
                " })()"
            )
            chip = page.locator(".wm-shelf-chip").nth(3)
            target = chip.get_attribute("href").lstrip("#")
            chip.click()
            page.wait_for_timeout(2000)
            page.keyboard.press("Tab")
            owner = page.evaluate("document.activeElement.closest('.wm-shelf-department')?.id")
            assert owner == target
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U927")
def test_desktop_hides_chips(live_server, login, club, seeded):
    from playwright.sync_api import sync_playwright

    user, shop = seeded
    url = reverse("shops:detail", args=[club.slug, shop.id])
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, 1280)
        try:
            assert not page.locator(".wm-shelf-chips-nav").is_visible()
            tops = page.evaluate(
                "Array.from(document.querySelectorAll('#stock .wm-shelf-item'))"
                ".map(el => Math.round(el.getBoundingClientRect().top))"
            )
            assert Counter(tops).most_common(1)[0][1] > 2
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U927")
@pytest.mark.parametrize("width", [375, 360])
def test_keeper_name_wraps_between_words_only(live_server, club, seeded, width):
    from datetime import date

    from playwright.sync_api import sync_playwright

    from shops.models import Rotation, Shop

    user, _ = seeded
    shop = Shop.objects.create(
        club=club, name="Packwell's", keeper_name="Mabel Packwell", description="A fine shop."
    )
    other = Shop.objects.create(club=club, name="Second shop", keeper_name="Pat")
    rotation = Rotation.objects.create(club=club, name="Open", open_date=date(2000, 1, 1))
    rotation.shops.add(shop, other)
    url = reverse("shops:detail", args=[club.slug, shop.id])
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, width)
        try:
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            rects = page.evaluate(
                """() => {
                    const node = document.querySelector('.wm-shop-keeper-name').firstChild;
                    const text = node.textContent;
                    return [...text.matchAll(/\\S+/g)].map(m => {
                        const r = document.createRange();
                        r.setStart(node, m.index);
                        r.setEnd(node, m.index + m[0].length);
                        return r.getClientRects().length;
                    });
                }"""
            )
            assert rects == [1, 1]
        finally:
            browser.close()
