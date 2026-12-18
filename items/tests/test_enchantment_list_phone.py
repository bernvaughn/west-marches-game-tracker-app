"""Enchantments list: pencil icon, coin prices and phone fit (U667)."""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright

from items.models import Enchantment

pytestmark = pytest.mark.story("U667")


def _get(club, user):
    client = Client()
    client.force_login(user)
    Enchantment.objects.create(club=club, name_pattern="{base} +3", flat_cp=50000)
    return client, client.get(reverse("items:enchantments", args=[club.slug])).content.decode()


@pytest.mark.django_db
def test_price_uses_coin_display(club, club_admin):
    _, html = _get(club, club_admin)
    assert "coin coin-gp" in html
    assert "50000 cp" not in html


@pytest.mark.django_db
def test_edit_button_has_icon_and_name(club, club_admin):
    _, html = _get(club, club_admin)
    assert 'xlink:href="#pencil"' not in html
    assert '#pencil"' in html
    assert 'aria-label="Edit ' in html


@pytest.mark.browser
@pytest.mark.django_db
def test_enchantments_fit_390(live_server, club, club_admin):
    client, _ = _get(club, club_admin)
    sid = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 800})
            context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/items/enchantments/")
            page.wait_for_load_state("networkidle")
            fits = page.evaluate(
                "() => [...document.querySelectorAll('.wm-table-scroll')]"
                ".every(w => w.scrollWidth <= w.clientWidth)"
            )
            assert fits, "Enchantments table scrolls sideways at 390 px"
        finally:
            browser.close()
