import pytest
from django.urls import reverse

from items.models import Item
from shops.models import Shop, ShopBuyEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U321")]


def u(name, club, *ids):
    keys = {"manage_edit": ["shop_id"], "buy_entry_add": ["shop_id"],
            "buy_entry_edit": ["shop_id", "entry_id"],
            "buy_entry_remove": ["shop_id", "entry_id"]}[name]  # fmt: skip
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


@pytest.mark.parametrize("pct, expected", [("70", 70), ("", None)])
def test_add_edit_remove(admin_client, club, shop, torch, pct, expected):
    r = admin_client.post(u("buy_entry_add", club, shop.pk), {"item": torch.pk, "buy_percent": pct})
    assert r.status_code == 302
    entry = ShopBuyEntry.objects.get(shop=shop, item=torch)
    assert entry.buy_percent == expected
    url = u("buy_entry_edit", club, shop.pk, entry.pk)
    assert admin_client.get(url).status_code == 200
    assert admin_client.post(url, {"buy_percent": "55"}).status_code == 302
    entry.refresh_from_db()
    assert entry.buy_percent == 55
    r = admin_client.post(u("buy_entry_remove", club, shop.pk, entry.pk))
    assert r.status_code == 302
    assert not ShopBuyEntry.objects.filter(pk=entry.pk).exists()


def test_duplicate_refused(admin_client, club, shop, torch):
    ShopBuyEntry.objects.create(shop=shop, item=torch)
    r = admin_client.post(u("buy_entry_add", club, shop.pk), {"item": torch.pk})
    assert r.status_code == 200
    assert "This item is already on the buy list." in r.content.decode()
    assert ShopBuyEntry.objects.filter(shop=shop).count() == 1


def test_other_club_and_retired_refused(admin_client, club, other_club, shop, torch):
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=10)
    torch.retired = True
    torch.save()
    for item in (foreign, torch):
        r = admin_client.post(u("buy_entry_add", club, shop.pk), {"item": item.pk})
        assert r.status_code == 200
    assert not ShopBuyEntry.objects.exists()


def test_retired_entry_stays_and_can_be_removed(admin_client, club, shop, torch):
    entry = ShopBuyEntry.objects.create(shop=shop, item=torch)
    torch.retired = True
    torch.save()
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert u("buy_entry_edit", club, shop.pk, entry.pk) in html
    assert u("buy_entry_remove", club, shop.pk, entry.pk) in html
    assert admin_client.get(u("buy_entry_edit", club, shop.pk, entry.pk)).status_code == 200
    admin_client.post(u("buy_entry_remove", club, shop.pk, entry.pk))
    assert not ShopBuyEntry.objects.exists()


def test_remove_get_not_allowed(admin_client, club, shop, torch):
    entry = ShopBuyEntry.objects.create(shop=shop, item=torch)
    assert admin_client.get(u("buy_entry_remove", club, shop.pk, entry.pk)).status_code == 405
    assert ShopBuyEntry.objects.filter(pk=entry.pk).exists()


def test_non_admin_refused(login, player, club, shop, torch):
    client = login(player)
    r = client.post(u("buy_entry_add", club, shop.pk), {"item": torch.pk})
    assert r.status_code in (302, 403, 404)
    assert not ShopBuyEntry.objects.exists()


def test_entry_of_another_shop_404(admin_client, club, shop, torch):
    other = Shop.objects.create(club=club, name="Other shop")
    entry = ShopBuyEntry.objects.create(shop=other, item=torch)
    assert admin_client.get(u("buy_entry_edit", club, shop.pk, entry.pk)).status_code == 404
    assert admin_client.post(u("buy_entry_remove", club, shop.pk, entry.pk)).status_code == 404


def test_shop_form_shows_controls(admin_client, club, shop, torch):
    entry = ShopBuyEntry.objects.create(shop=shop, item=torch)
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert u("buy_entry_add", club, shop.pk) in html
    assert u("buy_entry_edit", club, shop.pk, entry.pk) in html
    assert u("buy_entry_remove", club, shop.pk, entry.pk) in html
