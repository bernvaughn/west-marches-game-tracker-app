"""The dashboard runs each repeated lookup once, however many rows it covers (U984)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from goals.models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed
from goals.progress import goal_helpers, goal_needs, goal_needs_many
from items.models import Item
from map.models import HexMap, Location, Tile, TileVisit
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U984")]


def _count(client, club):
    url = reverse("accounts:player_dashboard", args=[club.slug])
    client.get(url)  # warm up
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx), response.content.decode()


def _goal(club, n):
    goal = ClubGoal.objects.create(club=club, name=f"Goal {n}", coins_needed=100, points_needed=5)
    item = Item.objects.create(club=club, name=f"Goal item {n}")
    GoalItemNeed.objects.create(goal=goal, item=item, quantity=2)
    return goal, item


def test_open_goals_cost_the_same_for_one_and_three(club, player, character, login):
    client = login(player)
    _goal(club, 1)
    one, _ = _count(client, club)
    _goal(club, 2)
    _goal(club, 3)
    three, _ = _count(client, club)
    assert three == one


def test_wishes_cost_the_same_for_one_and_three(club, player, character, login):
    client = login(player)
    items = [Item.objects.create(club=club, name=f"Wish {i}", value_cp=100) for i in range(3)]
    WishlistEntry.objects.create(character=character, item=items[0])
    one, html = _count(client, club)
    assert "Wish 0" in html
    for item in items[1:]:
        WishlistEntry.objects.create(character=character, item=item)
    three, html = _count(client, club)
    assert "Wish 2" in html
    assert three == one


def test_visited_maps_cost_the_same_for_one_and_two(club, player, character, login):
    client = login(player)

    def visit(name):
        hex_map = HexMap.objects.create(club=club, name=name)
        tile = Tile.objects.create(map=hex_map, q=1, r=1)
        Location.objects.create(tile=tile, name=f"Ruin of {name}")
        TileVisit.objects.create(map=hex_map, q=1, r=1, character=character)

    visit("Alpha")
    one, _ = _count(client, club)
    visit("Beta")
    two, _ = _count(client, club)
    assert two == one


def test_goal_needs_many_agrees_with_goal_needs(club, character):
    goals = []
    for n in (1, 2):
        goal, item = _goal(club, n)
        gift = GoalGift.objects.create(goal=goal, character=character, coins=30 * n, points=n)
        GoalGiftItem.objects.create(gift=gift, item=item, quantity=n)
        goals.append(goal)
    bare = ClubGoal.objects.create(club=club, name="Bare")
    goals.append(bare)
    many = goal_needs_many(goals)
    assert set(many) == {g.pk for g in goals}
    for goal in goals:
        assert many[goal.pk] == goal_needs(goal)
    assert [n.kind for n in many[goals[0].pk]] == ["coins", "item", "points"]
    assert many[bare.pk] == []


def test_goal_needs_many_runs_three_queries(club, character, django_assert_num_queries):
    goals = [_goal(club, n)[0] for n in range(4)]
    with django_assert_num_queries(3):
        goal_needs_many(goals)


def test_goal_helpers_keep_order_and_totals(club, player, character):
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Bryn")
    goal = ClubGoal.objects.create(club=club, name="Bridge", coins_needed=100)
    zinc = Item.objects.create(club=club, name="Zinc")
    ash = Item.objects.create(club=club, name="Ash")
    first = GoalGift.objects.create(goal=goal, character=character, coins=10)
    GoalGiftItem.objects.create(gift=first, item=zinc, quantity=1)
    GoalGiftItem.objects.create(gift=first, item=ash, quantity=2)
    second = GoalGift.objects.create(goal=goal, character=other, coins=5, points=3)
    GoalGiftItem.objects.create(gift=second, item=ash, quantity=4)
    third = GoalGift.objects.create(goal=goal, character=character, coins=1)
    GoalGiftItem.objects.create(gift=third, item=ash, quantity=1)
    helpers = goal_helpers(goal)
    assert [h.character.pk for h in helpers] == [character.pk, other.pk]
    assert (helpers[0].coins, helpers[0].points) == (11, 0)
    assert [(i.name, q) for i, q in helpers[0].items] == [("Ash", 3), ("Zinc", 1)]
    assert (helpers[1].coins, helpers[1].points) == (5, 3)
    assert [(i.name, q) for i, q in helpers[1].items] == [("Ash", 4)]


def test_wishlist_card_rows_with_stock_and_without(club, player, character, login):
    from datetime import timedelta

    from django.utils import timezone

    from shops.models import Rotation, Shop, ShopStock

    stocked = Item.objects.create(club=club, name="Stocked wish", value_cp=500)
    unstocked = Item.objects.create(club=club, name="Unstocked wish", value_cp=700)
    shop = Shop.objects.create(club=club, name="Open Shop")
    today = timezone.localdate()
    Rotation.objects.create(club=club, name="Now", open_date=today - timedelta(days=1)).shops.add(
        shop
    )
    ShopStock.objects.create(shop=shop, item=stocked, quantity=None)
    WishlistEntry.objects.create(character=character, item=stocked)
    WishlistEntry.objects.create(character=character, item=unstocked)
    _, html = _count(login(player), club)
    assert "Stocked wish" in html and "Unstocked wish" in html

    from wishlist.providers import WishlistDashboardProvider

    request = type("R", (), {"user": player})()
    ctx = WishlistDashboardProvider().get_context(request, club, character, None)
    rows = {r["item"].name: r for r in ctx["rows"]}
    assert rows["Stocked wish"]["price_source"] == "shop"
    assert rows["Stocked wish"]["shop"] == shop
    assert rows["Unstocked wish"]["price_source"] == "base"
    assert rows["Unstocked wish"]["shop"] is None
