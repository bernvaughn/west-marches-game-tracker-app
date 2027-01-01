import datetime

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction
from goals.models import ClubGoal, GoalReward
from goals.rewards import RewardError, open_rewards, opened_rewards, waiting_rewards
from goals.views.rewards import reward_context
from map.models import HexMap, Location, Tile
from quests.models import Quest
from shops.models import Rotation, Shop
from shops.services import open_shops

pytestmark = [pytest.mark.django_db, pytest.mark.story("U544")]


@pytest.fixture
def later():
    return timezone.localdate() + datetime.timedelta(days=5)


def _shop(club, name="Closed Shop"):
    return Shop.objects.create(
        club=club,
        name=name,
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )


def _location(club, name="Hidden Ruin", *, archived=False, revealed=False):
    hex_map = HexMap.objects.create(club=club, name=f"Map {name}", archived=archived)
    tile = Tile.objects.create(map=hex_map, q=1, r=2)
    return Location.objects.create(tile=tile, name=name, revealed_to_club=revealed)


@pytest.fixture
def finished(club, make_goal):
    return make_goal(club, status=ClubGoal.Status.FINISHED)


@pytest.fixture
def world(club, later):
    return {
        "shop": _shop(club),
        "quest": Quest.objects.create(club=club, name="Future Quest", start_date=later),
        "action": DowntimeAction.objects.create(
            club=club, name="Future Action", cost=1, start_date=later
        ),
        "location": _location(club),
    }


def test_waiting_holds_each_kind(club, world):
    keys = [w.key for w in waiting_rewards(club, timezone.localdate())]
    assert keys == [
        f"shop:{world['shop'].pk}",
        f"quest:{world['quest'].pk}",
        f"downtime:{world['action'].pk}",
        f"location:{world['location'].pk}",
    ]


def test_waiting_skips_what_is_open_or_over(club, other_club, later):
    today = timezone.localdate()
    earlier = today - datetime.timedelta(days=5)
    open_shop = _shop(club, "Open")
    rotation = Rotation.objects.create(club=club, name="R", open_date=earlier)
    rotation.shops.add(open_shop)
    Quest.objects.create(club=club, name="Live", start_date=earlier)
    Quest.objects.create(club=club, name="Undated")
    Quest.objects.create(club=club, name="Ended", start_date=earlier, end_date=earlier)
    DowntimeAction.objects.create(club=club, name="Live", cost=1, start_date=earlier)
    _location(club, "Shown", revealed=True)
    _location(club, "Old", archived=True)
    _shop(other_club)
    Quest.objects.create(club=other_club, name="Theirs", start_date=later)
    _location(other_club, "Theirs")
    assert waiting_rewards(club, today) == []


def test_waiting_drops_a_kind_with_its_feature_off(club, world, club_features_off):
    club_features_off(club, "shops", "map")
    assert [w.kind for w in waiting_rewards(club, timezone.localdate())] == ["quest", "downtime"]


def test_open_shop(club, finished, world, game_master):
    today = timezone.localdate()
    (row,) = open_rewards(finished, [f"shop:{world['shop'].pk}"], game_master, today=today)
    rotation = Rotation.objects.get(name=f"Opened by {finished.name}")
    assert rotation.close_date is None
    assert world["shop"] in open_shops(club, today)
    assert (row.kind, row.shop, row.opened_by) == ("shop", world["shop"], game_master)


def test_open_quest_and_action(finished, world, game_master):
    today = timezone.localdate()
    picks = [f"quest:{world['quest'].pk}", f"downtime:{world['action'].pk}"]
    rows = open_rewards(finished, picks, game_master, today=today)
    world["quest"].refresh_from_db()
    world["action"].refresh_from_db()
    assert world["quest"].start_date == today
    assert world["action"].start_date == today
    assert [r.kind for r in rows] == ["quest", "downtime"]


def test_open_location(finished, world, game_master):
    open_rewards(
        finished, [f"location:{world['location'].pk}"], game_master, today=timezone.localdate()
    )
    world["location"].refresh_from_db()
    assert world["location"].revealed_to_club is True
    assert GoalReward.objects.get().location == world["location"]


@pytest.mark.parametrize("status", ["open", "closed"])
def test_refused_unless_finished(club, make_goal, world, game_master, status):
    goal = make_goal(club, status=status)
    with pytest.raises(RewardError):
        open_rewards(goal, [f"quest:{world['quest'].pk}"], game_master, today=timezone.localdate())
    assert not GoalReward.objects.exists()


