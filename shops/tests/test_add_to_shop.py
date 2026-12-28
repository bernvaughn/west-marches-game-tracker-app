import pytest
from django.urls import reverse

from items.models import Item
from shops.models import Shop, ShopStock

pytestmark = pytest.mark.story("STORY_ID")


def _pick(club, item):
    return f"{reverse('shops:stock_add_pick', args=[club.slug])}?item={item.pk}"


def _detail(club, item):
    return reverse("items:detail", args=[club.slug, item.pk])


def _add_url(club, shop, item):
    return f"{reverse('shops:stock_add', args=[club.slug, shop.pk])}?item={item.pk}"


def _second_shop(club):
    return Shop.objects.create(club=club, name="Anvil", sell_percent=100, buy_percent=50)


def test_one_shop_redirects_to_filled_add_page(club, club_admin, shop, item, login):
    client = login(club_admin)
    r = client.get(_pick(club, item))
    assert r.status_code == 302 and r["Location"] == _add_url(club, shop, item)
    page = client.get(r["Location"]).content.decode()
    assert f'data-item-pk="{item.pk}"' in page


def test_several_shops_list_each_shop(club, club_admin, shop, item, login):
    other = _second_shop(club)
    r = login(club_admin).get(_pick(club, item))
    assert r.status_code == 200
    html = r.content.decode()
    assert _add_url(club, shop, item) in html and _add_url(club, other, item) in html


def test_no_shop_shows_new_shop(club, club_admin, item, login):
    client = login(club_admin)
    create = reverse("shops:manage_create", args=[club.slug])
    html = client.get(_detail(club, item)).content.decode()
    assert "New shop" in html and create in html
    assert client.get(_pick(club, item))["Location"] == create


def test_item_page_button_links_to_picker(club, club_admin, shop, item, login):
    html = login(club_admin).get(_detail(club, item)).content.decode()
    assert "Add to a shop" in html and _pick(club, item).replace("&", "&amp;") in html


def test_stocked_item_skips_that_shop_and_is_listed(club, club_admin, shop, item, login):
    other = _second_shop(club)
    ShopStock.objects.create(shop=shop, item=item, quantity=1)
    client = login(club_admin)
    assert client.get(_pick(club, item))["Location"] == _add_url(club, other, item)
    html = client.get(_detail(club, item)).content.decode()
    assert "Sold in" in html
    assert reverse("shops:manage_edit", args=[club.slug, shop.pk]) in html


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_no_right_no_button(request, club, shop, item, login, who):
    client = login(request.getfixturevalue(who))
    html = client.get(_detail(club, item)).content.decode()
    assert "Add to a shop" not in html and "Sold in" not in html
    assert client.get(_pick(club, item)).status_code == 403


def test_saved_message_has_link(club, club_admin, shop, login):
    client = login(club_admin)
    r = client.post(reverse("items:create", args=[club.slug]), {"name": "Lamp"}, follow=True)
    lamp = Item.objects.get(name="Lamp")
    text = r.content.decode()
    assert "Saved Lamp." in text and _pick(club, lamp).replace("&", "&amp;") in text


def test_retired_item(club, club_admin, shop, item, login):
    item.retired = True
    item.save()
    client = login(club_admin)
    assert "Add to a shop" not in client.get(_detail(club, item)).content.decode()
    assert client.get(_pick(club, item)).status_code == 404
