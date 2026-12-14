"""Browser coverage for shelf keyboard and phone access (U264-U266).

Chromium at a 390 px phone viewport with 40 stock rows across five
departments, including long unbroken names that must wrap. Covered with
Playwright; run with ``-m browser``. Excluded from the default test run.

The page uses the real shop detail view, the real shelf markup and the real
shared buy modal — no partials or helpers are rendered directly.
"""

import re
from collections import Counter
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect

from accounts.models import Membership
from items.models import Item
from items.tests.factories import make_item_tag
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopStock
from shops.tests.conftest import make_departments


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _make_user(club, email):
    User = get_user_model()
    user = User.objects.create_user(email, password="unused")
    membership = Membership.objects.create(user=user, club=club)
    Character.objects.create(club=club, owner=membership, name="Aria")
    record(Character.objects.get(club=club, owner=membership), "award", [Line(coins=1000)])
    return user


def _seed_shop(club, user):
    """One shop, five departments, eight items each (40 stock rows)."""
    shop = Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    rotation = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rotation.shops.add(shop)
    tags = [
        make_item_tag(club, "Weaponry"),
        make_item_tag(club, "Potions"),
        make_item_tag(club, "Armoury"),
        make_item_tag(club, "Tools"),
        make_item_tag(club, "Generalgoods"),
    ]
    make_departments(shop, *tags)
    for index, tag in enumerate(tags):
        for n in range(8):
            name = f"Shelf item {index}-{n}"
            if n == 0:
                # Long unbroken name: must wrap inside the shelf card.
                name = "A" * 40
            item = Item.objects.create(club=club, name=name, value_cp=100)
            item.tags.add(tag)
            ShopStock.objects.create(shop=shop, item=item, quantity=1)
    return shop


@pytest.fixture
def aisle_url(club):
    def _url(shop):
        return reverse("shops:detail", args=[club.slug, shop.id])

    return _url


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U266")
@pytest.mark.story("U265")
def test_forty_items_fit_on_phone(live_server, login, club, aisle_url):
    """At 390 px: two columns at most, no sideways scroll, 44 px tap targets."""
    user = _make_user(club, "buyer@example.com")
    shop = _seed_shop(club, user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            try:
                page.goto(live_server.url + aisle_url(shop))
                page.wait_for_load_state("networkidle")

                items = page.locator("#stock .wm-shelf-item")
                infos = page.locator("#stock .wm-shelf-info")
                assert items.count() == 40, f"expected 40 shelf items, found {items.count()}"
                assert infos.count() == 40

                # No sideways scroll at phone width.
                scroll_width = page.evaluate("document.documentElement.scrollWidth")
                assert scroll_width <= 390, f"page scrolls sideways: {scroll_width} px"

                # At most two columns: no row holds more than two shelf cards.
                tops = page.evaluate(
                    "Array.from(document.querySelectorAll('#stock .wm-shelf-item'))"
                    ".map(el => Math.round(el.getBoundingClientRect().top))"
                )
                per_row = Counter(tops)
                assert max(per_row.values()) <= 2, f"more than two columns: {per_row}"

                # Every control is its own 44 x 44 px hit area.
                for locator in (items, infos):
                    for i in range(locator.count()):
                        box = locator.nth(i).bounding_box()
                        assert box is not None, f"control {i} has no box"
                        assert box["width"] >= 44, f"control {i} too narrow: {box}"
                        assert box["height"] >= 44, f"control {i} too short: {box}"
            finally:
                context.close()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U264")
def test_tab_enter_escape_returns_focus(live_server, login, club, aisle_url):
    """Tab reaches an item, Enter opens the buy modal, Escape returns focus."""
    user = _make_user(club, "buyer@example.com")
    shop = _seed_shop(club, user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            try:
                page.goto(live_server.url + aisle_url(shop))
                page.wait_for_load_state("networkidle")

                first_item = page.locator("#stock .wm-shelf-item").first
                first_info = page.locator("#stock .wm-shelf-info").first
                second_item = page.locator("#stock .wm-shelf-item").nth(1)

                # Tab from the toolbar until the first item control has focus.
                reached = False
                for _ in range(60):
                    page.keyboard.press("Tab")
                    if first_item.evaluate("el => el === document.activeElement"):
                        reached = True
                        break
                assert reached, "Tab never reached the first shelf item"
                expect(first_item).to_be_focused()

                # One tab stop per control: item, then its sibling "i" link,
                # then the next item.
                page.keyboard.press("Tab")
                expect(first_info).to_be_focused()
                page.keyboard.press("Tab")
                expect(second_item).to_be_focused()

                # Come back to the first item: it is the modal opener now.
                first_item.focus()

                # Enter opens the buy modal.
                page.keyboard.press("Enter")
                modal = page.locator("#app-modal")
                expect(modal).to_be_visible()
                expect(modal.locator(".modal-title")).to_have_text(re.compile(r"^Buy "))

                # Escape closes the modal and returns focus to the item link.
                page.keyboard.press("Escape")
                expect(modal).to_be_hidden()
                expect(first_item).to_be_focused()
            finally:
                context.close()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U264")
def test_space_activates_shelf_control(live_server, login, club, aisle_url):
    """Space opens the buy modal and Escape returns focus to the item."""
    user = _make_user(club, "buyer@example.com")
    shop = _seed_shop(club, user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            try:
                page.goto(live_server.url + aisle_url(shop))
                page.wait_for_load_state("networkidle")

                first_item = page.locator("#stock .wm-shelf-item").first
                first_item.focus()

                page.keyboard.press(" ")
                modal = page.locator("#app-modal")
                expect(modal).to_be_visible()

                page.keyboard.press("Escape")
                expect(modal).to_be_hidden()
                expect(first_item).to_be_focused()
            finally:
                context.close()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U256")
def test_space_activates_view_switch(live_server, login, club, aisle_url):
    """Space on the Show table link switches views without sideways scroll."""
    user = _make_user(club, "buyer@example.com")
    shop = _seed_shop(club, user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            try:
                page.goto(live_server.url + aisle_url(shop))
                page.wait_for_load_state("networkidle")

                switch = page.get_by_role("button", name="Show table")
                expect(switch).to_be_visible()
                switch.focus()

                page.keyboard.press(" ")
                expect(page.locator("#stock .wm-shop-stock")).to_be_visible()
                expect(page.locator("#stock .wm-shelf-item")).to_have_count(0)

                # The page still fits: no sideways scroll after the swap.
                assert page.evaluate("document.documentElement.scrollWidth") <= 390
            finally:
                context.close()
        finally:
            browser.close()
