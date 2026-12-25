import pytest

from goals.progress import goal_helpers, goal_is_full, goal_needs, goal_percent
from items.models import Item
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U543")]


@pytest.fixture
def plank(club):
    return Item.objects.create(club=club, name="Plank", value_cp=1)


def test_no_gifts(club, item, make_goal):
    goal = make_goal(club, coins=100, points=4, items={item: 2})
    needs = goal_needs(goal)
    assert [(n.label, n.given, n.remaining, n.met) for n in needs] == [
        ("Coins", 0, 100, False),
        ("Rope", 0, 2, False),
        ("Downtime points", 0, 4, False),
    ]
    assert goal_percent(goal) == 0
    assert not goal_is_full(goal)


def test_rows_appear_only_when_needed(club, item, make_goal):
    goal = make_goal(club, items={item: 1})
    assert [n.kind for n in goal_needs(goal)] == ["item"]


def test_items_ordered_by_name(club, item, plank, make_goal):
    goal = make_goal(club, items={item: 1, plank: 1})
    assert [n.label for n in goal_needs(goal)] == ["Plank", "Rope"]


def test_partial_percent_rounds_down(club, item, character, make_goal, make_gift):
    goal = make_goal(club, coins=300, items={item: 3})
    make_gift(goal, character, coins=100, items={item: 1})
    assert goal_percent(goal) == 33
    assert not goal_is_full(goal)


def test_over_full_is_capped(club, character, make_goal, make_gift):
    goal = make_goal(club, coins=100, points=10)
    make_gift(goal, character, coins=500, points=5)
    assert goal_percent(goal) == 50
    assert goal_needs(goal)[0].remaining == 0


def test_full_goal(club, item, character, make_goal, make_gift):
    goal = make_goal(club, coins=100, items={item: 2})
    make_gift(goal, character, coins=150, items={item: 2})
    assert goal_percent(goal) == 100
    assert goal_is_full(goal)


def test_goal_with_no_needs_is_empty_and_not_full(club, make_goal):
    goal = make_goal(club)
    assert goal_percent(goal) == 0
    assert not goal_is_full(goal)


def test_helpers_order_and_totals(club, item, character, make_goal, make_gift):
    other = Character.objects.create(club=club, owner=character.owner, name="Bram")
    goal = make_goal(club, coins=100, items={item: 5})
    make_gift(goal, other, coins=10)
    make_gift(goal, character, coins=5, points=1, items={item: 2})
    make_gift(goal, other, coins=1, items={item: 1})
    helpers = goal_helpers(goal)
    assert [h.character for h in helpers] == [other, character]
    assert (helpers[0].coins, helpers[0].points, helpers[0].items) == (11, 0, [(item, 1)])
    assert (helpers[1].coins, helpers[1].points, helpers[1].items) == (5, 1, [(item, 2)])


@pytest.mark.story("U1285")
def test_percent_weighs_needs_by_value(club, make_goal, make_gift, character):
    spikes = Item.objects.create(club=club, name="Spikes", value_cp=100)
    paper = Item.objects.create(club=club, name="Paper", value_cp=20)
    goal = make_goal(club, coins=500, items={spikes: 1, paper: 5})
    make_gift(goal, character, coins=200, items={spikes: 1, paper: 5})
    assert goal_percent(goal) == 400 * 100 // 700


@pytest.mark.story("U1285")
def test_free_item_counts_one_gold_and_points_ten(club, item, character, make_goal, make_gift):
    free = Item.objects.create(club=club, name="Twig", value_cp=0)
    goal = make_goal(club, points=1, items={free: 1})
    make_gift(goal, character, items={free: 1})
    assert goal_percent(goal) == 100 * 100 // 1100


@pytest.mark.story("U1285")
def test_not_full_goal_stays_below_100(club, character, make_goal, make_gift):
    goal = make_goal(club, coins=1000, points=1)
    make_gift(goal, character, coins=999, points=1)
    assert goal_percent(goal) == 99
