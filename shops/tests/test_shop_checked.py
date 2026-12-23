"""Opening a shop page as a club admin ticks the First steps shop step (U1046)."""

import pytest
from django.urls import reverse

from accounts.models import Club

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1046")]


def _checked(club):
    return Club.objects.get(pk=club.pk).shop_checked_at


@pytest.mark.parametrize("name", ["index", "manage_list", "manage_edit", "shop_lines"])
def test_admin_visit_sets_it(club, club_admin, shop, login, name):
    args = [club.slug] if name in ("index", "manage_list") else [club.slug, shop.pk]
    login(club_admin).get(reverse(f"shops:{name}", args=args))
    assert _checked(club) is not None


def test_player_on_index_does_not(club, player, login):
    login(player).get(reverse("shops:index", args=[club.slug]))
    assert _checked(club) is None


def test_gm_on_lines_does_not(club, game_master, shop, login):
    login(game_master).get(reverse("shops:shop_lines", args=[club.slug, shop.pk]))
    assert _checked(club) is None


def test_second_visit_keeps_first_time(club, club_admin, login):
    client = login(club_admin)
    url = reverse("shops:index", args=[club.slug])
    client.get(url)
    first = _checked(club)
    client.get(url)
    assert _checked(club) == first
