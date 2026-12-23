"""Shop page: the Enchanting section, enchanters and the sold-out banner (U218-U220)."""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from items.tests.factories import ItemTagFactory, make_enchantment
from ledger.tests.helpers import coin_plain
from shops.enchant_lines import enchant_price
from shops.models import ShopEnchantment

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


def _select(client, character):
    client.post(
        reverse("characters:select", args=[character.club.slug]), {"character": character.pk}
    )


def _detail(c, club, shop):
    return c.get(url("detail", club, shop.id)).content.decode()


@pytest.mark.story("U218")
def test_live_line_shows_in_section(login, player, club, shop, always_open, enchantment_line):
    body = coin_plain(_detail(login(player), club, shop))
    assert "Enchanting" in body
    assert "Item +1" in body
    assert "Any non-magic item" in body
    assert "10 gp" in body or str(enchant_price(enchantment_line)) in body
    assert url("enchant", club, shop.id, enchantment_line.id) in body
    assert 'hx-trigger="shopStockChanged from:body"' in body
    assert url("enchanting_fragment", club, shop.id) in body


@pytest.mark.story("U219")
def test_sell_percent_override_rounds_up(
    login, player, club, shop, always_open, plus_one, enchantment_line
):
    plus_one.flat_cp = 333
    plus_one.save()
    enchantment_line.sell_percent = 150
    enchantment_line.save()
    assert enchant_price(enchantment_line) == 500
    body = coin_plain(login(player).get(url("enchanting_fragment", club, shop.id)).content.decode())
    assert "5 gp" in body


@pytest.mark.story("U218")
def test_retired_line_hidden(login, player, club, shop, always_open, plus_one, enchantment_line):
    plus_one.retired = True
    plus_one.save()
    body = _detail(login(player), club, shop)
    assert "shop-enchanting" not in body
    assert "Item +1" not in body


@pytest.mark.story("U220")
def test_enchanter_without_stock(login, player, club, shop, always_open, enchantment_line):
    c = login(player)
    body = _detail(c, club, shop)
    assert "Enchanting" in body
    assert "Nothing in stock right now." not in body
    frag = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Nothing in stock right now." not in frag
    street = c.get(url("index", club)).content.decode()
    assert shop.name in street


@pytest.mark.story("U220")
def test_no_stock_no_lines_keeps_empty_message(login, player, club, shop, always_open):
    assert "Nothing in stock right now." in _detail(login(player), club, shop)


@pytest.mark.story("U218")
def test_sold_out_line_has_badge_no_button(
    login, player, club, shop, always_open, enchantment_line
):
    enchantment_line.quantity = 0
    enchantment_line.save()
    body = _detail(login(player), club, shop)
    assert "Sold out" in body
    assert url("enchant", club, shop.id, enchantment_line.id) not in body


@pytest.mark.story("U218")
def test_dead_character_sees_reason(club, shop, always_open, enchantment_line, character, player):
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    c = Client()
    c.force_login(player)
    _select(c, character)
    body = c.get(url("enchanting_fragment", club, shop.id)).content.decode()
    assert "died on" in body
    assert url("enchant", club, shop.id, enchantment_line.id) not in body


@pytest.mark.story("U218")
def test_locked_character_sees_claim_link(
    club, shop, always_open, enchantment_line, locked_character, player
):
    c = Client()
    c.force_login(player)
    _select(c, locked_character)
    body = c.get(url("enchanting_fragment", club, shop.id)).content.decode()
    assert "Claim your starting items" in body
    assert url("enchant", club, shop.id, enchantment_line.id) not in body


@pytest.mark.story("U220")
def test_banner_counts_items_and_lines(
    login, player, club, shop, always_open, stock, enchantment_line
):
    c = login(player)
    stock.quantity = 0
    stock.save()
    assert "Everything here has been sold." not in _detail(c, club, shop)
    enchantment_line.quantity = 0
    enchantment_line.save()
    assert "Everything here has been sold." in _detail(c, club, shop)
    enchantment_line.quantity = None
    enchantment_line.save()
    assert "Everything here has been sold." not in _detail(c, club, shop)
    enchantment_line.quantity = 0
    enchantment_line.save()
    assert (
        "Everything here has been sold."
        in c.get(url("stock_fragment", club, shop.id)).content.decode()
    )


@pytest.mark.story("U220")
def test_enchanter_all_sold_out_banner(login, player, club, shop, always_open, enchantment_line):
    enchantment_line.quantity = 0
    enchantment_line.save()
    assert "Everything here has been sold." in _detail(login(player), club, shop)


@pytest.mark.story("U218")
def test_ammunition_only_shows_per_unit(login, player, club, shop, always_open):
    from items.models import Item

    ammo = ItemTagFactory.create(club, "ammunition")
    arrow = Item.objects.create(
        club=club, name="Arrow", value_cp=1, is_stacked=True, unit_name="arrow"
    )
    arrow.tags.add(ammo)
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=100, require_any=[ammo])
    ShopEnchantment.objects.create(shop=shop, enchantment=enchantment, quantity=3)
    body = _detail(login(player), club, shop)
    assert "per unit" in body
    assert "Any of: ammunition" in body


@pytest.mark.story("U218")
def test_other_club_shop_is_404(login, player, other_shop):
    c = login(player)
    # the other club is not the player's club: the club slug does not match
    resp = c.get(reverse("shops:enchanting_fragment", args=[other_shop.club.slug, other_shop.id]))
    assert resp.status_code in (403, 404)
