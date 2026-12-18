"""Tests that the hit point stubs keep today's numbers and pages."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build import hp_choices, numbers
from character_build.tests import hp_factories as factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U742")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def test_max_hp_stays_the_stored_number(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    number = numbers.sheet_number(fighter, "max_hp")
    assert number.total == 28
    assert number.base.label == numbers.BY_HAND
    assert number.base_kind == numbers.HAND


@pytest.mark.parametrize("name", ["hit_points", "hit_points_history"])
def test_pages_are_not_found(club, owner, player, login, name):
    fighter = factories.hand_fighter(club, owner)
    client = login(player)
    url = reverse(f"character_build:{name}", kwargs={"club_slug": club.slug, "pk": fighter.pk})
    assert client.get(url).status_code == 404


def test_clear_is_not_found(club, owner, player, login):
    fighter = factories.hand_fighter(club, owner)
    client = login(player)
    url = reverse(
        "character_build:hit_point_clear",
        kwargs={"club_slug": club.slug, "pk": fighter.pk, "row_pk": 1},
    )
    assert client.post(url).status_code == 404


def test_the_sheet_shows_no_hit_points_section(club, owner, player, login):
    fighter = factories.hand_fighter(club, owner)
    client = login(player)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": fighter.pk})
    response = client.get(url)
    assert response.status_code == 200
    assert "hit_points" not in response.content.decode()


def test_the_writers_are_not_built():
    with pytest.raises(NotImplementedError):
        hp_choices.choose(None, [], by=None)
    with pytest.raises(NotImplementedError):
        hp_choices.replace_hand(None, [], by=None)
    with pytest.raises(NotImplementedError):
        hp_choices.clear(None, by=None, note="")
    with pytest.raises(NotImplementedError):
        hp_choices.set_value(None, None, 2, 5, by=None, note="")