def test_refused_picks(finished, world, other_club, game_master, later):
    theirs = Quest.objects.create(club=other_club, name="Theirs", start_date=later)
    for picks in ([], ["nonsense"], [f"quest:{theirs.pk}"], ["quest:abc"]):
        with pytest.raises(RewardError):
            open_rewards(finished, picks, game_master, today=timezone.localdate())


def test_one_bad_pick_writes_nothing(finished, world, game_master, later):
    picks = [f"quest:{world['quest'].pk}", "quest:99999"]
    with pytest.raises(RewardError):
        open_rewards(finished, picks, game_master, today=timezone.localdate())
    world["quest"].refresh_from_db()
    assert world["quest"].start_date == later
    assert not GoalReward.objects.exists()


def test_target_opens_once(finished, world, game_master):
    today = timezone.localdate()
    pick = [f"shop:{world['shop'].pk}"]
    open_rewards(finished, pick, game_master, today=today)
    with pytest.raises(RewardError):
        open_rewards(finished, pick, game_master, today=today)
    assert GoalReward.objects.count() == 1
    assert Rotation.objects.count() == 1


def _url(club, goal):
    return reverse("goals:rewards", args=[club.slug, goal.pk])


def test_view_gm_and_admin_open(club, finished, world, login, game_master, club_admin):
    for user in (game_master, club_admin):
        pick = {"pick": [f"location:{world['location'].pk}"]}
        resp = login(user).post(_url(club, finished), pick)
        assert resp.status_code == 302
        assert resp.url == reverse("goals:detail", args=[club.slug, finished.pk])
        GoalReward.objects.all().delete()
        Location.objects.update(revealed_to_club=False)


def test_view_refusal_redirects_with_nothing_written(club, finished, login, game_master):
    resp = login(game_master).post(_url(club, finished), {"pick": ["quest:1"]})
    assert resp.status_code == 302
    assert not GoalReward.objects.exists()


def test_view_player_gets_403(club, finished, world, login, player, later):
    resp = login(player).post(_url(club, finished), {"pick": [f"quest:{world['quest'].pk}"]})
    assert resp.status_code == 403
    world["quest"].refresh_from_db()
    assert world["quest"].start_date == later


def test_view_get_is_405(club, finished, login, game_master):
    assert login(game_master).get(_url(club, finished)).status_code == 405


def test_view_foreign_goal_is_404(club, other_club, make_goal, login, game_master):
    theirs = make_goal(other_club, status=ClubGoal.Status.FINISHED)
    resp = login(game_master).post(reverse("goals:rewards", args=[club.slug, theirs.pk]))
    assert resp.status_code == 404


def _render(club, goal, user):
    request = RequestFactory().get("/")
    request.user = user
    request.club = club
    ctx = reward_context(request, goal)
    html = render_to_string("goals/_reward_card.html", ctx)
    return ctx, html


def test_context_for_gm_and_player(club, finished, world, game_master, player):
    gm_ctx, gm_html = _render(club, finished, game_master)
    assert gm_ctx["reward_can_pick"] is True
    assert len(gm_ctx["reward_waiting"]) == 4
    assert gm_html.count('name="pick"') == 4
    assert "Hidden Ruin" in gm_html
    pl_ctx, pl_html = _render(club, finished, player)
    assert pl_ctx["reward_can_pick"] is False
    assert pl_ctx["reward_waiting"] == []
    assert "Hidden Ruin" not in pl_html
    assert "Future Quest" not in pl_html


def test_everyone_sees_what_opened(club, finished, world, game_master, player):
    open_rewards(
        finished,
        [f"shop:{world['shop'].pk}", f"location:{world['location'].pk}"],
        game_master,
        today=timezone.localdate(),
    )
    rows = opened_rewards(finished)
    assert [r["name"] for r in rows] == ["Closed Shop", "Hidden Ruin"]
    assert all(r["url"] for r in rows)
    ctx, html = _render(club, finished, player)
    assert "What it opened" in html
    assert rows[0]["url"] in html
    assert "Pick what opens" not in html


@pytest.mark.story("U247202")
def test_opened_action_reward_links_to_its_page(club, finished, world, game_master):
    open_rewards(
        finished, [f"downtime:{world['action'].pk}"], game_master, today=timezone.localdate()
    )
    [row] = opened_rewards(finished)
    assert row["url"] == reverse("downtime:action", args=[club.slug, world["action"].pk])
