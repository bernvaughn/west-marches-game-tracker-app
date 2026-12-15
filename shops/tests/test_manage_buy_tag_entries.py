import pytest
from django.urls import reverse

from items.models import ItemTag
from shops.models import Shop, ShopBuyTagEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U319")]


def u(name, club, *ids):
    keys = {"manage_edit": ["shop_id"], "buy_tag_entry_add": ["shop_id"],
            "buy_tag_entry_remove": ["shop_id", "entry_id"]}[name]  # fmt: skip
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


@pytest.fixture
def gem(club):
    return ItemTag.objects.create(club=club, name="Gem")


@pytest.mark.parametrize("pct, expected", [("80", 80), ("", None)])
def test_add_and_remove(admin_client, club, shop, gem, pct, expected):
    url = u("buy_tag_entry_add", club, shop.pk)
    assert admin_client.get(url).status_code == 200
    r = admin_client.post(url, {"tag": gem.pk, "buy_percent": pct})
    assert r.status_code == 302
    entry = ShopBuyTagEntry.objects.get(shop=shop, tag=gem)
    assert entry.buy_percent == expected
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert u("buy_tag_entry_remove", club, shop.pk, entry.pk) in html
    r = admin_client.post(u("buy_tag_entry_remove", club, shop.pk, entry.pk))
    assert r.status_code == 302
    assert not ShopBuyTagEntry.objects.exists()


def test_blank_percent_shows_default_and_note(admin_client, club, shop, gem):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert "Default on a tag" in html
    assert "Gem" in html


def test_duplicate_refused(admin_client, club, shop, gem):
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    r = admin_client.post(u("buy_tag_entry_add", club, shop.pk), {"tag": gem.pk})
    assert r.status_code == 200
    assert "This tag is already on the buy list." in r.content.decode()
    assert ShopBuyTagEntry.objects.count() == 1


def test_retired_and_other_club_refused(admin_client, club, other_club, shop, gem):
    foreign = ItemTag.objects.create(club=other_club, name="Foreign")
    gem.retired = True
    gem.save()
    for tag in (foreign, gem):
        r = admin_client.post(u("buy_tag_entry_add", club, shop.pk), {"tag": tag.pk})
        assert r.status_code == 200
    assert not ShopBuyTagEntry.objects.exists()


def test_retired_entry_shown_and_removable(admin_client, club, shop, gem):
    entry = ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    gem.retired = True
    gem.save()
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert "Retired" in html
    admin_client.post(u("buy_tag_entry_remove", club, shop.pk, entry.pk))
    assert not ShopBuyTagEntry.objects.exists()


def test_remove_get_not_allowed(admin_client, club, shop, gem):
    entry = ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    assert admin_client.get(u("buy_tag_entry_remove", club, shop.pk, entry.pk)).status_code == 405


def test_entry_of_another_shop_404(admin_client, club, shop, gem):
    other = Shop.objects.create(club=club, name="Other shop")
    entry = ShopBuyTagEntry.objects.create(shop=other, tag=gem)
    assert admin_client.post(u("buy_tag_entry_remove", club, shop.pk, entry.pk)).status_code == 404


def test_non_admin_refused(login, player, club, shop, gem):
    client = login(player)
    r = client.post(u("buy_tag_entry_add", club, shop.pk), {"tag": gem.pk})
    assert r.status_code in (302, 403, 404)
    assert not ShopBuyTagEntry.objects.exists()


def test_whitelist_with_only_tag_entry_not_empty(admin_client, club, shop, gem):
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    ShopBuyTagEntry.objects.create(shop=shop, tag=gem)
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert "buys nothing" not in html
