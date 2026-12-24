import pytest
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from goals.models import ClubGoal
from goals.starter import DESCRIPTION, NAME, seed_notice_board_goal
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1059")]


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


def _goal(club):
    return seed_notice_board_goal(club)


def test_goal_has_text_coins_and_needs(seeded):
    goal = _goal(seeded)
    assert goal.name == NAME == "A notice board for the town square"
    assert goal.description == DESCRIPTION
    assert goal.coins_needed == 500
    assert goal.created_by is None
    assert goal.is_starter is True
    assert goal.status == ClubGoal.Status.OPEN
    needs = {n.item.name: n.quantity for n in goal.item_needs.select_related("item")}
    assert needs == {"Spikes, Iron": 1, "Paper (one sheet)": 5}
    total = goal.coins_needed + sum(
        n.item.value_cp * n.quantity for n in goal.item_needs.select_related("item")
    )
    assert total == 700


def test_missing_item_becomes_coins(club):
    Item.objects.create(club=club, name="Spikes, Iron", value_cp=100)
    goal = _goal(club)
    assert goal.coins_needed == 600
    assert [n.item.name for n in goal.item_needs.select_related("item")] == ["Spikes, Iron"]


def test_gm_sees_badge_player_does_not(seeded, game_master, player, login):
    _goal(seeded)
    url = reverse("goals:index", args=[seeded.slug])
    gm_html = login(game_master).get(url).content.decode()
    assert NAME in gm_html
    assert "Starter" in gm_html
    player_html = login(player).get(url).content.decode()
    assert NAME in player_html
    assert "Starter" not in player_html


def test_edit_clears_is_starter(seeded, game_master, login):
    goal = _goal(seeded)
    goal.item_needs.all().delete()
    data = {
        "name": NAME,
        "description": "Changed.",
        "building": "guild_hall",
        "street_position": "",
        "coins_needed_pp": "",
        "coins_needed_gp": "5",
        "coins_needed_sp": "",
        "coins_needed_cp": "",
        "points_needed": "",
        "item-TOTAL_FORMS": 10,
        "item-INITIAL_FORMS": 0,
        "item-MIN_NUM_FORMS": 0,
        "item-MAX_NUM_FORMS": 10,
    }
    response = login(game_master).post(reverse("goals:edit", args=[seeded.slug, goal.pk]), data)
    assert response.status_code == 302
    goal.refresh_from_db()
    assert goal.is_starter is False


def test_free_club_made_through_club_new_gets_the_goal(site_admin, login):
    client = login(site_admin)
    response = client.post(
        reverse("site_club_new"),
        {
            "name": "Free Club",
            "slug": "",
            "admin_email": "owner@free.test",
            "admin_display_name": "Owner",
            "timezone": "UTC",
            "contact_email": "",
        },
    )
    assert response.status_code == 200
    club = Club.objects.get(slug="free-club")
    goal = ClubGoal.objects.get(club=club)
    assert goal.name == NAME
    assert goal.status == ClubGoal.Status.OPEN
    assert goal.is_starter is True
    assert goal.coins_needed == 500
    needs = {n.item.name: n.quantity for n in goal.item_needs.select_related("item")}
    assert needs == {"Spikes, Iron": 1, "Paper (one sheet)": 5}
