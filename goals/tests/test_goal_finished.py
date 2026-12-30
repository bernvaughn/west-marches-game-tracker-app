import datetime

import pytest
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from goals.giving import GiveError, finish_if_full, give
from goals.models import ClubGoal
from goals.rewards import plan_rewards
from ledger.coins import format_coins
from ledger.services import LedgerService, Line
from player_items.models import PlayerNotice
from quests.models import Quest

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def giver(character, player, item):
    LedgerService().record(character, "award", [Line(coins=1000), Line(item, 5)], actor=player)
    return character


def _texts():
    return list(PlayerNotice.objects.values_list("text", flat=True))


def _dash(client, club):
    return client.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()


def _finished(make_goal, club, days_ago, name="Rebuild the bridge"):
    return make_goal(
        club,
        name,
        coins=100,
        status=ClubGoal.Status.FINISHED,
        finished_at=timezone.now() - datetime.timedelta(days=days_ago),
    )


@pytest.mark.story("U1290")
def test_one_notice_for_each_current_member(
    club, other_club, giver, player, game_master, other_player, make_goal
):
    other_player.memberships.filter(club=club).update(deactivated_at=timezone.now())
    stranger = Membership.objects.create(user=game_master, club=other_club)
    goal = make_goal(club, coins=100)
    assert give(goal, giver, coins=100, by=player).finished
    members = Membership.objects.current().filter(club=club)
    assert members.count() == 2
    assert PlayerNotice.objects.count() == 2
    assert set(PlayerNotice.objects.values_list("membership", flat=True)) == {m.pk for m in members}
    assert not PlayerNotice.objects.filter(membership=stranger).exists()
    notice = PlayerNotice.objects.first()
    assert notice.club == club and notice.character is None
    assert notice.kind == PlayerNotice.Kind.GENERIC


@pytest.mark.story("U1290")
def test_text_for_coins_only(club, giver, player, make_goal):
    goal = make_goal(club, coins=100)
    give(goal, giver, coins=100, by=player)
    text = f"The club finished Rebuild the bridge. Most given by Aria ({format_coins(100)})."
    assert set(_texts()) == {text}


@pytest.mark.story("U1290")
def test_text_for_a_mixed_goal_with_an_opened_reward(
    club, giver, player, item, make_goal, game_master
):
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club, name="Future Quest", start_date=today + datetime.timedelta(days=5)
    )
    goal = make_goal(club, coins=100, points=0, items={item: 2})
    plan_rewards(goal, [f"quest:{quest.pk}"], game_master, today=today)
    give(goal, giver, coins=100, items={item: 2}, by=player)
    text = (
        f"The club finished Rebuild the bridge. Most given by Aria "
        f"({format_coins(100)} and 2 x {item.name}). It opened: Future Quest."
    )
    assert set(_texts()) == {text}


@pytest.mark.story("U1291")
def test_later_calls_add_no_notice(club, giver, player, make_goal):
    goal = make_goal(club, coins=100)
    give(goal, giver, coins=100, by=player)
    count = PlayerNotice.objects.count()
    assert count
    assert finish_if_full(goal) is False
    with pytest.raises(GiveError):
        give(goal, giver, coins=10, by=player)
    assert PlayerNotice.objects.count() == count


@pytest.mark.story("U1291")
def test_rolled_back_gift_leaves_no_notice(club, giver, player, make_goal, monkeypatch):
    goal = make_goal(club, coins=100)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr("goals.giving.open_planned", boom)
    with pytest.raises(RuntimeError), transaction.atomic():
        give(goal, giver, coins=100, by=player)
    assert PlayerNotice.objects.count() == 0


@pytest.mark.story("U1292")
def test_finished_card_shows_for_two_days(club, player, character, login, make_goal):
    _finished(make_goal, club, 2)
    html = _dash(login(player), club)
    card = html[html.index('id="dashboard-card-goal"') :]
    assert "Finished" in card and "Rebuild the bridge" in card
    assert "#goal-give-title" not in card and "See the goal" in card


@pytest.mark.story("U1292")
def test_finished_card_is_gone_after_three_days(club, player, character, login, make_goal):
    _finished(make_goal, club, 4)
    assert 'id="dashboard-card-goal"' not in _dash(login(player), club)


@pytest.mark.story("U1292")
def test_open_goal_wins_and_newest_finished_wins(club, player, character, login, make_goal):
    _finished(make_goal, club, 2, "Older")
    _finished(make_goal, club, 1, "Newer")
    html = _dash(login(player), club)
    assert "Newer" in html and "Older" not in html
    make_goal(club, "Still open", coins=100)
    html = _dash(login(player), club)
    assert "Still open" in html and "Newer" not in html


@pytest.mark.story("U1293")
def test_card_links_what_the_goal_opened(
    club, player, character, login, make_goal, game_master, giver
):
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club, name="Future Quest", start_date=today + datetime.timedelta(days=5)
    )
    goal = make_goal(club, coins=100)
    plan_rewards(goal, [f"quest:{quest.pk}"], game_master, today=today)
    give(goal, giver, coins=100, by=player)
    html = _dash(login(player), club)
    card = html[html.index('id="dashboard-card-goal"') :]
    assert "It opened" in card
    assert f">{quest.name}</a>" in card


@pytest.mark.story("U1293")
def test_opened_reward_without_a_link_is_plain_text(
    club, player, character, login, make_goal, game_master, giver, monkeypatch
):
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club, name="Future Quest", start_date=today + datetime.timedelta(days=5)
    )
    goal = make_goal(club, coins=100)
    plan_rewards(goal, [f"quest:{quest.pk}"], game_master, today=today)
    give(goal, giver, coins=100, by=player)
    monkeypatch.setattr("goals.rewards._url", lambda club, row: None)
    html = _dash(login(player), club)
    card = html[html.index('id="dashboard-card-goal"') :]
    assert "Future Quest" in card and f">{quest.name}</a>" not in card
