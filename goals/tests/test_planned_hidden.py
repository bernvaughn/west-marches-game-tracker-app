import datetime
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

import agent_access.mcp.server  # noqa: F401  (avoids a circular import)
from agent_access.mcp.tools_downtime import get_downtime_action, list_downtime_actions
from agent_access.mcp.tools_lookup import get_quest, list_quests
from downtime.models import DowntimeAction
from goals.models import GoalReward
from goals.rewards import opened_rewards, waiting_rewards
from newsletter.pre_content import _quest_items
from quests.models import Quest
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U870")]


@pytest.fixture
def future():
    return timezone.localdate() + datetime.timedelta(days=5)


def _ctx(club, user):
    return SimpleNamespace(club=club, user=user)


def _shop(club):
    return Shop.objects.create(
        club=club,
        name="PlannedShop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )


@pytest.fixture
def held(club, future):
    return {
        "q_now": Quest.objects.create(club=club, name="HeldQuestNow", held_by_goal=True),
        "q_fut": Quest.objects.create(
            club=club, name="HeldFutQ", held_by_goal=True, start_date=future
        ),
        "a_now": DowntimeAction.objects.create(club=club, name="HeldActNow", held_by_goal=True),
        "a_fut": DowntimeAction.objects.create(
            club=club, name="HeldActFut", held_by_goal=True, start_date=future
        ),
    }


def test_board_hides_held_quest_from_player(club, player, login, held):
    html = login(player).get(reverse("quests:index", args=[club.slug])).content.decode()
    assert "HeldQuestNow" not in html
    assert "HeldFutQ" not in html


def test_board_shows_held_quest_to_gm(club, game_master, login, held):
    html = login(game_master).get(reverse("quests:index", args=[club.slug])).content.decode()
    assert "HeldQuestNow" in html
    assert "Waits for a goal" in html
    assert "Full" not in html.split("HeldQuestNow")[1][:600]


@pytest.mark.parametrize("chips", [["now"], ["upcoming"], ["now", "upcoming"]])
def test_downtime_page_chips_leave_out_held(club, player, login, held, chips, future):
    from downtime.models import DowntimeEntry

    for action in (held["a_now"], held["a_fut"]):
        DowntimeEntry.objects.create(action=action, label="Gold", weight=1, coins=5)
    free_now = DowntimeAction.objects.create(club=club, name="FreeActNow")
    free_fut = DowntimeAction.objects.create(club=club, name="FreeActFut", start_date=future)
    for action in (free_now, free_fut):
        DowntimeEntry.objects.create(action=action, label="Bread", weight=1, coins=1)
    url = reverse("downtime:play", args=[club.slug])
    html = login(player).get(url, {"availability": chips}).content.decode()
    assert "HeldActNow" not in html
    assert "HeldActFut" not in html
    assert ("FreeActNow" in html) == ("now" in chips)
    assert ("FreeActFut" in html) == ("upcoming" in chips)


def _names(result, key="quests"):
    return {r["name"] for r in result[key]}


@pytest.mark.parametrize("status", ["live", "upcoming", "ended", "all"])
def test_list_quests_hides_held_from_player(club, player, held, status):
    result = list_quests(_ctx(club, player), status=status)
    assert not _names(result) & {"HeldQuestNow", "HeldFutQ"}


def test_list_quests_gm_sees_held_only_in_all(club, game_master, held):
    ctx = _ctx(club, game_master)
    assert _names(list_quests(ctx, status="all")) == {"HeldQuestNow", "HeldFutQ"}
    rows = list_quests(ctx, status="all")["quests"]
    assert {r["status"] for r in rows} == {"held"}
    for status in ("live", "upcoming", "ended"):
        assert not _names(list_quests(ctx, status=status))


def test_get_quest_hides_held_from_player_not_gm(club, player, game_master, held):
    from agent_access.mcp.server import ToolError

    with pytest.raises(ToolError, match="No quest with id"):
        get_quest(_ctx(club, player), held["q_now"].pk)
    assert get_quest(_ctx(club, game_master), held["q_now"].pk)["status"] == "held"


def test_downtime_lookups_hide_held_from_player(club, player, game_master, held):
    from agent_access.mcp.server import ToolError

    assert list_downtime_actions(_ctx(club, player))["actions"] == []
    with pytest.raises(ToolError, match="No downtime action with id"):
        get_downtime_action(_ctx(club, player), held["a_now"].pk)
    names = {a["name"] for a in list_downtime_actions(_ctx(club, game_master))["actions"]}
    assert names == {"HeldActNow", "HeldActFut"}
    assert get_downtime_action(_ctx(club, game_master), held["a_now"].pk)


def test_newsletter_list_skips_held_quest(club):
    from newsletter.tests.test_archive import PlaySession

    Quest.objects.create(
        club=club, name="HeldToday", held_by_goal=True, start_date=timezone.localdate()
    )
    session = PlaySession.objects.create(club=club, title="S", starts_at=timezone.now())
    assert _quest_items(club, session) == []


def test_waiting_rewards_skip_planned_targets(club, make_goal, held):
    goal = make_goal(club)
    shop = _shop(club)
    GoalReward.objects.create(goal=goal, kind="shop", shop=shop, opened_at=None)
    GoalReward.objects.create(goal=goal, kind="quest", quest=held["q_fut"], opened_at=None)
    names = {w.name for w in waiting_rewards(club, timezone.localdate())}
    assert not names & {"PlannedShop", "HeldFutQ", "HeldActFut", "HeldQuestNow", "HeldActNow"}


def test_opened_rewards_skip_planned_rows(club, make_goal, held):
    goal = make_goal(club)
    GoalReward.objects.create(goal=goal, kind="shop", shop=_shop(club), opened_at=None)
    GoalReward.objects.create(goal=goal, kind="quest", quest=held["q_fut"], opened_at=None)
    open_quest = Quest.objects.create(club=club, name="Opened")
    GoalReward.objects.create(goal=goal, kind="quest", quest=open_quest)
    assert [r["name"] for r in opened_rewards(goal)] == ["Opened"]
