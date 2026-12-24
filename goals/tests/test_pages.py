import pytest
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts import navigation
from accounts.models import Membership
from goals.models import ClubGoal
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U543")]


def _index(club):
    return reverse("goals:index", args=[club.slug])


def _detail(club, goal):
    return reverse("goals:detail", args=[club.slug, goal.pk])


def _second(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Bram")


def test_index_orders_open_then_finished_then_closed(club, player, login, make_goal):
    now = timezone.now()
    make_goal(club, "Closed one", status=ClubGoal.Status.CLOSED, closed_at=now)
    make_goal(club, "Finished one", status=ClubGoal.Status.FINISHED, finished_at=now)
    make_goal(club, "Open one", coins=100)
    html = login(player).get(_index(club)).content.decode()
    assert html.index("Open one") < html.index("Finished one") < html.index("Closed one")
    assert "0% built" in html


def test_index_shows_progress_percent(club, player, character, login, make_goal, make_gift):
    goal = make_goal(club, coins=200)
    make_gift(goal, character, coins=100)
    assert "50% built" in login(player).get(_index(club)).content.decode()


def test_index_new_goal_only_for_gm(club, player, game_master, login):
    assert "New goal" not in login(player).get(_index(club)).content.decode()
    assert "New goal" in login(game_master).get(_index(club)).content.decode()


@pytest.mark.story("U723")
def test_index_empty_state(club, player, login):
    html = login(player).get(_index(club)).content.decode()
    assert "Club goals are things the club builds together" in html
    assert "No club goals yet." not in html


@pytest.mark.story("U723")
def test_index_empty_player_links_to_town(club, player, login, club_features_off):
    club_features_off(club, "shops")
    town = reverse("shops:index", args=[club.slug])
    client = login(player)
    html = client.get(_index(club)).content.decode()
    panel = html[html.index('class="wm-empty"') :]
    assert "Go to Town" in panel
    assert f'href="{town}"' in panel
    assert "New goal" not in html
    assert client.get(town).status_code == 200


@pytest.mark.story("U723")
def test_index_empty_gm_links_to_new_goal(club, game_master, login):
    html = login(game_master).get(_index(club)).content.decode()
    panel = html[html.index('class="wm-empty"') :]
    assert f'href="{reverse("goals:create", args=[club.slug])}"' in panel
    assert "New goal" in panel
    assert "Go to Town" not in html


def test_detail_shows_needs_percent_and_helpers(
    club, player, character, login, make_goal, make_gift, item
):
    goal = make_goal(club, coins=200, points=10, items={item: 4})
    other = _second(club, player)
    make_gift(goal, character, coins=100, items={item: 1})
    make_gift(goal, other, points=5)
    make_gift(goal, character, points=1)
    html = strip_tokens(login(player).get(_detail(club, goal)))
    assert "1 of 4" in html
    assert "6 of 10" in html
    assert "Who helped (2)" in html
    assert html.index("Aria") < html.index("Bram")
    assert "1 Rope" in html
    assert "6 downtime points" not in html
    assert "% built" in html


def test_detail_art_follows_status(club, player, login, make_goal):
    goal = make_goal(club, coins=10, building="chapel")
    page = login(player)
    assert "building_site.svg" in page.get(_detail(club, goal)).content.decode()
    ClubGoal.objects.filter(pk=goal.pk).update(status=ClubGoal.Status.FINISHED)
    html = page.get(_detail(club, goal)).content.decode()
    assert "chapel.svg" in html
    assert "building_site.svg" not in html


def test_detail_set_by_hides_email(club, game_master, player, login, make_goal):
    goal = make_goal(club, coins=10, created_by=game_master)
    html = login(player).get(_detail(club, goal)).content.decode()
    assert "Set by game master GM." in html
    assert game_master.email not in html


def test_detail_edit_and_close_for_gm(club, player, game_master, login, make_goal):
    goal = make_goal(club, coins=10)
    edit = reverse("goals:edit", args=[club.slug, goal.pk])
    close = reverse("goals:close", args=[club.slug, goal.pk])
    html = login(game_master).get(_detail(club, goal)).content.decode()
    assert edit in html and close in html
    html = login(player).get(_detail(club, goal)).content.decode()
    assert edit not in html and close not in html


def test_other_club_goal_is_404(club, other_club, player, login, make_goal):
    goal = make_goal(other_club, "Secret", coins=10)
    client = login(player)
    assert client.get(reverse("goals:detail", args=[club.slug, goal.pk])).status_code == 404
    response = client.get(_index(club))
    assert response.status_code == 200
    assert "Secret" not in response.content.decode()


def test_feature_off_pages(club, player, login, make_goal, club_features_off):
    goal = make_goal(club, coins=10)
    club_features_off(club, "goals")
    client = login(player)
    for url in (_index(club), _detail(club, goal)):
        response = client.get(url)
        assert response.status_code == 404
        assert "accounts/feature_off.html" in [t.name for t in response.templates]


def test_nav_entry_follows_feature(club, player, club_features_off):
    def labels():
        request = RequestFactory().get(f"/c/{club.slug}/")
        request.user = player
        request.club = club
        request.membership = Membership.objects.get(user=player, club=club)
        nav = navigation.entries_for(request)
        return [link.label for links in nav.values() for link in links]

    assert "Club goals" in labels()
    club_features_off(club, "goals")
    assert "Club goals" not in labels()


@pytest.mark.story("U1287")
def test_detail_coin_need_reads_plain_text(club, player, character, login, make_goal, make_gift):
    goal = make_goal(club, coins=500)
    make_gift(goal, character, coins=200)
    html = login(player).get(_detail(club, goal)).content.decode()
    needs = html.split("wm-goal-needs", 1)[1].split("</ul>", 1)[0]
    assert "2 gp of 5 gp" in strip_tokens(needs) or "2 gp of 5 gp" in needs
    assert "gold pieces" not in needs
