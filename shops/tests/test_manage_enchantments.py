import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_item_tag
from ledger.tests.helpers import coin_plain
from shops.models import Shop, ShopEnchantment

pytestmark = pytest.mark.django_db


def u(name, club, *ids):
    keys = {"manage_edit": ["shop_id"], "enchantment_line_add": ["shop_id"],
            "enchantment_line_edit": ["shop_id", "line_id"],
            "enchantment_line_remove": ["shop_id", "line_id"]}[name]  # fmt: skip
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


@pytest.mark.story("U218")
def test_add_edit_remove_line(admin_client, club, shop, plus_one):
    r = admin_client.post(
        u("enchantment_line_add", club, shop.pk),
        {"enchantment": plus_one.pk, "quantity": "3", "sell_percent": "150", "buy_percent": "80"},
    )
    assert r.status_code == 302
    line = ShopEnchantment.objects.get(shop=shop)
    assert (line.quantity, line.sell_percent, line.buy_percent) == (3, 150, 80)
    url = u("enchantment_line_edit", club, shop.pk, line.pk)
    assert admin_client.get(url).status_code == 200
    r = admin_client.post(url, {"quantity": "", "sell_percent": "", "buy_percent": "60"})
    assert r.status_code == 302
    line.refresh_from_db()
    assert (line.quantity, line.sell_percent, line.buy_percent) == (None, None, 60)
    r = admin_client.post(u("enchantment_line_remove", club, shop.pk, line.pk))
    assert r.status_code == 302
    assert not ShopEnchantment.objects.filter(pk=line.pk).exists()


@pytest.mark.story("U219")
def test_shop_form_shows_prices(admin_client, club, shop, enchantment_line):
    enchantment_line.quantity = None
    enchantment_line.save()
    html = coin_plain(admin_client.get(u("manage_edit", club, shop.pk)).content.decode())
    assert "Enchantments" in html
    assert "{base} +1 (Uncommon)" in html
    assert "Unlimited" in html
    assert "default" in html
    assert "10 gp" in html
    assert "5 gp" in html


@pytest.mark.story("U219")
def test_overrides_and_empty_state(admin_client, club, shop, plus_one):
    html = coin_plain(admin_client.get(u("manage_edit", club, shop.pk)).content.decode())
    assert "No enchantment lines." in html
    ShopEnchantment.objects.create(
        shop=shop, enchantment=plus_one, sell_percent=150, buy_percent=80
    )
    html = coin_plain(admin_client.get(u("manage_edit", club, shop.pk)).content.decode())
    assert "15 gp" in html
    assert "8 gp" in html


@pytest.mark.story("U218")
def test_retired_badge_and_not_offered(admin_client, club, shop, plus_one):
    retired = make_enchantment(club, name_pattern="{base} of Old", flat_cp=100, retired=True)
    ShopEnchantment.objects.create(shop=shop, enchantment=retired)
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert "Retired" in html
    r = admin_client.get(u("enchantment_line_add", club, shop.pk))
    choices = list(r.context["form"].fields["enchantment"].queryset)
    assert choices == [plus_one]


@pytest.mark.story("U218")
def test_duplicate_line_refused(admin_client, club, shop, enchantment_line, plus_one):
    r = admin_client.post(u("enchantment_line_add", club, shop.pk), {"enchantment": plus_one.pk})
    assert r.status_code == 200
    assert "This shop already has a line for this enchantment." in r.content.decode()
    assert ShopEnchantment.objects.filter(shop=shop).count() == 1


@pytest.mark.story("U218")
def test_scoping(admin_client, club, shop, other_club, other_shop, plus_one):
    foreign = make_enchantment(other_club, name_pattern="{base} +9", flat_cp=1)
    r = admin_client.post(u("enchantment_line_add", club, shop.pk), {"enchantment": foreign.pk})
    assert r.status_code == 200
    assert not ShopEnchantment.objects.exists()
    assert admin_client.get(u("enchantment_line_add", club, other_shop.pk)).status_code == 404
    theirs = ShopEnchantment.objects.create(shop=other_shop, enchantment=foreign)
    assert (
        admin_client.get(u("enchantment_line_edit", club, other_shop.pk, theirs.pk)).status_code
        == 404
    )
    other = Shop.objects.create(club=club, name="B", sell_percent=100, buy_percent=50)
    mine = ShopEnchantment.objects.create(shop=other, enchantment=plus_one)
    assert admin_client.get(u("enchantment_line_edit", club, shop.pk, mine.pk)).status_code == 404
    assert (
        admin_client.post(u("enchantment_line_remove", club, shop.pk, mine.pk)).status_code == 404
    )
    assert ShopEnchantment.objects.filter(pk=mine.pk).exists()


@pytest.mark.story("U218")
def test_non_admins_refused(club, shop, enchantment_line, player, game_master, login):
    for user in (player, game_master):
        c = login(user)
        assert c.get(u("enchantment_line_add", club, shop.pk)).status_code == 403
        assert (
            c.get(u("enchantment_line_edit", club, shop.pk, enchantment_line.pk)).status_code == 403
        )
        assert (
            c.post(u("enchantment_line_remove", club, shop.pk, enchantment_line.pk)).status_code
            == 403
        )
    assert ShopEnchantment.objects.filter(pk=enchantment_line.pk).exists()


@pytest.mark.story("U219")
def test_stacked_only_shows_per_unit(admin_client, club, shop):
    tag = make_item_tag(club, name="Ammunition")
    arrows = Item.objects.create(
        club=club, name="Arrows", value_cp=10, is_stacked=True, unit_name="arrow"
    )
    arrows.tags.add(tag)
    fire = make_enchantment(club, name_pattern="{base} of Fire", flat_cp=100, require_all=[tag])
    ShopEnchantment.objects.create(shop=shop, enchantment=fire)
    html = admin_client.get(u("manage_edit", club, shop.pk)).content.decode()
    assert "per unit" in html


@pytest.mark.story("U218")
def test_admin_inline_renders(login, site_admin, shop, enchantment_line):
    r = login(site_admin).get(reverse("admin:shops_shop_change", args=[shop.pk]))
    assert r.status_code == 200
    assert "enchantment_lines" in r.content.decode() or "shopenchantment" in r.content.decode()
