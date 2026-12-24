"""The shop table has named columns, a caption and info links that nothing covers (U886)."""

import re

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from shops.models import Shop
from tests.axe import assert_no_axe_violations

pytestmark = pytest.mark.story("U886")


@pytest.mark.django_db
def test_stock_table_has_scoped_headers_and_caption(login, player, club, shop, always_open, stock):
    url = reverse("shops:detail", args=[club.slug, shop.id]) + "?view=table"
    body = login(player).get(url).content.decode()
    head = re.search(r"<thead>(.*?)</thead>", body, re.S).group(1)
    cells = re.findall(r"<th\b[^>]*>", head)
    assert len(cells) == 5
    assert all('scope="col"' in cell for cell in cells)
    assert f'<caption class="visually-hidden">Stock of {shop.name}</caption>' in body


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_info_links_are_big_enough(viewport, scheme, transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    shop = Shop.objects.get(club__slug="demo", name="General Store")
    path = reverse("shops:detail", args=["demo", shop.pk]) + "?view=table"
    client = Client()
    client.force_login(User.objects.get(email="alice@example.com"))
    session_id = client.cookies["sessionid"].value
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport=viewport, color_scheme=scheme)
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + path)
            page.wait_for_load_state("networkidle")
            assert page.locator(".wm-shop-stock a.wm-item-info").count() > 0
            assert_no_axe_violations(page, ["target-size"])
            assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
