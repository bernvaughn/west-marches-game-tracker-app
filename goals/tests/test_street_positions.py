import pytest

from goals.models import ClubGoal
from shops.models import Shop
from shops.street_positions import first_free_street_position, next_street_position

pytestmark = [pytest.mark.django_db, pytest.mark.story("U521")]


def test_empty_club_starts_at_zero(club):
    assert first_free_street_position(club) == 0


def test_first_free_fills_a_gap(club):
    for pos in (0, 1, 3):
        Shop.objects.create(club=club, name=f"S{pos}", street_position=pos)
    assert first_free_street_position(club) == 2


def test_first_free_counts_goals_and_closed_ones(club, make_goal):
    make_goal(club, street_position=0, status=ClubGoal.Status.CLOSED)
    assert first_free_street_position(club) == 1


def test_next_position_counts_goals(club, make_goal):
    make_goal(club, street_position=4)
    assert next_street_position(club) == 5


def test_new_goal_at_zero_takes_first_free(club, make_goal):
    Shop.objects.create(club=club, name="S", street_position=0)
    assert make_goal(club).street_position == 1


def test_explicit_position_wins(club, make_goal):
    Shop.objects.create(club=club, name="S", street_position=0)
    assert make_goal(club, street_position=7).street_position == 7


def test_other_clubs_do_not_count(club, other_club, make_goal):
    make_goal(other_club)
    assert first_free_street_position(club) == 0
