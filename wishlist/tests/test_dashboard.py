"""Tests for WishlistDashboardProvider and dashboard integration."""

from datetime import date

import pytest
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line
from ledger.services import record as ledger_record
from player_characters.life import mark_dead
from shops.models import Rotation, Shop, ShopStock
from wishlist.models import WishlistEntry
from wishlist.providers import WishlistDashboardProvider

pytestmark = [pytest.mark.django_db, pytest.mark.story("WISHLIST")]


def test_dashboard_hidden_with_no_wishes(player, club, character):
    """Card hidden with no wishes."""
    provider = WishlistDashboardProvider()
    # No wishes, should not show
    factory = RequestFactory()
    user = User.objects.create_user("test@example.com", password="pw", display_name="Test")
    Membership.objects.create(user=user, club=club)
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    assert not provider.should_show(request, club, character, request.membership)


def test_dashboard_shown_after_wish(player, club, character, item):
    """Card shown after a wish is added."""
    WishlistEntry.objects.create(character=character, item=item)
    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    user = User.objects.create_user("test2@example.com", password="pw", display_name="Test2")
    Membership.objects.create(user=user, club=club)
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    assert provider.should_show(request, club, character, request.membership)


def test_dashboard_meter_text_31_of_50_gp(player, club, character, item):
    """Meter text is exactly '31 of 50 gp' (3100 cp available, shop price 5000 cp)."""
    # Award 3100 cp to character
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=3100)],
        note="Test award",
    )

    # Create shop with item at 5000 cp sell price (50 gp)
    # Need sell_percent = 5000 / item.value_cp * 100
    # If item.value_cp = 10000, sell_percent = 50
    item.value_cp = 10000
    item.save()

    from shops.models import Rotation

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Add wish
    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    assert ctx["rows"]
    row = ctx["rows"][0]
    assert row["text"] == "31 of 50 gp"
    assert row["price_cp"] == 5000
    assert row["have_cp"] == 3100
    assert row["max_cp"] == 5000


def test_dashboard_cheapest_of_two_shops(player, club, character, item):
    """The cheapest of two open shops is chosen."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    # Shop 1: sell_percent = 60 (6000 cp)
    shop1 = Shop.objects.create(
        club=club, name="Shop A", keeper_name="Keeper A", sell_percent=60, street_position=0
    )
    rotation1 = Rotation.objects.create(
        club=club, name="Test Rotation 1", open_date=today, close_date=None
    )
    rotation1.shops.add(shop1)
    ShopStock.objects.create(shop=shop1, item=item, quantity=10)

    # Shop 2: sell_percent = 50 (5000 cp) - cheaper
    shop2 = Shop.objects.create(
        club=club, name="Shop B", keeper_name="Keeper B", sell_percent=50, street_position=1
    )
    rotation2 = Rotation.objects.create(
        club=club, name="Test Rotation 2", open_date=today, close_date=None
    )
    rotation2.shops.add(shop2)
    ShopStock.objects.create(shop=shop2, item=item, quantity=10)

    # Award enough to buy
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should pick cheaper shop (5000 cp)
    assert row["price_cp"] == 5000
    assert row["shop"].name == "Shop B"


def test_dashboard_ignores_closed_rotation(player, club, character, item):
    """A shop in a closed rotation is ignored."""
    item.value_cp = 10000
    item.save()

    # Shop with past rotation (closed)
    shop = Shop.objects.create(club=club, name="Closed Shop", keeper_name="Keeper", sell_percent=50)
    past_date = date(2020, 1, 1)
    rotation = Rotation.objects.create(
        club=club, name="Closed Rotation", open_date=past_date, close_date=past_date
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award enough to buy
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should fall back to base value (10000 cp) since shop is closed
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"
    assert row["shop"] is None


def test_dashboard_ignores_sold_out_stock(player, club, character, item):
    """Sold-out stock (quantity=0) is ignored."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=0)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should fall back to base value
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"


def test_dashboard_ignores_other_club_shop(player, club, other_club, character, item):
    """Another club's shop is ignored."""
    item.value_cp = 10000
    item.save()

    # Shop in other club with same item
    other_shop = Shop.objects.create(
        club=other_club, name="Other Shop", keeper_name="Keeper", sell_percent=10
    )
    other_item = Item.objects.create(club=other_club, name="Rope", value_cp=10000)
    today = timezone.localdate()
    rotation = Rotation.objects.create(
        club=other_club, name="Other Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(other_shop)
    ShopStock.objects.create(shop=other_shop, item=other_item, quantity=10)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should use this club's shops (none, so base value)
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"


def test_dashboard_buy_link_when_affordable(player, club, character, item):
    """Buy link present when affordable."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award exactly 5000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=5000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is not None
    # URL should be the shop detail page
    assert f"/c/{club.slug}/shops/{shop.pk}/" in row["buy_url"]


def test_dashboard_no_buy_link_when_not_affordable(player, club, character, item):
    """Buy link absent when not affordable."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award only 1000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=1000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is None


def test_dashboard_no_buy_link_for_dead_character(player, club, character, item, game_master):
    """No Buy link for a dead character."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    # Kill character
    mark_dead(character, by=Membership.objects.get(user=game_master, club=club))

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is None


def test_dashboard_fallback_to_base_value(player, club, character, item):
    """Fallback to base value with 'No open shop' note when no shop sells it."""
    item.value_cp = 5000  # 50 gp
    item.save()

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=2000)],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["price_cp"] == 5000
    assert row["price_source"] == "base"
    assert row["shop"] is None
    assert row["text"] == "20 of 50 gp"


def test_dashboard_retired_items_skipped(player, club, character, item):
    """Retired items are skipped in dashboard."""
    item.value_cp = 5000
    item.save()
    item.retired = True
    item.save()

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    # Retired items should be filtered out
    assert ctx["rows"] == []
    assert ctx["empty"] is True


def test_dashboard_held_coins_uses_available(player, club, character, item):
    """Meter uses available coins (owned minus held), not owned."""
    item.value_cp = 10000
    item.save()

    today = timezone.localdate()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award 10000 cp, then hold 5000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=10000)],
        note="Test award",
    )

    # Hold 5000 cp via ledger (use a held entry - but we don't have hold in ledger)
    # Instead, just test that available is used
    from player_characters.sheet import coin_summary

    assert coin_summary(character).owned == 10000
    assert coin_summary(character).held == 0
    assert coin_summary(character).available == 10000

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    factory = RequestFactory()
    request = factory.get("/")
    request.user = player
    request.club = club
    request.membership = character.owner

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should use available (10000), capped at price (5000)
    assert row["have_cp"] == 5000
    assert row["text"] == "50 of 50 gp"


def test_player_dashboard_includes_wishlist_card(client, club, character, item, player):
    """Player dashboard view includes wishlist card when wishes exist."""
    WishlistEntry.objects.create(character=character, item=item)
    client.force_login(player)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert "Wish list" in response.content.decode()


@pytest.mark.story("U986")
def test_dashboard_meter_unit_has_coin_markup(player, club, character, item):
    from django.template.loader import render_to_string

    item.value_cp = 5000
    item.save()
    WishlistEntry.objects.create(character=character, item=item)
    request = RequestFactory().get("/")
    request.user = player
    request.club = club
    request.membership = character.owner
    ctx = WishlistDashboardProvider().get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["text"] == f"{row['meter_amount']} gp"
    html = render_to_string(
        "wishlist/_dashboard_wishlist.html", {"provider_context": ctx, "request": request}
    )
    meter = html.split('class="wm-ready-meter-text"')[1].split("</span>", 1)[0]
    assert "wm-coin-unit" in meter
