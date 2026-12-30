"""U546: the Town shows building work and finished goal buildings."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from goals.models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed
from shops.models import Shop
from shops.services._core import parse_place_key
from shops.town import KINDS, town_lots, town_places

pytestmark = [pytest.mark.django_db, pytest.mark.story("U546")]


def make_goal(club, name="Bridge", **kwargs):
    return ClubGoal.objects.create(club=club, name=name, **kwargs)


def gift(goal, character, **kwargs):
    return GoalGift.objects.create(goal=goal, character=character, **kwargs)


def goal_place(club, goal):
    return next(
        p for p in town_places(club, timezone.localdate()) if p.kind == "goal" and p.id == goal.pk
    )


def blanks(club):
    return sum(1 for lot in town_lots(town_places(club, timezone.localdate())) if lot.is_blank)


@pytest.mark.story("U1286")
def test_open_goal_is_a_building_site_with_percent(club, character, item):
    goal = make_goal(club, coins_needed=100, points_needed=10)
    GoalItemNeed.objects.create(goal=goal, item=item, quantity=4)
    given = gift(goal, character, coins=50, points=10)
    GoalGiftItem.objects.create(gift=given, item=item, quantity=1)
    place = goal_place(club, goal)
    assert place.visible
    assert place.building == "building_site"
    assert place.percent == 10150 * 100 // 10500


def test_finished_goal_shows_its_building(club):
    goal = make_goal(club, status="finished", building="chapel")
    place = goal_place(club, goal)
    assert place.visible
    assert place.building == "chapel"
    assert place.percent is None


@pytest.mark.parametrize("reason", ["closed", "feature_off"])
def test_hidden_goal_leaves_no_lot_and_no_blank(club, reason):
    today = timezone.localdate()
    Shop.objects.create(club=club, name="A", street_position=0)
    before = len(town_lots(town_places(club, today)))
    blanks_before = blanks(club)
    goal = make_goal(club, status="closed" if reason == "closed" else "open", street_position=1)
    if reason == "feature_off":
        set_feature(club, "goals", False)
        club.refresh_from_db()
    place = goal_place(club, goal)
    assert not place.visible
    assert place.hidden_reason == reason
    lots = town_lots(town_places(club, today))
    assert not any(lot.kind == "goal" for lot in lots)
    assert len(lots) == before
    assert blanks(club) == blanks_before


def test_page_renders_open_and_finished_lots(club, player, login):
    open_goal = make_goal(club, "Bridge", coins_needed=100)
    done = make_goal(club, "Shrine", status="finished", building="chapel")
    body = login(player).get(reverse("shops:index", args=[club.slug])).content.decode()
    start = body.index(f'id="town-goal-{open_goal.pk}"')
    lot = body[start : body.index("</li>", start)]
    assert 'aria-label="Club goal: Bridge, 0% built"' in lot
    assert "0% built</span>" in lot
    assert reverse("goals:detail", args=[club.slug, open_goal.pk]) in lot
    start = body.index(f'id="town-goal-{done.pk}"')
    lot = body[start : body.index("</li>", start)]
    assert 'aria-label="Club project: Shrine, built by the club"' in lot
    assert "Built by the club" in lot


def test_kind_chip_filters_and_hides_when_feature_off(club, player, login, character):
    goal = make_goal(club)
    shop = Shop.objects.create(club=club, name="Shopfront", street_position=5)
    client = login(player)
    town = reverse("shops:index", args=[club.slug])
    body = client.get(town, {"tab": "all", "kind": "goal"}).content.decode()
    assert f'id="town-goal-{goal.pk}"' in body
    assert f'id="town-shop-{shop.pk}"' not in body
    assert KINDS["goal"].label == "Club goal"
    assert "<span>Club goal</span>" in body
    set_feature(club, "goals", False)
    body = client.get(town, {"tab": "all"}).content.decode()
    assert "<span>Club goal</span>" not in body


def test_new_goal_takes_the_filler_lot(club):
    today = timezone.localdate()
    for name, position in (("A", 0), ("B", 1), ("C", 3)):
        Shop.objects.create(club=club, name=name, street_position=position)
    lots_before = len(town_lots(town_places(club, today)))
    blanks_before = blanks(club)
    goal = make_goal(club)
    assert goal.street_position == 2
    assert len(town_lots(town_places(club, today))) == lots_before
    assert blanks(club) == blanks_before - 1


def test_percent_queries_do_not_grow_with_goals(club, character, item):
    today = timezone.localdate()

    def build(n):
        for _ in range(n):
            goal = make_goal(club, f"G{club.goals.count()}", coins_needed=10)
            GoalItemNeed.objects.create(goal=goal, item=item, quantity=2)
            given = gift(goal, character, coins=5)
            GoalGiftItem.objects.create(gift=given, item=item, quantity=1)

    build(1)
    town_places(club, today)
    with CaptureQueriesContext(connection) as one:
        town_places(club, today)
    build(2)
    with CaptureQueriesContext(connection) as three:
        town_places(club, today)
    assert len(three) == len(one)


def test_editor_lists_and_saves_goals(club, club_admin_client):
    shop = Shop.objects.create(club=club, name="A", street_position=0)
    goal = make_goal(club)
    url = reverse("shops:street_editor", kwargs={"club_slug": club.slug})
    page = club_admin_client.get(url)
    assert f"goal:{goal.pk}" in [row["place_key"] for row in page.context["gap_rows"]]
    club_admin_client.post(url, {"place_order": [f"goal:{goal.pk}", f"shop:{shop.pk}"]})
    goal.refresh_from_db()
    shop.refresh_from_db()
    assert goal.street_position < shop.street_position


def test_foreign_goal_key_is_ignored(club, other_club):
    foreign = make_goal(other_club)
    assert parse_place_key(f"goal:{foreign.pk}", club) == (None, None)
    mine = make_goal(club)
    assert parse_place_key(f"goal:{mine.pk}", club) == (ClubGoal, mine.pk)
