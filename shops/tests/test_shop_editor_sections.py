import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.tests.factories import make_item_tag
from shops.models import Shop
from shops.tests.test_manage import shop_data

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1767")]


def test_shop_sections(club, club_admin, login):
    client = login(club_admin)
    create = reverse("shops:manage_create", args=[club.slug])
    page = BeautifulSoup(client.get(create).content, "html.parser")
    folds = page.select("[data-wm-phone-fold-group]")
    assert [fold["id"] for fold in folds] == ["shop-details", "shop-look"]
    assert folds[0].select_one("[name=name]")
    assert folds[1].select_one("[name=color]")
    response = client.post(create, shop_data())
    shop = Shop.objects.get(club=club, name="Lantern")
    edit = reverse("shops:manage_edit", args=[club.slug, shop.pk])
    assert response.url == edit + "#stock"
    assert client.get(edit).content.count(b'data-wm-phone-fold-group="shop-editor"') == 6
    for section, anchor in [
        ("look", "shop-look"),
        ("details", "shop-details"),
        ("", "shop-details"),
    ]:
        response = client.post(edit, shop_data(section=section))
        assert response.url == edit + "#" + anchor


def test_line_saves_return_to_the_section(club, club_admin, login, shop, torch, plus_one):
    client = login(club_admin)
    edit = reverse("shops:manage_edit", args=[club.slug, shop.pk])

    def save(view, section, data=None, pk=None):
        args = [club.slug, shop.pk]
        if pk:
            args.append(pk)
        response = client.post(reverse("shops:" + view, args=args), data)
        assert response.status_code == 302
        assert response.url == edit + "#" + section

    save("stock_add", "stock", {"item": torch.pk, "quantity": "5"})
    stock = shop.stock.get()
    save("stock_edit", "stock", {"quantity": "2"}, stock.pk)
    save("stock_remove", "stock", pk=stock.pk)
    save("buy_entry_add", "buy-list", {"item": torch.pk})
    entry = shop.buy_entries.get()
    save("buy_entry_edit", "buy-list", {"buy_percent": "55"}, entry.pk)
    save("buy_entry_remove", "buy-list", pk=entry.pk)
    save("buy_tag_entry_add", "buy-list", {"tag": make_item_tag(club).pk})
    save("buy_tag_entry_remove", "buy-list", pk=shop.buy_tag_entries.get().pk)
    save("enchantment_line_add", "enchantments", {"enchantment": plus_one.pk})
    line = shop.enchantment_lines.get()
    save("enchantment_line_edit", "enchantments", {"quantity": "3"}, line.pk)
    save("enchantment_line_remove", "enchantments", pk=line.pk)
    save("shop_lines", "shopkeeper-lines", {"lines_first": "Hello"})
