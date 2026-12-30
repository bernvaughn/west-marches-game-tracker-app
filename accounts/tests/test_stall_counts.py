"""The sheet and the dashboard count a stall the same way, and Manage opens the stall."""

from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from accounts.dashboard_providers import PlayerShopDashboardProvider, get_provider
from accounts.models import Membership
from items.models import Item
from ledger.services import Line, record
from player_characters import player_shop
from player_characters.models import JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1536")]


@pytest.fixture
def stall(club, character):
    """3 Torch, 1 Rope and 1 Lantern, all junk: 3 items, 5 units."""
    rows = {}
    for name, qty in (("Torch", 3), ("Rope", 1), ("Lantern", 1)):
        item = Item.objects.create(club=club, name=name, value_cp=100)
        record(character, "award", [Line(item=item, quantity=qty)])
        JunkMark.objects.create(character=character, item=item, quantity=qty)
        rows[name] = item
    character.shop_open = True
    character.save()
    return rows


def _card(club, character, player):
    class Req:
        pass

    req = Req()
    req.club, req.user = club, player
    membership = Membership.objects.get(user=player, club=club)
    return PlayerShopDashboardProvider().get_context(req, club, character, membership)


def _sheet(login, club, character, player):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url + "?tab=inventory").content.decode()


def test_counts_agree(login, club, character, player, stall):
    assert player_shop.for_sale_count(character) == 3
    assert _card(club, character, player)["listed_count"] == 3
    body = _sheet(login, club, character, player)
    assert "For sale in your stall:" in body
    assert "3 items</a>" in body


def test_counts_agree_after_a_unit_sells(login, club, character, player, stall):
    # Selling one unit of a 3-unit item leaves the item for sale.
    JunkMark.objects.filter(character=character, item=stall["Torch"]).update(quantity=2)
    assert player_shop.for_sale_count(character) == 3
    assert _card(club, character, player)["listed_count"] == 3
    # Selling the last unit of an item removes it from both counts.
    JunkMark.objects.filter(character=character, item=stall["Rope"]).delete()
    assert _card(club, character, player)["listed_count"] == 2
    assert "2 items</a>" in _sheet(login, club, character, player)


def test_one_item_five_units_counts_as_one_item_everywhere(login, club, character, player):
    item = Item.objects.create(club=club, name="Parchment", value_cp=100)
    record(character, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=character, item=item, quantity=5)
    character.shop_open = True
    character.save()

    req = SimpleNamespace()
    req.club, req.user = club, player
    membership = Membership.objects.get(user=player, club=club)
    result = get_provider("ready").get_context(req, club, character, membership)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["label"] == "1 item for sale in your stall"

    assert _card(club, character, player)["listed_count"] == 1

    body = _sheet(login, club, character, player)
    assert "For sale in your stall:" in body
    assert "1 item</a>" in body


def test_manage_opens_inventory_stall(login, club, character, player, stall):
    manage = _card(club, character, player)["manage_url"]
    base = reverse("characters:detail", args=[club.slug, character.pk])
    assert manage == base + "?tab=inventory#sheet-stall"
    body = login(player).get(manage.split("#")[0]).content.decode()
    assert 'id="sheet-stall"' in body
    assert "Open my stall" in body


@pytest.mark.browser
def test_stall_targets_are_tall_on_a_phone(live_server, club, character, player, stall):
    from playwright.sync_api import sync_playwright

    client = Client()
    client.force_login(get_user_model().objects.get(pk=player.pk))
    sid = client.cookies["sessionid"].value
    base = reverse("characters:detail", args=[club.slug, character.pk])
    size = """sel => { const r = document.querySelector(sel).getBoundingClientRect();
      return [r.width, r.height]; }"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width in (390, 320):
                ctx = browser.new_context(viewport={"width": width, "height": 844})
                ctx.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
                page = ctx.new_page()
                page.goto(live_server.url + base + "?tab=inventory")
                page.wait_for_load_state("networkidle")
                row = page.evaluate(size, ".wm-sheet-shop .form-switch")
                link = page.evaluate(size, ".wm-sheet-shop .wm-sheet-note a")
                assert row[1] >= 43.5, (width, row)
                # The Town link sits inside a sentence, so only its height is padded (U1064).
                assert link[1] >= 36, (width, link)
                page.goto(live_server.url + reverse("accounts:player_dashboard", args=[club.slug]))
                page.wait_for_load_state("networkidle")
                card = page.locator(".wm-dashboard-section:has(h3:text-is('Your stall'))")
                manage = card.get_by_role("link", name="Manage")
                assert manage.bounding_box()["height"] >= 43.5
                manage.click()
                page.wait_for_load_state("networkidle")
                top = page.evaluate(
                    "() => document.querySelector('#sheet-stall').getBoundingClientRect().top"
                )
                assert 0 <= top < 844, (width, top)
                ctx.close()
        finally:
            browser.close()
