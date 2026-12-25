import pytest
from django.urls import reverse

from accounts.models import Membership
from goals.models import ClubGoal
from goals.progress import goal_needs
from goals.providers import helper_share, share_text
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U584")]


def _dash(club):
    return reverse("accounts:player_dashboard", args=[club.slug])


def _html(client, club):
    return client.get(_dash(club)).content.decode()


def _char(club, player, name):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


def test_card_shows_goal_meter_and_percent(club, player, character, login, make_goal, make_gift):
    goal = make_goal(club, "Rebuild the bridge", coins=200)
    make_gift(goal, character, coins=50)
    html = _html(login(player), club)
    assert 'id="dashboard-card-goal"' in html
    assert "Rebuild the bridge" in html
    assert "<progress" in html
    assert "25% built" in html


def test_top_three_and_own_share(club, player, character, login, make_goal, make_gift):
    goal = make_goal(club, coins=1000)
    names = ["Zed", "Yan", "Xia", "Wen"]
    for name, coins in zip(names, [400, 300, 200, 100], strict=True):
        make_gift(goal, _char(club, player, name), coins=coins)
    make_gift(goal, character, coins=250)
    html = _html(login(player), club)
    card = html[html.index('id="dashboard-card-goal"') :]
    assert card.index("Zed") < card.index("Yan") < card.index("Aria")
    assert "Wen" not in card and "Xia" not in card
    assert "Aria: 25% of the goal" in card


def test_character_without_gift(club, player, character, login, make_goal, make_gift):
    goal = make_goal(club, coins=100)
    make_gift(goal, _char(club, player, "Other"), coins=10)
    assert "Aria has not given yet." in _html(login(player), club)


def test_give_link(club, player, character, login, make_goal):
    goal = make_goal(club, coins=100)
    url = reverse("goals:detail", args=[club.slug, goal.pk])
    client = login(player)
    assert f'href="{url}#goal-give-title"' in _html(client, club)
    assert 'id="goal-give-title"' in client.get(url).content.decode()


def test_hidden_without_open_goal(club, player, character, login, make_goal):
    client = login(player)
    assert 'id="dashboard-card-goal"' not in _html(client, club)
    make_goal(club, coins=100, status=ClubGoal.Status.CLOSED)
    make_goal(club, "Done", coins=100, status=ClubGoal.Status.FINISHED)
    assert 'id="dashboard-card-goal"' not in _html(client, club)


def test_hidden_when_feature_off(club, player, character, login, make_goal, club_features_off):
    make_goal(club, coins=100)
    club_features_off(club, "goals")
    client = login(player)
    assert 'id="dashboard-card-goal"' not in _html(client, club)
    url = reverse("accounts:dashboard_partial", args=[club.slug, "goal"])
    assert client.get(url).status_code == 404


def test_nearest_goal_wins_then_newest(club, player, character, login, make_goal, make_gift):
    low = make_goal(club, "Low goal", coins=100)
    high = make_goal(club, "High goal", coins=100)
    make_gift(high, character, coins=60)
    make_gift(low, character, coins=10)
    client = login(player)
    html = _html(client, club)
    assert "High goal" in html and "Low goal" not in html
    make_gift(low, character, coins=60)
    html = _html(client, club)
    assert "Low goal" in html and "High goal" not in html


def test_other_club_goal_never_shows(club, other_club, player, character, login, make_goal):
    make_goal(other_club, "Elsewhere", coins=100)
    assert 'id="dashboard-card-goal"' not in _html(login(player), club)


def test_helper_share_and_text(club, character, item, make_goal, make_gift):
    from goals.progress import goal_helpers

    goal = make_goal(club, coins=200, points=10, items={item: 4})
    make_gift(goal, character, coins=200, points=5, items={item: 2})
    needs = goal_needs(goal)
    (helper,) = goal_helpers(goal)
    assert round(helper_share(helper, needs), 2) == round(5400 / 10600 * 100, 2)
    assert helper_share(helper, []) == 0
    assert share_text(0) == "0%"
    assert share_text(0.4) == "under 1%"
    assert share_text(66.7) == "66%"


def test_tie_goes_to_newest(club, player, character, login, make_goal, make_gift):
    make_goal(club, "Older goal", coins=100)
    make_goal(club, "Newer goal", coins=100)
    html = _html(login(player), club)
    assert "Newer goal" in html and "Older goal" not in html


@pytest.mark.story("U1288")
def test_helper_share_counts_value_not_need_count(club, character, make_goal, make_gift):
    from goals.progress import goal_helpers

    goal = make_goal(club, coins=100, points=1)
    make_gift(goal, character, coins=100)
    (helper,) = goal_helpers(goal)
    assert round(helper_share(helper, goal_needs(goal)), 2) == round(100 / 1100 * 100, 2)


@pytest.mark.story("U1286")
def test_card_page_and_index_show_the_same_percent(
    club, player, character, item, login, make_goal, make_gift
):
    goal = make_goal(club, coins=500, points=1, items={item: 2})
    make_gift(goal, character, coins=100, items={item: 2})
    client = login(player)
    unit = item.value_cp or 100
    percent = (100 + 2 * unit) * 100 // (500 + 1000 + 2 * unit)
    expected = f"{percent}% built"
    detail = reverse("goals:detail", args=[club.slug, goal.pk])
    index = reverse("goals:index", args=[club.slug])
    assert expected in _html(client, club)
    assert expected in client.get(detail).content.decode()
    assert expected in client.get(index).content.decode()
