import pytest
from django.urls import reverse

from shops.models import Shop, ShopBuyEntry, ShopStock

pytestmark = pytest.mark.django_db

BASE = {
    "name": "Lantern",
    "description": "",
    "keeper_name": "",
    "keeper_description": "",
    "color": "parchment",
    "silhouette": "hooded_trader",
    "symbol": "",
    "sell_percent": "100",
    "buy_percent": "50",
}


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


def edit_url(club, shop):
    return reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})


def page(admin_client, club, shop):
    return admin_client.get(edit_url(club, shop)).content.decode()


@pytest.mark.story("U321")
@pytest.mark.parametrize("mode", ["everything", "whitelist", "stocked"])
def test_edit_saves_each_mode(admin_client, club, shop, mode):
    r = admin_client.post(edit_url(club, shop), {**BASE, "buy_mode": mode})
    assert r.status_code == 302
    shop.refresh_from_db()
    assert shop.buy_mode == mode


@pytest.mark.story("U321")
def test_post_without_mode_keeps_saved_mode(admin_client, club, shop):
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    assert admin_client.post(edit_url(club, shop), BASE).status_code == 302
    shop.refresh_from_db()
    assert shop.buy_mode == "whitelist"


@pytest.mark.story("U321")
def test_bad_mode_is_refused(admin_client, club, shop):
    r = admin_client.post(edit_url(club, shop), {**BASE, "buy_mode": "nonsense"})
    assert r.status_code == 200
    shop.refresh_from_db()
    assert shop.buy_mode == "everything"


@pytest.mark.story("U321")
def test_changing_mode_keeps_entries(admin_client, club, shop, torch):
    ShopBuyEntry.objects.create(shop=shop, item=torch, buy_percent=70)
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    admin_client.post(edit_url(club, shop), {**BASE, "buy_mode": "everything"})
    assert ShopBuyEntry.objects.filter(shop=shop, item=torch, buy_percent=70).exists()


@pytest.mark.story("U321")
def test_section_lists_entries_and_default(admin_client, club, shop, torch):
    ShopBuyEntry.objects.create(shop=shop, item=torch)
    html = page(admin_client, club, shop)
    assert "Buy list" in html
    assert "Torch" in html
    assert "Default" in html


@pytest.mark.story("U321")
@pytest.mark.parametrize("mode", ["everything", "stocked"])
def test_not_in_use_notice(admin_client, club, shop, mode):
    shop.buy_mode = mode
    shop.save()
    assert "does not use the buy list" in page(admin_client, club, shop)


@pytest.mark.story("U321")
def test_whitelist_notices(admin_client, club, shop, torch):
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    html = page(admin_client, club, shop)
    assert "does not use the buy list" not in html
    assert "buys nothing" in html
    ShopBuyEntry.objects.create(shop=shop, item=torch)
    assert "buys nothing" not in page(admin_client, club, shop)


@pytest.mark.story("U321")
def test_stock_buy_price_follows_buy_rules(admin_client, club, shop, torch):
    ShopStock.objects.create(shop=shop, item=torch, quantity=None)
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    assert "Won't buy" in page(admin_client, club, shop)
    ShopBuyEntry.objects.create(shop=shop, item=torch, buy_percent=100)
    assert "Won&#x27;t buy" not in page(admin_client, club, shop)
    assert "Won't buy" not in page(admin_client, club, shop)
