import json

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, record
from shops.models import ShopStock
from shops.selling import sell
from shops.services import ShopClosed, ShopError

pytestmark = [pytest.mark.django_db, pytest.mark.story("U3")]


@pytest.fixture
def loot(character, item):
    record(character, "award", [Line(item=item, quantity=3)])
    return item


@pytest.fixture
def other_item(other_club):
    return Item.objects.create(club=other_club, name="Gem", value_cp=500)


def _coins(entry):
    return sum(line.coins for line in entry.lines.all())


def test_stocked_item_uses_override(character, shop, always_open, stock, loot):
    stock.buy_percent = 80
    stock.save()
    entry = sell(character, shop, loot, 2)
    assert entry.kind == "sale" and entry.shop == shop
    assert _coins(entry) == 160
    assert entry.lines.filter(item=loot, quantity=-2).count() == 1
    assert entry.lines.filter(item__isnull=True, coins=160).count() == 1
    assert entry.note == "Sold 2 × Rope to Lantern"


def test_unstocked_item_uses_default_and_no_stock_row(character, shop, always_open, loot):
    entry = sell(character, shop, loot, 1)
    assert _coins(entry) == 50
    assert not ShopStock.objects.filter(shop=shop).exists()


def test_stock_unchanged(character, shop, always_open, stock, loot):
    sell(character, shop, loot, 1)
    stock.refresh_from_db()
    assert stock.quantity == 2


def test_closed_shop_refused(character, closed_shop, loot):
    before = LedgerEntry.objects.count()
    with pytest.raises(ShopClosed):
        sell(character, closed_shop, loot, 1)
    assert LedgerEntry.objects.count() == before


def test_quantity_zero(character, shop, always_open, loot):
    with pytest.raises(ShopError):
        sell(character, shop, loot, 0)


def test_other_club_shop_refused(character, other_shop, loot):
    with pytest.raises(ShopError):
        sell(character, other_shop, loot, 1)


def url(club, shop, item):
    return reverse("shops:sell_item", args=[club.slug, shop.id, item.id])


def test_post_success(club, player, login, character, shop, always_open, loot):
    r = login(player).post(
        url(club, shop, loot),
        {"character": character.id, "quantity": 2, "confirmed": "1"},
    )
    assert r.status_code == 302
    assert r.url == reverse("shops:detail", args=[club.slug, shop.id])
    entry = LedgerEntry.objects.get(kind="sale")
    assert entry.created_by == player


def test_closed_shop_404(club, player, login, character, closed_shop, loot):
    c = login(player)
    assert c.get(url(club, closed_shop, loot)).status_code == 404
    r = c.post(url(club, closed_shop, loot), {"character": character.id})
    assert r.status_code == 404


def test_cross_club_shop_404(club, player, login, other_shop, loot):
    assert login(player).post(url(club, other_shop, loot), {"quantity": 1}).status_code == 404


def test_get_redirects_to_shop(club, player, login, shop, always_open, loot):
    r = login(player).get(url(club, shop, loot))
    assert r.status_code == 302
    assert r.url == reverse("shops:detail", args=[club.slug, shop.id])


def test_other_club_item_404(club, player, login, character, shop, always_open, other_item):
    r = login(player).post(url(club, shop, other_item), {"character": character.id, "quantity": 1})
    assert r.status_code == 404
    assert not LedgerEntry.objects.filter(kind="sale").exists()


def test_non_member_404(club, other_club, login, shop, always_open, site_admin, loot):
    from accounts.models import User

    stranger = User.objects.create_user("x@example.com", password="pw", display_name="X")
    assert login(stranger).post(url(club, shop, loot), {"quantity": 1}).status_code == 404


def test_htmx_post_sends_toast_not_queued_message(
    club, player, login, character, shop, always_open, loot
):
    """An HTMX per-row sell returns the toast in HX-Trigger and queues no message."""
    c = login(player)
    r = c.post(
        url(club, shop, loot),
        {"character": character.id, "quantity": 1, "confirmed": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 204
    trigger = json.loads(r.headers["HX-Trigger"])
    assert trigger["toast"]["type"] == "success"
    assert "Sold" in trigger["toast"]["message"]
    assert loot.name in trigger["toast"]["message"]
    assert str(shop) in trigger["toast"]["message"]
    # No session message is queued for an HTMX sale (it would show up stale
    # on the next full page load).
    assert list(get_messages(r.wsgi_request)) == []


def test_htmx_post_your_inventory_sends_toast_not_queued_message(
    club, player, login, character, shop, always_open, loot
):
    """An HTMX sell targeted at #your-inventory also returns the toast header."""
    c = login(player)
    r = c.post(
        url(club, shop, loot),
        {"character": character.id, "quantity": 1, "confirmed": "1"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="#your-inventory",
    )
    assert r.status_code == 200
    assert b'id="your-inventory"' in r.content
    trigger = json.loads(r.headers["HX-Trigger"])
    assert trigger["toast"]["type"] == "success"
    assert list(get_messages(r.wsgi_request)) == []
