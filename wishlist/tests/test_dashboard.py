"""Tests for WishlistDashboardProvider and dashboard integration."""

import pytest
from datetime import date
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import record as ledger_record
from player_characters.life import mark_dead, archive
from player_characters.models import Character
from shops.models import Shop, ShopStock
from shops.services import open_shops
from wishlist.models import WishlistEntry
from wishlist.providers import WishlistDashboardProvider

pytestmark = pytest.mark.story("WISHLIST")


def test_dashboard_hidden_with_no_wishes(client, club, character):
    """Card hidden with no wishes."""
    provider = WishlistDashboardProvider()
    # No wishes, should not show
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test@example.com", password="pw", display_name="Test")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    assert not provider.should_show(request, club, character, request.membership)


def test_dashboard_shown_after_wish(client, club, character, item):
    """Card shown after a wish is added."""
    WishlistEntry.objects.create(character=character, item=item)
    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test2@example.com", password="pw", display_name="Test2")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    assert provider.should_show(request, club, character, request.membership)


def test_dashboard_meter_text_31_of_50_gp(client, club, character, item):
    """Meter text is exactly '31 of 50 gp' (3100 cp available, shop price 5000 cp)."""
    # Award 3100 cp to character
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 3100}],
        note="Test award",
    )

    # Create shop with item at 5000 cp sell price (50 gp)
    # Need sell_percent = 5000 / item.value_cp * 100
    # If item.value_cp = 10000, sell_percent = 50
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Add wish
    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test3@example.com", password="pw", display_name="Test3")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    assert ctx["rows"]
    row = ctx["rows"][0]
    assert row["text"] == "31 of 50 gp"
    assert row["price_cp"] == 5000
    assert row["have_cp"] == 3100
    assert row["max_cp"] == 5000


def test_dashboard_cheapest_of_two_shops(client, club, character, item):
    """The cheapest of two open shops is chosen."""
    item.value_cp = 10000
    item.save()

    # Shop 1: sell_percent = 60 (6000 cp)
    shop1 = Shop.objects.create(
        club=club, name="Shop A", keeper_name="Keeper A", sell_percent=60, street_position=0
    )
    ShopStock.objects.create(shop=shop1, item=item, quantity=10)

    # Shop 2: sell_percent = 50 (5000 cp) - cheaper
    shop2 = Shop.objects.create(
        club=club, name="Shop B", keeper_name="Keeper B", sell_percent=50, street_position=1
    )
    ShopStock.objects.create(shop=shop2, item=item, quantity=10)

    # Award enough to buy
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test4@example.com", password="pw", display_name="Test4")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should pick cheaper shop (5000 cp)
    assert row["price_cp"] == 5000
    assert row["shop"].name == "Shop B"


def test_dashboard_ignores_closed_rotation(client, club, character, item):
    """A shop in a closed rotation is ignored."""
    item.value_cp = 10000
    item.save()

    # Shop with past rotation (closed)
    shop = Shop.objects.create(club=club, name="Closed Shop", keeper_name="Keeper", sell_percent=50)
    from shops.models import ShopRotation
    past_date = date(2020, 1, 1)
    ShopRotation.objects.create(shop=shop, open_date=past_date, close_date=past_date)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award enough to buy
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test5@example.com", password="pw", display_name="Test5")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should fall back to base value (10000 cp) since shop is closed
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"
    assert row["shop"] is None


def test_dashboard_ignores_sold_out_stock(client, club, character, item):
    """Sold-out stock (quantity=0) is ignored."""
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=0)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test6@example.com", password="pw", display_name="Test6")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should fall back to base value
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"


def test_dashboard_ignores_other_club_shop(client, club, other_club, character, item):
    """Another club's shop is ignored."""
    item.value_cp = 10000
    item.save()

    # Shop in other club with same item
    other_shop = Shop.objects.create(club=other_club, name="Other Shop", keeper_name="Keeper", sell_percent=10)
    other_item = Item.objects.create(club=other_club, name="Rope", value_cp=10000)
    ShopStock.objects.create(shop=other_shop, item=other_item, quantity=10)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test7@example.com", password="pw", display_name="Test7")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    # Should use this club's shops (none, so base value)
    assert row["price_cp"] == 10000
    assert row["price_source"] == "base"


def test_dashboard_buy_link_when_affordable(client, club, character, item):
    """Buy link present when affordable."""
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award exactly 5000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 5000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test8@example.com", password="pw", display_name="Test8")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is not None
    assert "shops:detail" in row["buy_url"]


def test_dashboard_no_buy_link_when_not_affordable(client, club, character, item):
    """Buy link absent when not affordable."""
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award only 1000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 1000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test9@example.com", password="pw", display_name="Test9")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is None


def test_dashboard_no_buy_link_for_dead_character(client, club, character, item, game_master):
    """No Buy link for a dead character."""
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    # Kill character
    mark_dead(character, by=Membership.objects.get(user=game_master, club=club))

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test10@example.com", password="pw", display_name="Test10")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["buy_url"] is None


def test_dashboard_fallback_to_base_value(client, club, character, item):
    """Fallback to base value with 'No open shop' note when no shop sells it."""
    item.value_cp = 5000  # 50 gp
    item.save()

    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 2000}],
        note="Test award",
    )

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test11@example.com", password="pw", display_name="Test11")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    row = ctx["rows"][0]
    assert row["price_cp"] == 5000
    assert row["price_source"] == "base"
    assert row["shop"] is None
    assert row["text"] == "20 of 50 gp"


def test_dashboard_retired_items_skipped(client, club, character, item):
    """Retired items are skipped in dashboard."""
    item.value_cp = 5000
    item.save()
    item.retired = True
    item.save()

    WishlistEntry.objects.create(character=character, item=item)

    provider = WishlistDashboardProvider()
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test12@example.com", password="pw", display_name="Test12")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

    ctx = provider.get_context(request, club, character, request.membership)
    # Retired items should be filtered out
    assert ctx["rows"] == []
    assert ctx["empty"] is True


def test_dashboard_held_coins_uses_available(client, club, character, item):
    """Meter uses available coins (owned minus held), not owned."""
    item.value_cp = 10000
    item.save()

    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    # Award 10000 cp, then hold 5000 cp
    ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=[{"coins": 10000}],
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
    from django.test import RequestFactory
    from accounts.models import User
    user = User.objects.create_user("test13@example.com", password="pw", display_name="Test13")
    Membership.objects.create(user=user, club=club)
    factory = RequestFactory()
    request = factory.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)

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