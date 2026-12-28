"""Shop Sell button and phone text labels (U929, U930)."""

import re
from datetime import date

import pytest
from django.urls import reverse

from shops.models import Rotation, Shop
from shops.tests.test_shelf_accessibility_browser import _make_user, _seed_shop
from shops.tests.test_shop_phone_header import _open
from tests.browser import session_cookie


@pytest.fixture
def seeded(club):
    user = _make_user(club, "labels@example.com")
    shop = _seed_shop(club, user)
    shop.description = "A friendly corner shop."
    shop.save()
    other = Shop.objects.create(club=club, name="Second Stop", keeper_name="Sam")
    Rotation.objects.get(club=club, name="Always").shops.add(other)
    return user, shop


def _get(client, club, shop):
    return client.get(reverse("shops:detail", args=[club.slug, shop.id])).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U929")
def test_sell_link_in_toolbar(client, club, seeded):
    user, shop = seeded
    client.force_login(user)
    html = _get(client, club, shop)
    assert html.count('href="#your-inventory"') == 1
    toolbar = html.split("wm-shop-toolbar", 1)[1].split('id="stock"', 1)[0]
    assert 'href="#your-inventory"' in toolbar
    assert re.search(r'<section id="your-inventory" tabindex="-1"', html)


@pytest.mark.django_db
@pytest.mark.story("U929")
def test_sell_link_shows_with_no_stock(client, club):
    user = _make_user(club, "empty@example.com")
    shop = Shop.objects.create(club=club, name="Bare", keeper_name="Bo")
    Rotation.objects.create(club=club, name="Open", open_date=date(2000, 1, 1)).shops.add(shop)
    client.force_login(user)
    assert 'href="#your-inventory"' in _get(client, club, shop)


@pytest.mark.django_db
@pytest.mark.story("U930")
def test_icon_buttons_have_labels_and_names(client, club, seeded):
    user, shop = seeded
    client.force_login(user)
    html = _get(client, club, shop)
    for label in ("About", "Switch", "Leave"):
        assert f'<span class="wm-shop-icon-label" aria-hidden="true">{label}</span>' in html
    for name in ("Shop description", "Switch shop", "Leave the shop"):
        assert f'aria-label="{name}"' in html


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U929")
@pytest.mark.parametrize("width", [390, 1280])
def test_sell_jump_by_click_and_keyboard(live_server, login, club, seeded, width):
    from playwright.sync_api import sync_playwright

    user, shop = seeded
    url = reverse("shops:detail", args=[club.slug, shop.id])
    session_id = session_cookie(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, width)
        try:
            page.click(".wm-shop-sell-jump")
            assert page.evaluate("document.activeElement.id") == "your-inventory"
            page.reload()
            page.wait_for_load_state("networkidle")
            page.focus(".wm-shop-sell-jump")
            page.keyboard.press("Enter")
            assert page.evaluate("document.activeElement.id") == "your-inventory"
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U930")
def test_phone_labels_visible_and_header_short(live_server, login, club, seeded):
    from playwright.sync_api import sync_playwright

    user, shop = seeded
    url = reverse("shops:detail", args=[club.slug, shop.id])
    session_id = session_cookie(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, 390)
        try:
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
            visible = page.evaluate(
                "Array.from(document.querySelectorAll('.wm-shop-icon-label'))"
                ".map(el => el.offsetParent !== null)"
            )
            assert visible == [True, True, True]
            first = "document.querySelector('#stock .wm-shelf-item').getBoundingClientRect().top"
            top = page.evaluate(first)
            page.evaluate(
                "document.querySelectorAll('.wm-shop-icon-label').forEach(el => el.remove())"
            )
            assert top <= page.evaluate(first) + 2
        finally:
            browser.close()
        browser, page = _open(pw, live_server, session_id, url, 1280)
        try:
            visible = page.evaluate(
                "Array.from(document.querySelectorAll('.wm-shop-icon-label'))"
                ".map(el => el.offsetParent !== null)"
            )
            assert not any(visible)
        finally:
            browser.close()
